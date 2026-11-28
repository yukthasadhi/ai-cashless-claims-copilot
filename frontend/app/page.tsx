"use client";

import { useEffect, useMemo, useState } from "react";
import {
  Activity, AlertTriangle, Building2, Calendar, CheckCircle2, ChevronRight,
  CircleDollarSign, ClipboardCheck, FileText, LayoutDashboard, Plus, Search,
  ShieldCheck, Sparkles, Upload, Users, X, type LucideIcon
} from "lucide-react";
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";

const API = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

type Claim = {
  id: number; patient_name: string; policy_number: string; hospital_name: string;
  diagnosis: string; admission_date?: string; discharge_date?: string; total_bill: number;
  status: string; assigned_to: string; pending_action: string; delay_reason: string;
  document_count?: number; finding_count?: number;
};
type Finding = { id: number; category: string; severity: string; title: string; description: string; evidence: string; source_reference: string; confidence: number; resolved: boolean };
type ReviewItem = { id: number; reviewer: string; action: string; comments: string; created_at: string };
type AuditItem = { id: number; event: string; actor: string; details: string; created_at: string };
type DashboardData = {
  total_claims: number;
  total_exposure_paise: number;
  status_counts: Record<string, number>;
  open_claims: number;
  unresolved_findings: number;
};
type ClaimDetail = Claim & {
  documents: { id: number; filename: string; document_type: string; extraction_status: string; extracted_text: string; file_url?: string; extracted_data?: Record<string, unknown> }[];
  line_items: { id: number; description: string; quantity: number; unit_price: number; amount: number }[];
  findings: Finding[]; reviews: ReviewItem[]; audit: AuditItem[];
};

const statusStyle: Record<string, { badge: string; dot: string }> = {
  SUBMITTED: { badge: "bg-slate-100 text-slate-700 ring-slate-200", dot: "bg-slate-400" },
  PROCESSING: { badge: "bg-blue-50 text-blue-700 ring-blue-200", dot: "bg-blue-500" },
  UNDER_REVIEW: { badge: "bg-amber-50 text-amber-700 ring-amber-200", dot: "bg-amber-500" },
  QUERY_RAISED: { badge: "bg-orange-50 text-orange-700 ring-orange-200", dot: "bg-orange-500" },
  PENDING_DOCUMENTS: { badge: "bg-red-50 text-red-700 ring-red-200", dot: "bg-red-500" },
  APPROVED: { badge: "bg-emerald-50 text-emerald-700 ring-emerald-200", dot: "bg-emerald-500" },
  REJECTED: { badge: "bg-rose-50 text-rose-700 ring-rose-200", dot: "bg-rose-500" },
  SETTLED: { badge: "bg-violet-50 text-violet-700 ring-violet-200", dot: "bg-violet-500" },
};

const kpiColorMap: Record<string, string> = {
  blue: "bg-blue-50 text-blue-600 ring-1 ring-blue-100",
  amber: "bg-amber-50 text-amber-600 ring-1 ring-amber-100",
  violet: "bg-violet-50 text-violet-600 ring-1 ring-violet-100",
  rose: "bg-rose-50 text-rose-600 ring-1 ring-rose-100",
};

function money(paise: number) {
  return new Intl.NumberFormat("en-IN", { style: "currency", currency: "INR", maximumFractionDigits: 0 }).format((paise || 0) / 100);
}

