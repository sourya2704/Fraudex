from fastapi import Cookie, Depends, HTTPException, Request, status
from fastapi.security import OAuth2PasswordBearer
from jose import JWTError, jwt
from sqlalchemy.orm import Session
from typing import Optional

from app.core.security import JWT_SECRET_KEY, JWT_ALGORITHM
from app.core.tenancy import set_tenant
from app.database.connection import SessionLocal
from app.models.user import User

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/auth/token", auto_error=False)

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

def _decode_token(token: str) -> dict:
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )
    try:
        payload = jwt.decode(token, JWT_SECRET_KEY, algorithms=[JWT_ALGORITHM])
        if payload.get("sub") is None:
            raise credentials_exception
        return payload
    except JWTError:
        raise credentials_exception

def get_current_user(
    request: Request,
    bearer_token: Optional[str] = Depends(oauth2_scheme),
    db: Session = Depends(get_db),
) -> User:
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Not authenticated. Please log in.",
        headers={"WWW-Authenticate": "Bearer"},
    )

    # Try the Bearer header first, then the cookie. A stale cookie left over
    # from an earlier login must not override a valid header token (and vice
    # versa), so an invalid candidate falls through to the next one.
    candidates = [t for t in (bearer_token, request.cookies.get("fraudex_access_token")) if t]
    if not candidates:
        raise credentials_exception

    payload = None
    last_error = credentials_exception
    for token in candidates:
        try:
            payload = _decode_token(token)
            break
        except HTTPException as e:
            last_error = e
    if payload is None:
        raise last_error

    user_id = payload.get("sub")

    user = db.query(User).filter(User.id == int(user_id)).first()
    if user is None:
        raise credentials_exception

    # From here on this request's queries only see the user's company.
    set_tenant(db, user.organization_id)
    return user

def require_role(*allowed_roles: str):

    def role_checker(current_user: User = Depends(get_current_user)) -> User:
        if current_user.role not in allowed_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You do not have permission to perform this action",
            )
        return current_user

    return role_checker


def require_platform_admin(current_user: User = Depends(get_current_user)) -> User:
    """An admin of the organization that runs this deployment (shared settings, e.g. the fraud model)."""
    org = current_user.organization
    if current_user.role != "ADMIN" or org is None or not org.is_platform:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only the platform administrator can change the shared fraud model",
        )
    return current_user
