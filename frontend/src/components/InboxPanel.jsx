/**
 * InboxPanel — connect the mailbox a company's invoices arrive in.
 *
 * FrauDex checks each connected inbox every few minutes; every PDF / JPG /
 * PNG attachment becomes an invoice, is fraud-checked, and the owner is
 * notified. Connecting tests the login first (IMAP + app password).
 */

import { ChevronDown, Inbox, Mail, Pause, Play, RefreshCw, Trash2 } from "lucide-react";
import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import apiClient, { apiError } from "../api/client";

const RISK_TONE = {
  CRITICAL: "text-rose-600", HIGH: "text-orange-600", MEDIUM: "text-amber-600", LOW: "text-emerald-600",
};
const STATUS_TONE = {
  PROCESSED: "text-emerald-600", FAILED: "text-rose-500", SKIPPED: "text-slate-400", PROCESSING: "text-indigo-500",
};

const when = (ts) => (ts ? new Date(ts).toLocaleString("en-IN", { day: "2-digit", month: "short", hour: "2-digit", minute: "2-digit" }) : "never");

function Activity({ mailboxId, refreshKey }) {
  const [rows, setRows] = useState(null);
  useEffect(() => {
    apiClient.get(`/mailboxes/${mailboxId}/activity`, { params: { limit: 10 } })
      .then(({ data }) => setRows(data))
      .catch(() => setRows([]));
  }, [mailboxId, refreshKey]);

  if (!rows) return <p className="px-4 py-3 text-xs text-slate-400">Loading…</p>;
  if (!rows.length) return <p className="px-4 py-3 text-xs text-slate-400">No invoice attachments imported yet.</p>;
  return (
    <ul className="divide-y divide-slate-100">
      {rows.map((r) => (
        <li key={r.id} className="flex flex-wrap items-center justify-between gap-2 px-4 py-2.5 text-xs">
          <div className="min-w-0">
            <p className="truncate font-semibold text-slate-700">{r.attachment_name}</p>
            <p className="truncate text-[11px] text-slate-400">{r.sender} · {r.subject || "(no subject)"}</p>
            {r.error && <p className="text-[11px] text-rose-500">{r.error}</p>}
          </div>
          <div className="flex items-center gap-3">
            <span className={`font-semibold ${STATUS_TONE[r.status] || "text-slate-500"}`}>{r.status.toLowerCase()}</span>
            {r.risk_level && (
              <span className={`font-bold ${RISK_TONE[r.risk_level]}`}>{r.risk_level} · {Math.round(r.risk_score)}</span>
            )}
            {r.invoice_id && (
              <Link to={`/dashboard/invoices/${r.invoice_id}`} className="font-semibold text-indigo-600">View</Link>
            )}
          </div>
        </li>
      ))}
    </ul>
  );
}

