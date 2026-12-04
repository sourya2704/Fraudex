/**
 * TeamPanel — an admin's view of the people in their company.
 *
 * Everyone listed here sees the same invoices, vendors and inboxes; other
 * companies on FrauDex never do. The admin adds members with a temporary
 * password (they can change it in Settings), changes roles, or removes them.
 */

import { Trash2, UserPlus, Users } from "lucide-react";
import { useEffect, useState } from "react";
import apiClient, { apiError } from "../api/client";

const ROLES = [
  { value: "EMPLOYEE", label: "Employee", hint: "uploads invoices" },
  { value: "FINANCE_MANAGER", label: "Finance manager", hint: "reviews, bulk checks, inboxes" },
  { value: "ADMIN", label: "Admin", hint: "everything, including the team" },
];

export default function TeamPanel({ currentUserId }) {
  const [members, setMembers] = useState(null);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [form, setForm] = useState({ name: "", email: "", password: "", role: "EMPLOYEE" });
  const [saving, setSaving] = useState(false);

  const reload = () => apiClient.get("/users/")
    .then(({ data }) => setMembers(data))
    .catch((e) => setError(apiError(e, "Could not load the team.")));

  useEffect(() => {
    apiClient.get("/users/")
      .then(({ data }) => setMembers(data))
      .catch((e) => setError(apiError(e, "Could not load the team.")));
  }, []);

  async function add(e) {
    e.preventDefault();
    setError(""); setNotice(""); setSaving(true);
    try {
      const { data } = await apiClient.post("/users/", {
        name: form.name.trim(), email: form.email.trim(), password: form.password, role: form.role,
      });
      setNotice(`Added ${data.name}. Share the email and temporary password with them; they can change it in Settings.`);
      setForm({ name: "", email: "", password: "", role: "EMPLOYEE" });
      await reload();
    } catch (err) {
      setError(apiError(err, "Could not add the member."));
    } finally {
      setSaving(false);
    }
  }

  async function changeRole(member, role) {
    setError("");
    try { await apiClient.patch(`/users/${member.id}`, { role }); await reload(); }
    catch (err) { setError(apiError(err, "Could not change the role.")); }
  }

  async function remove(member) {
    if (!window.confirm(`Remove ${member.name} (${member.email}) from the company?`)) return;
    setError("");
    try { await apiClient.delete(`/users/${member.id}`); await reload(); }
    catch (err) { setError(apiError(err, "Could not remove the member.")); }
  }

  const input = "h-10 w-full rounded-xl border border-slate-200 bg-slate-50/60 px-3 text-sm text-slate-800 outline-none focus:border-indigo-400";

  return (
    <section className="rounded-2xl border border-slate-200 bg-white shadow-sm" data-no-tilt>
      <div className="flex items-center gap-2 border-b border-slate-100 px-6 py-4">
        <div className="grid h-7 w-7 place-items-center rounded-lg bg-indigo-50 text-indigo-600"><Users size={14} /></div>
        <h2 className="text-sm font-semibold text-slate-900">Team</h2>
        {members && <span className="text-xs text-slate-400">· {members.length} member{members.length === 1 ? "" : "s"}</span>}
      </div>

      <div className="space-y-5 px-6 py-5">
        <p className="text-xs leading-5 text-slate-500">
          Everyone in your company sees the same invoices, vendors and inboxes. Other companies using FrauDex never see them.
        </p>

        {members && (
          <ul className="divide-y divide-slate-100 rounded-xl border border-slate-200">
            {members.map((m) => (
              <li key={m.id} className="flex flex-wrap items-center justify-between gap-3 px-4 py-3">
                <div className="min-w-0">
                  <p className="truncate text-sm font-semibold text-slate-800">
                    {m.name}{m.id === currentUserId && <span className="ml-1.5 text-[11px] font-normal text-slate-400">(you)</span>}
                  </p>
                  <p className="truncate text-[11px] text-slate-400">{m.email}</p>
                </div>
                {m.id === currentUserId ? (
                  <span className="text-xs font-semibold text-slate-500">Admin</span>
                ) : (
                  <div className="flex items-center gap-2">
                    <select value={m.role} onChange={(e) => changeRole(m, e.target.value)}
                      className="h-8 rounded-lg border border-slate-200 bg-white px-2 text-xs text-slate-700">
                      {ROLES.map((r) => <option key={r.value} value={r.value}>{r.label}</option>)}
                    </select>
                    <button type="button" onClick={() => remove(m)} title="Remove from company"
                      className="grid h-8 w-8 place-items-center rounded-lg border border-slate-200 text-slate-400 hover:border-rose-300 hover:text-rose-600">
                      <Trash2 size={13} />
                    </button>
                  </div>
                )}
              </li>
            ))}
          </ul>
        )}

        <form onSubmit={add} className="space-y-3 rounded-xl border border-dashed border-slate-200 p-4">
          <p className="text-xs font-semibold text-slate-700">Add a member</p>
          <div className="grid gap-3 sm:grid-cols-2">
            <input className={input} required placeholder="Full name" value={form.name}
              onChange={(e) => setForm({ ...form, name: e.target.value })} />
            <input className={input} type="email" required placeholder="work@email.com" value={form.email}
              onChange={(e) => setForm({ ...form, email: e.target.value })} />
            <input className={input} type="text" required minLength={6} placeholder="Temporary password (6+ characters)"
              autoComplete="off" value={form.password} onChange={(e) => setForm({ ...form, password: e.target.value })} />
            <select className={input} value={form.role} onChange={(e) => setForm({ ...form, role: e.target.value })}>
              {ROLES.map((r) => <option key={r.value} value={r.value}>{r.label} — {r.hint}</option>)}
            </select>
          </div>
          <button type="submit" disabled={saving}
            className="flex items-center gap-2 rounded-xl bg-indigo-600 px-4 py-2 text-sm font-semibold text-white disabled:opacity-50">
            <UserPlus size={14} /> {saving ? "Adding…" : "Add member"}
          </button>
        </form>

        {notice && <p className="rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-2.5 text-xs text-emerald-700">{notice}</p>}
        {error && <p className="text-xs font-medium text-rose-500">{error}</p>}
      </div>
    </section>
  );
}