function StatusBadge({ status }: { status: string }) {
  const style = statusStyle[status] || { badge: "bg-slate-100 text-slate-700 ring-slate-200", dot: "bg-slate-400" };
  return (
    <span className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-1 text-[11px] font-semibold ring-1 ring-inset ${style.badge}`}>
      <span className={`h-1.5 w-1.5 rounded-full ${style.dot}`} />
      {status.replace(/_/g, " ")}
    </span>
  );
}

export default function Home() {
  const [claims, setClaims] = useState<Claim[]>([]);
  const [dashboard, setDashboard] = useState<DashboardData | null>(null);
  const [selected, setSelected] = useState<ClaimDetail | null>(null);
  const [tab, setTab] = useState("Claims");
  const [search, setSearch] = useState("");
  const [createOpen, setCreateOpen] = useState(false);
  const [toast, setToast] = useState("");
  const [busy, setBusy] = useState(false);
  const [reviewAction, setReviewAction] = useState<string | null>(null);
  const [reviewComments, setReviewComments] = useState("");

  async function load() {
    const [claimsRes, dashRes] = await Promise.all([fetch(`${API}/api/claims`), fetch(`${API}/api/dashboard`)]);
    setClaims(await claimsRes.json());
    setDashboard(await dashRes.json());
  }

  async function openClaim(id: number) {
    const res = await fetch(`${API}/api/claims/${id}`);
    setSelected(await res.json());
  }

  useEffect(() => {
    let active = true;
    Promise.all([fetch(`${API}/api/claims`), fetch(`${API}/api/dashboard`)])
      .then(async ([claimsRes, dashRes]) => {
        const [claimsData, dashData] = await Promise.all([claimsRes.json(), dashRes.json()]);
        if (active) {
          setClaims(claimsData);
          setDashboard(dashData);
        }
      });
    return () => { active = false; };
  }, []);

  const filtered = claims.filter(c =>
    `${c.patient_name} ${c.policy_number} ${c.hospital_name} ${c.diagnosis} ${c.id}`.toLowerCase().includes(search.toLowerCase()));

  const chartData = useMemo(() => dashboard ? Object.entries(dashboard.status_counts).map(([name, value]) => ({ name: name.replace(/_/g, " "), value })) : [], [dashboard]);

  async function createClaim(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = new FormData(e.currentTarget);
    const res = await fetch(`${API}/api/claims`, {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        patient_name: form.get("patient_name"), policy_number: form.get("policy_number"),
        hospital_name: form.get("hospital_name"), diagnosis: form.get("diagnosis"),
        admission_date: form.get("admission_date") || null,
        discharge_date: form.get("discharge_date") || null,
        total_bill: Math.round(Number(form.get("total_bill") || 0) * 100),
      }),
    });
    if (!res.ok) return setToast("Could not create claim");
    setCreateOpen(false); setToast("Claim created"); await load();
  }

  async function uploadDocument(e: React.FormEvent<HTMLFormElement>, claimId: number) {
    e.preventDefault();
    const formEl = e.currentTarget;
    const form = new FormData(formEl);
    const files = form.getAll("file").filter((f): f is File => f instanceof File && f.size > 0);
    const docType = form.get("document_type") as string;
    if (!files.length) return;
    setBusy(true);
    try {
      let uploaded = 0;
      for (const file of files) {
        const body = new FormData();
        body.append("file", file);
        if (docType) body.append("document_type", docType);
        const res = await fetch(`${API}/api/claims/${claimId}/documents`, { method: "POST", body });
        if (res.ok) uploaded++;
      }
      if (uploaded === 0) { setToast("Upload failed"); return; }
      setToast(`Uploaded ${uploaded} document${uploaded > 1 ? "s" : ""}`);
      formEl.reset();
      await openClaim(claimId); await load();
    } catch {
      setToast("Network error: could not reach backend");
    } finally {
      setBusy(false);
    }
  }

  async function analyze(id: number) {
    setBusy(true);
    try {
      const res = await fetch(`${API}/api/claims/${id}/analyze`, { method: "POST" });
      if (!res.ok) {
        const err = await res.json().catch(() => ({}));
        setToast(err.detail || "Analysis failed");
        return;
      }
      setToast("Claim analysis completed");
      await openClaim(id); await load();
    } catch {
      setToast("Network error: could not reach backend");
    } finally {
      setBusy(false);
    }
  }

  async function review(id: number, action: string) {
    setBusy(true);
    try {
      const res = await fetch(`${API}/api/claims/${id}/review`, {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ reviewer: "Claims Reviewer", action, comments: reviewComments }),
      });
      if (!res.ok) { setToast((await res.json()).detail || "Review action failed"); return; }
      setToast(`Claim ${action.toLowerCase()}d`);
      await openClaim(id); await load();
    } catch {
      setToast("Network error: could not reach backend");
    } finally {
      setBusy(false);
    }
  }

  useEffect(() => {
    if (!toast) return;
    const timer = setTimeout(() => setToast(""), 3000);
    return () => clearTimeout(timer);
  }, [toast]);

  const navItems: [string, LucideIcon][] = [
    ["Dashboard", LayoutDashboard],
    ["Claims", ClipboardCheck],
    ["Documents", FileText],
    ["Patients", Users],
  ];

  return (
    <main className="min-h-screen bg-[#f4f7fb] text-[#172033]">
      {/* Sidebar */}
      <aside className="fixed left-0 top-0 z-20 flex h-screen w-[236px] flex-col justify-between border-r border-slate-200/80 bg-white px-4 py-6">
        <div>
          <div className="mb-8 flex items-center gap-3 px-1">
            <div className="grid h-10 w-10 place-items-center rounded-xl bg-gradient-to-br from-[#3157d5] to-[#4f46e5] text-white shadow-sm shadow-blue-500/20">
              <ShieldCheck size={20} />
            </div>
            <div>
              <p className="text-sm font-bold tracking-tight text-slate-900">Claims Copilot</p>
              <p className="text-[10px] font-semibold tracking-wider text-slate-400">CASHLESS NETWORK</p>
            </div>
          </div>

          <nav className="space-y-1">
            {navItems.map(([name, Icon]) => {
              const active = tab === name;
              return (
                <button
                  key={name}
                  onClick={() => setTab(name)}
                  className={`flex w-full items-center justify-between rounded-xl px-3 py-2.5 text-sm transition-all ${
                    active
                      ? "bg-[#edf2ff] font-semibold text-[#3157d5] shadow-xs"
                      : "font-medium text-slate-600 hover:bg-slate-50 hover:text-slate-900"
                  }`}
                >
                  <span className="flex items-center gap-3">
                    <Icon size={18} />
                    {name}
                  </span>
                  {name === "Claims" && claims.length > 0 && (
                    <span className={`rounded-full px-2 py-0.5 text-[10px] font-bold ${active ? "bg-[#3157d5] text-white" : "bg-slate-100 text-slate-600"}`}>
                      {claims.length}
                    </span>
                  )}
                </button>
              );
            })}
          </nav>
        </div>

        <div className="rounded-xl border border-slate-200/80 bg-slate-50/70 p-3">
          <div className="flex items-center gap-2.5">
            <div className="grid h-8 w-8 shrink-0 place-items-center rounded-full bg-slate-900 text-xs font-bold text-white">CR</div>
            <div className="min-w-0">
              <p className="truncate text-xs font-bold text-slate-900">Claims Reviewer</p>
              <p className="truncate text-[10px] text-slate-500">Claims operations</p>
            </div>
          </div>
        </div>
      </aside>

      {/* Main Content */}
      <section className="ml-[236px] min-h-screen">
        <header className="sticky top-0 z-10 flex h-[72px] items-center justify-between border-b border-slate-200/80 bg-white/90 px-8 backdrop-blur-md">
          <div>
            <h1 className="text-xl font-bold tracking-tight text-slate-900">{tab}</h1>
            <p className="text-xs text-slate-500">AI-assisted cashless claim operations workspace</p>
          </div>
          <div className="flex items-center gap-3">
            <div className="flex items-center gap-2 rounded-xl border border-slate-200 bg-slate-50/80 px-3.5 py-2 text-slate-400 transition-colors focus-within:border-[#3157d5] focus-within:bg-white focus-within:ring-2 focus-within:ring-blue-500/10">
              <Search size={15} />
              <input
                value={search}
                onChange={e => setSearch(e.target.value)}
                placeholder="Search claims, policy, hospital..."
                className="w-56 bg-transparent text-sm text-slate-800 placeholder:text-slate-400 outline-none"
              />
            </div>
            <button
              onClick={() => setCreateOpen(true)}
              className="flex items-center gap-2 rounded-xl bg-[#3157d5] px-4 py-2.5 text-sm font-semibold text-white shadow-sm shadow-blue-600/20 transition-all hover:bg-[#2748b8] active:scale-[0.98]"
            >
              <Plus size={16} />
              New claim
            </button>
          </div>
        </header>

        <div className="p-8">
          {/* Dashboard Tab */}
          {tab === "Dashboard" && dashboard && (
            <div className="space-y-6">
              <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
                {([
                  ["Total claims", dashboard.total_claims, ClipboardCheck, "blue", "All intake records"],
                  ["Open claims", dashboard.open_claims, Activity, "amber", "Awaiting action"],
                  ["Total exposure", money(dashboard.total_exposure_paise), CircleDollarSign, "violet", "Declared bill value"],
                  ["Unresolved findings", dashboard.unresolved_findings, AlertTriangle, "rose", "Requires human review"],
                ] as [string, string | number, LucideIcon, string, string][]).map(([label, value, Icon, color, sub]) => (
                  <div key={label} className="rounded-2xl border border-slate-200/80 bg-white p-5 shadow-xs transition-all hover:shadow-md">
                    <div className="mb-3 flex items-center justify-between">
                      <span className="text-xs font-semibold text-slate-500">{label}</span>
                      <div className={`rounded-xl p-2.5 ${kpiColorMap[color]}`}>
                        <Icon size={18} />
                      </div>
                    </div>
                    <p className="text-2xl font-bold tracking-tight text-slate-900">{value}</p>
                    <p className="mt-1 text-[11px] text-slate-400">{sub}</p>
                  </div>
                ))}
              </div>

              <div className="rounded-2xl border border-slate-200/80 bg-white p-6 shadow-xs">
                <div className="mb-5 flex items-center justify-between">
                  <div>
                    <h2 className="text-sm font-bold text-slate-900">Claims by status</h2>
                    <p className="text-xs text-slate-400">Live distribution across workflow stages</p>
                  </div>
                </div>
                <div className="h-72">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={chartData}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" vertical={false} />
                      <XAxis dataKey="name" fontSize={11} tickLine={false} axisLine={false} stroke="#64748b" />
                      <YAxis allowDecimals={false} fontSize={11} tickLine={false} axisLine={false} stroke="#64748b" />
                      <Tooltip
                        cursor={{ fill: "#f1f5f9" }}
                        contentStyle={{ borderRadius: "12px", border: "1px solid #e2e8f0", boxShadow: "0 4px 12px rgba(0,0,0,0.06)", fontSize: "12px" }}
                      />
                      <Bar dataKey="value" fill="#3157d5" radius={[6, 6, 0, 0]} maxBarSize={48} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              </div>
            </div>
          )}

          {/* Claims & Documents Table */}
          {(tab === "Claims" || tab === "Documents") && (
            <div className="overflow-hidden rounded-2xl border border-slate-200/80 bg-white shadow-xs">
              <table className="w-full text-left">
                <thead className="border-b border-slate-200/80 bg-slate-50/80 text-[11px] font-semibold uppercase tracking-wider text-slate-500">
                  <tr>
                    <th className="px-6 py-3.5">Claim</th>
                    <th className="px-6 py-3.5">Patient</th>
                    <th className="px-6 py-3.5">Hospital</th>
                    <th className="px-6 py-3.5">Bill</th>
                    {tab === "Documents" && <th className="px-6 py-3.5">Docs / Findings</th>}
                    <th className="px-6 py-3.5">Status</th>
                    <th className="px-6 py-3.5">Pending Action</th>
                    <th className="w-10"></th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {filtered.map(c => (
                    <tr key={c.id} onClick={() => openClaim(c.id)} className="group cursor-pointer text-sm transition-colors hover:bg-slate-50/80">
                      <td className="px-6 py-4">
                        <p className="font-bold text-slate-900 group-hover:text-[#3157d5]">CC-{String(c.id).padStart(5, "0")}</p>
                        <p className="text-xs text-slate-400">{c.policy_number || "Policy pending"}</p>
                      </td>
                      <td className="px-6 py-4 font-medium text-slate-800">{c.patient_name || "Unidentified"}</td>
                      <td className="px-6 py-4 text-slate-600">{c.hospital_name || "—"}</td>
                      <td className="px-6 py-4 font-semibold text-slate-900">{money(c.total_bill)}</td>
                      {tab === "Documents" && (
                        <td className="px-6 py-4 text-xs text-slate-600">
                          <span className="mr-2 rounded-md bg-slate-100 px-2 py-0.5 font-semibold">{c.document_count ?? 0} docs</span>
                          <span className="rounded-md bg-amber-50 px-2 py-0.5 font-semibold text-amber-700">{c.finding_count ?? 0} findings</span>
                        </td>
                      )}
                      <td className="px-6 py-4"><StatusBadge status={c.status} /></td>
                      <td className="px-6 py-4 text-xs text-slate-500">{c.pending_action}</td>
                      <td className="pr-5 text-slate-300 transition-transform group-hover:translate-x-0.5 group-hover:text-slate-500">
                        <ChevronRight size={16} />
                      </td>
                    </tr>
                  ))}
                  {!filtered.length && (
                    <tr>
                      <td colSpan={tab === "Documents" ? 8 : 7} className="py-16 text-center text-sm text-slate-400">
                        No claims match your search
                      </td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>
          )}

          {/* Patients Directory View */}
          {tab === "Patients" && (
            <div className="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-3">
              {filtered.map(c => (
                <div
                  key={c.id}
                  onClick={() => openClaim(c.id)}
                  className="cursor-pointer rounded-2xl border border-slate-200/80 bg-white p-5 shadow-xs transition-all hover:border-blue-200 hover:shadow-md"
                >
                  <div className="flex items-start justify-between gap-2">
                    <div>
                      <p className="text-base font-bold text-slate-900">{c.patient_name || "Unidentified"}</p>
                      <p className="text-xs font-medium text-slate-400">{c.policy_number || "Policy pending"} · CC-{String(c.id).padStart(5, "0")}</p>
                    </div>
                    <StatusBadge status={c.status} />
                  </div>
                  <div className="mt-4 space-y-2 border-t border-slate-100 pt-3 text-xs text-slate-600">
                    <p className="flex items-center gap-2"><Building2 size={14} className="text-slate-400" /> {c.hospital_name || "—"}</p>
                    <p className="flex items-center gap-2"><Activity size={14} className="text-slate-400" /> {c.diagnosis || "Diagnosis pending"}</p>
                    <p className="flex items-center gap-2"><Calendar size={14} className="text-slate-400" /> {c.admission_date || "—"} → {c.discharge_date || "—"}</p>
                  </div>
                  <div className="mt-4 flex items-center justify-between border-t border-slate-100 pt-3">
                    <span className="text-xs text-slate-400">Declared bill</span>
                    <span className="text-sm font-bold text-slate-900">{money(c.total_bill)}</span>
                  </div>
                </div>
              ))}
              {!filtered.length && (
                <div className="col-span-full rounded-2xl border border-dashed border-slate-200 bg-white py-16 text-center text-sm text-slate-400">
                  No patients found
                </div>
              )}
            </div>
          )}
        </div>
      </section>

      {/* Create Claim Modal */}
      {createOpen && (
        <div className="fixed inset-0 z-40 grid place-items-center bg-slate-950/40 p-4 backdrop-blur-xs">
          <form onSubmit={createClaim} className="w-full max-w-xl rounded-2xl border border-slate-200 bg-white p-6 shadow-2xl">
            <div className="mb-5 flex items-center justify-between">
              <div>
                <h2 className="text-lg font-bold text-slate-900">Create insurance claim</h2>
                <p className="text-xs text-slate-400">Enter patient and admission details to start intake</p>
              </div>
              <button type="button" onClick={() => setCreateOpen(false)} className="rounded-lg p-1.5 text-slate-400 hover:bg-slate-100 hover:text-slate-700">
                <X size={18} />
              </button>
            </div>
            <div className="grid grid-cols-2 gap-3.5">
              {[
                ["patient_name", "Patient name"],
                ["policy_number", "Policy number"],
                ["hospital_name", "Hospital name"],
                ["diagnosis", "Diagnosis"],
                ["admission_date", "Admission date"],
                ["discharge_date", "Discharge date"],
                ["total_bill", "Declared bill (₹)"],
              ].map(([name, label]) => (
                <label key={name} className="text-xs font-semibold text-slate-600">
                  {label}
                  <input
                    required={name === "patient_name"}
                    name={name}
                    type={name.includes("date") ? "date" : name === "total_bill" ? "number" : "text"}
                    className="mt-1.5 w-full rounded-xl border border-slate-200 bg-slate-50/50 px-3 py-2.5 text-sm text-slate-900 outline-none transition-colors focus:border-[#3157d5] focus:bg-white"
                  />
                </label>
              ))}
            </div>
            <button className="mt-6 w-full rounded-xl bg-[#3157d5] py-3 text-sm font-bold text-white shadow-sm transition-colors hover:bg-[#2748b8]">
              Create claim
            </button>
          </form>
        </div>
      )}

      {/* Claim Detail Drawer */}
      {selected && (
        <div className="fixed inset-0 z-30 flex justify-end bg-slate-950/30 backdrop-blur-xs">
          <div className="h-full w-full max-w-[680px] overflow-y-auto bg-white shadow-2xl">
            <div className="sticky top-0 z-10 flex items-center justify-between border-b border-slate-200/80 bg-white/95 px-6 py-4 backdrop-blur-md">
              <div>
                <p className="text-xs font-semibold text-slate-400">CLAIM CC-{String(selected.id).padStart(5, "0")}</p>
                <h2 className="text-lg font-bold text-slate-900">{selected.patient_name || "Unidentified patient"}</h2>
              </div>
              <button onClick={() => setSelected(null)} className="rounded-xl border border-slate-200 p-2 text-slate-500 hover:bg-slate-50 hover:text-slate-900">
                <X size={18} />
              </button>
            </div>

            <div className="space-y-6 p-6">
              <div className="flex items-center justify-between rounded-2xl border border-slate-200/80 bg-gradient-to-r from-slate-50 to-blue-50/40 p-4">
                <div>
                  <p className="mb-1.5 text-[11px] font-semibold uppercase tracking-wider text-slate-400">Current Status</p>
                  <StatusBadge status={selected.status} />
                </div>
                <div className="text-right">
                  <p className="text-[11px] font-semibold uppercase tracking-wider text-slate-400">Declared Bill</p>
                  <p className="mt-0.5 text-xl font-bold text-slate-900">{money(selected.total_bill)}</p>
                </div>
              </div>

              <div className="grid grid-cols-2 gap-3 sm:grid-cols-3">
                {[
                  ["Policy", selected.policy_number || "—"],
                  ["Hospital", selected.hospital_name || "—"],
                  ["Diagnosis", selected.diagnosis || "—"],
                  ["Admission", selected.admission_date || "—"],
                  ["Discharge", selected.discharge_date || "—"],
                  ["Owner", selected.assigned_to || "—"],
                ].map(([k, v]) => (
                  <div key={k} className="rounded-xl border border-slate-200/80 bg-slate-50/40 p-3">
                    <p className="text-[10px] font-bold uppercase tracking-wider text-slate-400">{k}</p>
                    <p className="mt-1 truncate text-sm font-semibold text-slate-800" title={v}>{v}</p>
                  </div>
                ))}
              </div>

              <div className="flex flex-wrap gap-2">
                <button
                  disabled={busy}
                  onClick={() => analyze(selected.id)}
                  className="flex flex-1 items-center justify-center gap-2 rounded-xl bg-[#3157d5] px-4 py-2.5 text-sm font-bold text-white shadow-sm transition-all hover:bg-[#2748b8] disabled:opacity-50"
                >
                  <Sparkles size={16} />
                  Run analysis
                </button>
                {!["APPROVED", "SETTLED", "REJECTED"].includes(selected.status) && (
                  <button
                    onClick={() => { setReviewComments(""); setReviewAction("APPROVE"); }}
                    className="flex items-center gap-1.5 rounded-xl border border-emerald-200 bg-emerald-50/50 px-3.5 py-2.5 text-sm font-bold text-emerald-700 hover:bg-emerald-100/70"
                  >
                    <CheckCircle2 size={16} />
                    Approve
                  </button>
                )}
                <button
                  onClick={() => { setReviewComments(""); setReviewAction("QUERY"); }}
                  className="rounded-xl border border-amber-200 bg-amber-50/50 px-3.5 py-2.5 text-sm font-bold text-amber-700 hover:bg-amber-100/70"
                >
                  Query
                </button>
                <button
                  onClick={() => { setReviewComments(""); setReviewAction("REJECT"); }}
                  className="rounded-xl border border-rose-200 bg-rose-50/50 px-3.5 py-2.5 text-sm font-bold text-rose-700 hover:bg-rose-100/70"
                >
                  Reject
                </button>
                {selected.status === "APPROVED" && (
                  <button
                    onClick={() => { setReviewComments(""); setReviewAction("SETTLE"); }}
                    className="rounded-xl border border-violet-200 bg-violet-50/50 px-3.5 py-2.5 text-sm font-bold text-violet-700 hover:bg-violet-100/70"
                  >
                    Settle
                  </button>
                )}
              </div>

              <section>
                <h3 className="mb-3 text-sm font-bold text-slate-900">Documents</h3>
                <form onSubmit={e => uploadDocument(e, selected.id)} className="mb-3 flex items-center gap-2 rounded-xl border border-dashed border-slate-300 bg-slate-50/60 p-2.5">
                  <input name="file" type="file" multiple accept=".pdf,.jpg,.jpeg,.png" required className="min-w-0 flex-1 text-xs text-slate-600 file:mr-3 file:rounded-lg file:border-0 file:bg-white file:px-3 file:py-1.5 file:text-xs file:font-semibold file:text-slate-700 file:shadow-xs" />
                  <select name="document_type" className="rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-700">
                    <option value="">Auto</option>
                    {["BILL", "POLICY", "PRESCRIPTION", "DISCHARGE"].map(t => <option key={t}>{t}</option>)}
                  </select>
                  <button disabled={busy} className="flex items-center gap-1.5 rounded-lg bg-slate-900 px-3 py-1.5 text-xs font-bold text-white hover:bg-slate-800">
                    <Upload size={14} />
                    Upload
                  </button>
                </form>
                <div className="space-y-2">
                  {selected.documents.map(d => (
                    <div key={d.id} className="flex items-center justify-between rounded-xl border border-slate-200/80 p-3 transition-colors hover:bg-slate-50">
                      <div className="flex items-center gap-3">
                        <div className="rounded-lg bg-blue-50 p-2 text-blue-600"><FileText size={16} /></div>
                        <div>
                          <p className="text-xs font-bold text-slate-800">{d.filename}</p>
                          <p className="text-[11px] text-slate-400">{d.document_type} · {d.extraction_status}</p>
                        </div>
                      </div>
                      <a href={`${API}${d.file_url}`} target="_blank" rel="noreferrer" className="rounded-lg px-2.5 py-1 text-xs font-bold text-[#3157d5] hover:bg-blue-50">
                        Open
                      </a>
                    </div>
                  ))}
                </div>
              </section>

              <section>
                <h3 className="mb-3 text-sm font-bold text-slate-900">Extracted bill items</h3>
                {selected.line_items?.length ? (
                  <div className="overflow-hidden rounded-xl border border-slate-200/80">
                    <table className="w-full text-xs">
                      <thead className="bg-slate-50 text-slate-500">
                        <tr>
                          <th className="px-3.5 py-2.5 text-left font-semibold">Description</th>
                          <th className="px-3.5 py-2.5 font-semibold">Qty</th>
                          <th className="px-3.5 py-2.5 text-right font-semibold">Unit price</th>
                          <th className="px-3.5 py-2.5 text-right font-semibold">Amount</th>
                        </tr>
                      </thead>
                      <tbody>
                        {selected.line_items.map(i => (
                          <tr key={i.id} className="border-t border-slate-100">
                            <td className="px-3.5 py-2.5 font-medium text-slate-800">{i.description}</td>
                            <td className="px-3.5 py-2.5 text-center text-slate-600">{i.quantity}</td>
                            <td className="px-3.5 py-2.5 text-right text-slate-600">{money(i.unit_price)}</td>
                            <td className="px-3.5 py-2.5 text-right font-bold text-slate-900">{money(i.amount)}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                ) : (
                  <p className="rounded-xl border border-dashed border-slate-200 py-5 text-center text-xs text-slate-400">
                    No itemized bill data extracted
                  </p>
                )}
              </section>

              <section>
                <h3 className="mb-3 flex items-center gap-2 text-sm font-bold text-slate-900">
                  Findings
                  <span className="rounded-full bg-slate-100 px-2 py-0.5 text-xs font-semibold text-slate-600">{selected.findings.length}</span>
                </h3>
                <div className="space-y-2.5">
                  {selected.findings.map(f => (
                    <div key={f.id} className={`rounded-xl border border-slate-200/80 border-l-4 p-4 ${f.severity === "HIGH" ? "border-l-rose-500" : "border-l-amber-500"}`}>
                      <div className="flex items-start justify-between gap-2">
                        <div>
                          <span className={`mr-2 rounded px-1.5 py-0.5 text-[10px] font-bold ${f.severity === "HIGH" ? "bg-rose-50 text-rose-700" : "bg-amber-50 text-amber-700"}`}>
                            {f.severity}
                          </span>
                          <span className="text-xs font-bold text-slate-900">{f.title}</span>
                        </div>
                        <span className="shrink-0 text-[10px] font-medium text-slate-400">{f.confidence}% confidence</span>
                      </div>
                      <p className="mt-2 text-xs leading-5 text-slate-600">{f.description}</p>
                      {f.source_reference && (
                        <p className="mt-2 inline-block rounded-md bg-blue-50 px-2.5 py-1 text-[10px] font-semibold text-blue-700">
                          {f.source_reference}
                        </p>
                      )}
                    </div>
                  ))}
                </div>
              </section>

              <section>
                <h3 className="mb-3 text-sm font-bold text-slate-900">Audit timeline</h3>
                <div className="border-l-2 border-slate-200 pl-4">
                  {selected.audit.map(a => (
                    <div key={a.id} className="relative mb-4 last:mb-0">
                      <div className="absolute -left-[21px] top-1 h-2.5 w-2.5 rounded-full bg-[#3157d5] ring-4 ring-white" />
                      <p className="text-xs font-bold text-slate-800">{a.event}</p>
                      <p className="mt-0.5 text-[11px] text-slate-500">{a.details}</p>
                      <p className="mt-1 text-[10px] text-slate-400">{a.actor} · {new Date(a.created_at).toLocaleString()}</p>
                    </div>
                  ))}
                </div>
              </section>
            </div>
          </div>
        </div>
      )}

      {/* Review Confirmation Modal */}
      {reviewAction && selected && (
        <div className="fixed inset-0 z-50 grid place-items-center bg-slate-950/40 p-4 backdrop-blur-xs">
          <div className="w-full max-w-md rounded-2xl border border-slate-200 bg-white p-6 shadow-2xl">
            <h3 className="text-base font-bold text-slate-900">
              {reviewAction === "SETTLE" ? "Confirm settlement" : `${reviewAction.charAt(0)}${reviewAction.slice(1).toLowerCase()} claim`}
            </h3>
            <p className="mt-1 text-xs text-slate-500">CC-{String(selected.id).padStart(5, "0")} · {selected.patient_name}</p>
            <textarea
              value={reviewComments}
              onChange={e => setReviewComments(e.target.value)}
              placeholder="Reviewer comments"
              className="mt-4 h-28 w-full resize-none rounded-xl border border-slate-200 bg-slate-50/50 p-3 text-sm outline-none focus:border-[#3157d5] focus:bg-white"
            />
            <div className="mt-4 flex justify-end gap-2">
              <button onClick={() => setReviewAction(null)} className="rounded-xl border border-slate-200 px-4 py-2 text-sm font-semibold text-slate-700 hover:bg-slate-50">
                Cancel
              </button>
              <button
                disabled={busy}
                onClick={async () => { await review(selected.id, reviewAction); setReviewAction(null); }}
                className="rounded-xl bg-slate-900 px-4 py-2 text-sm font-bold text-white hover:bg-slate-800 disabled:opacity-50"
              >
                Confirm
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Toast */}
      {toast && (
        <div className="fixed bottom-6 left-1/2 z-50 flex -translate-x-1/2 items-center gap-2 rounded-xl bg-slate-900 px-4 py-3 text-sm font-semibold text-white shadow-xl">
          <CheckCircle2 size={16} className="text-emerald-400" />
          {toast}
        </div>
      )}
    </main>
  );
}