export default function InboxPanel() {
  const [boxes, setBoxes] = useState(null);
  const [error, setError] = useState("");
  const [form, setForm] = useState({ email: "", password: "", imap_host: "" });
  const [showAdvanced, setShowAdvanced] = useState(false);
  const [connecting, setConnecting] = useState(false);
  const [busyId, setBusyId] = useState(null);
  const [notice, setNotice] = useState("");
  const [openId, setOpenId] = useState(null);
  const [refreshKey, setRefreshKey] = useState(0);

  const reload = () => apiClient.get("/mailboxes/")
    .then(({ data }) => setBoxes(data))
    .catch((e) => setError(apiError(e, "Could not load connected inboxes.")));

  useEffect(() => {
    apiClient.get("/mailboxes/")
      .then(({ data }) => setBoxes(data))
      .catch((e) => setError(apiError(e, "Could not load connected inboxes.")));
  }, []);

  async function connect(e) {
    e.preventDefault();
    setError(""); setNotice(""); setConnecting(true);
    try {
      const body = { email: form.email.trim(), password: form.password };
      if (form.imap_host.trim()) body.imap_host = form.imap_host.trim();
      const { data } = await apiClient.post("/mailboxes/", body);
      setForm({ email: "", password: "", imap_host: "" });
      setNotice(`Connected ${data.email}. Checking it for invoices from the last 7 days…`);
      await reload();
      await syncNow(data.id);
    } catch (err) {
      setError(apiError(err, "Could not connect the inbox."));
    } finally {
      setConnecting(false);
    }
  }

  async function syncNow(id) {
    setError(""); setBusyId(id);
    try {
      const { data } = await apiClient.post(`/mailboxes/${id}/sync`);
      const r = data.result;
      setNotice(r.error ? "" : `Checked: ${r.messages} new email${r.messages === 1 ? "" : "s"}, ${r.invoices} invoice${r.invoices === 1 ? "" : "s"} imported${r.failed ? `, ${r.failed} unreadable` : ""}.`);
      if (r.error) setError(r.error);
      setOpenId(id);
      setRefreshKey((k) => k + 1);
      await reload();
    } catch (err) {
      setError(apiError(err, "Could not check the inbox."));
    } finally {
      setBusyId(null);
    }
  }

  async function toggle(box) {
    setBusyId(box.id);
    try { await apiClient.patch(`/mailboxes/${box.id}`, { enabled: !box.enabled }); await reload(); }
    catch (err) { setError(apiError(err, "Could not update the inbox.")); }
    finally { setBusyId(null); }
  }

  async function disconnect(box) {
    if (!window.confirm(`Disconnect ${box.email}? Invoices already imported are kept.`)) return;
    setBusyId(box.id);
    try { await apiClient.delete(`/mailboxes/${box.id}`); await reload(); }
    catch (err) { setError(apiError(err, "Could not disconnect.")); }
    finally { setBusyId(null); }
  }

  const input = "h-10 w-full rounded-xl border border-slate-200 bg-slate-50/60 px-3 text-sm text-slate-800 outline-none focus:border-indigo-400";

  return (
    <section className="rounded-2xl border border-slate-200 bg-white shadow-sm" data-no-tilt>
      <div className="flex items-center gap-2 border-b border-slate-100 px-6 py-4">
        <div className="grid h-7 w-7 place-items-center rounded-lg bg-indigo-50 text-indigo-600"><Inbox size={14} /></div>
        <h2 className="text-sm font-semibold text-slate-900">Connected inboxes</h2>
      </div>

      <div className="space-y-5 px-6 py-5">
        <p className="text-xs leading-5 text-slate-500">
          Connect the email address your vendors send invoices to. FrauDex checks it every few minutes,
          imports every PDF, JPG or PNG attachment, runs the fraud check and notifies you.
          Emails stay unread in your inbox.
        </p>

        {boxes?.map((box) => (
          <div key={box.id} className="overflow-hidden rounded-xl border border-slate-200">
            <div className="flex flex-wrap items-center justify-between gap-3 px-4 py-3">
              <div className="flex min-w-0 items-center gap-3">
                <span className={`grid h-8 w-8 shrink-0 place-items-center rounded-lg ${box.enabled ? "bg-emerald-50 text-emerald-600" : "bg-slate-100 text-slate-400"}`}>
                  <Mail size={14} />
                </span>
                <div className="min-w-0">
                  <p className="truncate text-sm font-semibold text-slate-800">{box.email}</p>
                  <p className="text-[11px] text-slate-400">
                    {box.enabled ? "Active" : "Paused"} · last checked {when(box.last_checked_at)} · {box.invoices_imported} imported
                  </p>
                  {box.last_error && <p className="text-[11px] text-rose-500">{box.last_error}</p>}
                </div>
              </div>
              <div className="flex gap-1.5">
                <button type="button" onClick={() => syncNow(box.id)} disabled={busyId === box.id}
                  className="flex items-center gap-1.5 rounded-lg bg-indigo-600 px-3 py-1.5 text-xs font-semibold text-white disabled:opacity-50">
                  <RefreshCw size={12} className={busyId === box.id ? "animate-spin" : ""} /> Check now
                </button>
                <button type="button" onClick={() => toggle(box)} disabled={busyId === box.id} title={box.enabled ? "Pause" : "Resume"}
                  className="rounded-lg border border-slate-200 px-2 text-slate-500 hover:text-indigo-600 disabled:opacity-50">
                  {box.enabled ? <Pause size={13} /> : <Play size={13} />}
                </button>
                <button type="button" onClick={() => disconnect(box)} disabled={busyId === box.id} title="Disconnect"
                  className="rounded-lg border border-slate-200 px-2 text-slate-500 hover:border-rose-300 hover:text-rose-600 disabled:opacity-50">
                  <Trash2 size={13} />
                </button>
                <button type="button" onClick={() => setOpenId(openId === box.id ? null : box.id)} title="Recent imports"
                  className="rounded-lg border border-slate-200 px-2 text-slate-500">
                  <ChevronDown size={13} className={openId === box.id ? "rotate-180 transition" : "transition"} />
                </button>
              </div>
            </div>
            {openId === box.id && (
              <div className="border-t border-slate-100 bg-slate-50/50">
                <Activity mailboxId={box.id} refreshKey={refreshKey} />
              </div>
            )}
          </div>
        ))}

        <form onSubmit={connect} className="space-y-3 rounded-xl border border-dashed border-slate-200 p-4">
          <p className="text-xs font-semibold text-slate-700">Connect an inbox</p>
          <div className="grid gap-3 sm:grid-cols-2">
            <input className={input} type="email" required placeholder="invoices@yourcompany.com"
              value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} />
            <input className={input} type="password" required placeholder="App password" autoComplete="new-password"
              value={form.password} onChange={(e) => setForm({ ...form, password: e.target.value })} />
          </div>
          <button type="button" onClick={() => setShowAdvanced((v) => !v)} className="text-[11px] font-semibold text-slate-400 hover:text-indigo-600">
            {showAdvanced ? "Hide" : "Company domain or other provider?"}
          </button>
          {showAdvanced && (
            <input className={input} placeholder="IMAP server, e.g. imap.gmail.com for Google Workspace"
              value={form.imap_host} onChange={(e) => setForm({ ...form, imap_host: e.target.value })} />
          )}
          <p className="text-[11px] leading-5 text-slate-400">
            Gmail: turn on 2-Step Verification, then create an App Password at
            myaccount.google.com/apppasswords and paste the 16 letters here. Your normal password won't work.
            Outlook, Yahoo, Zoho and iCloud also use an app password.
          </p>
          <button type="submit" disabled={connecting}
            className="flex items-center gap-2 rounded-xl bg-indigo-600 px-4 py-2 text-sm font-semibold text-white disabled:opacity-50">
            <Mail size={14} /> {connecting ? "Connecting…" : "Connect inbox"}
          </button>
        </form>

        {notice && <p className="rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-2.5 text-xs text-emerald-700">{notice}</p>}
        {error && <p className="text-xs font-medium text-rose-500">{error}</p>}
      </div>
    </section>
  );
}
