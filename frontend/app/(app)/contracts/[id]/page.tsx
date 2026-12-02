"use client";
import {useMutation, useQueryClient} from "@tanstack/react-query";
import {
  AlertTriangle, ArrowLeft, Check, CheckCircle2, FileText, GitBranch, Lock, Pencil, Plus, Quote, RefreshCw, Sparkles, Trash2, Upload,
} from "lucide-react";
import Link from "next/link";
import {useParams} from "next/navigation";
import {useEffect, useMemo, useRef, useState} from "react";
import {toast} from "sonner";
import {Badge, Button, Card, ErrorState, Field, InlineError, LoadingRows, Modal, SourceChip, StatusBadge, Tabs, cx} from "@/components/ui";
import {api, errorMessage, newKey} from "@/lib/api";
import {date, money, plural} from "@/lib/format";
import {CurrencyPicker, TimezonePicker} from "@/components/pickers";
import {FEE_PERIOD, SCOPE, describeSchedule, describeSla, fieldValue as humanValue, periodLabel} from "@/lib/labels";
import {uploadDocument, useRegistry} from "@/lib/registry";
import type {Contract, ExtractedField, Obligation, SourceRef, Version} from "@/lib/types";
import {useWorkspace, useWsQuery} from "@/lib/workspace";

type Selected = {documentId?: string; page: number; quote: string} | null;

function highlight(text: string, quote?: string) {
  if (!quote) return text;
  const needle = quote.replace(/\s+/g, " ").trim().slice(0, 80).toLowerCase();
  const flat = text.replace(/\s+/g, " ");
  const at = flat.toLowerCase().indexOf(needle);
  if (at < 0) return flat;
  return <>{flat.slice(0, at)}<mark data-highlight className="rounded bg-warning-soft px-0.5 text-ink ring-2 ring-warning/40">{flat.slice(at, at + quote.length)}</mark>{flat.slice(at + quote.length)}</>;
}

function AddDocument({mutate}: {mutate: Mutate}) {
  const {ws} = useWorkspace();
  const [uploading, setUploading] = useState(false);
  const [error, setError] = useState<unknown>(null);
  const busy = uploading || mutate.isPending;
  const pick = async (file?: File) => {
    if (!file) return;
    setUploading(true); setError(null);
    try {
      const doc = await uploadDocument(ws, file, "annexure");
      mutate.mutate({path: "documents", body: {document_ids: [doc.id]}}, {onSuccess: () => toast.success("Document added and the contract was re-read.")});
    } catch (e) { setError(e); }
    finally { setUploading(false); }
  };
  return (
    <span className="ml-auto shrink-0">
      <label className={cx("inline-flex h-7 cursor-pointer items-center gap-1.5 rounded-md border border-line px-2 text-xs font-medium text-muted hover:text-ink", busy && "pointer-events-none opacity-60")}>
        <Upload className="size-3.5" aria-hidden />{busy ? "Reading…" : "Add document"}
        <input type="file" className="sr-only" accept=".pdf,.docx,.xlsx,.csv,.png,.jpg,.jpeg,.txt" onChange={(e) => { void pick(e.target.files?.[0]); e.target.value = ""; }} />
      </label>
      {error ? <span role="alert" className="ml-2 text-xs text-danger">{errorMessage(error)}</span> : null}
    </span>
  );
}

function SourceViewer({version, selected, mutate}: {version: Version; selected: Selected; mutate: Mutate}) {
  const docs = version.documents;
  const [docId, setDocId] = useState(docs[0]?.id);
  const pane = useRef<HTMLDivElement>(null);
  const detail = useWsQuery<{pages: {number: number; text: string}[]; title: string; status: string; error: string}>(docId ? `documents/${docId}` : null);
  useEffect(() => {
    if (selected?.documentId && selected.documentId !== docId) setDocId(selected.documentId);
  }, [selected, docId]);
  useEffect(() => {
    if (!selected) return;
    const timer = setTimeout(() => pane.current?.querySelector("[data-highlight]")?.scrollIntoView({block: "center", behavior: "smooth"}), 60);
    return () => clearTimeout(timer);
  }, [selected, detail.data]);
  if (!docs.length) return <div className="p-6 text-sm text-muted">No source documents attached. Approval is blocked until the signed package is attached.</div>;
  return (
    <div className="flex h-full flex-col">
      <div className="flex items-center gap-2 overflow-x-auto border-b border-line px-3 py-2">
        {docs.map((d) => <button key={d.id} onClick={() => setDocId(d.id)} className={cx("flex shrink-0 items-center gap-1.5 rounded-md px-2 py-1 text-xs", d.id === docId ? "bg-surface-3 font-medium text-ink" : "text-muted hover:text-ink")}><FileText className="size-3.5" aria-hidden />{d.title.replace(/\.(txt|pdf|docx|xlsx|csv)$/i, "")}</button>)}
        {version.status === "draft" && <AddDocument mutate={mutate} />}
      </div>
      <div ref={pane} className="min-h-0 flex-1 space-y-4 overflow-y-auto bg-surface-2/40 p-4" aria-label="Source document">
        {detail.isLoading && <LoadingRows rows={4} />}
        {detail.data?.status === "needs_manual" && <p className="rounded-lg bg-warning-soft p-3 text-sm text-ink">{detail.data.error} Enter the terms manually; approval still requires a cited source or recorded rationale.</p>}
        {detail.data?.pages.map((p) => (
          <article key={p.number} className={cx("rounded-lg border bg-surface p-4 shadow-card", selected?.page === p.number ? "border-warning/50" : "border-line")}>
            <div className="mb-2 text-[11px] font-medium uppercase tracking-wide text-faint">Page {p.number}</div>
            <p className="whitespace-pre-wrap text-[13px] leading-relaxed text-ink/90">{selected?.page === p.number ? highlight(p.text, selected.quote) : p.text}</p>
          </article>
        ))}
      </div>
    </div>
  );
}

function fieldValue(f: ExtractedField) {
  return humanValue(f.path, f.normalized);
}

function FieldsPanel({contract, version, onSource, mutate}: {contract: Contract; version: Version; onSource: (s: Selected) => void; mutate: Mutate}) {
  const editable = version.status === "draft";
  const [correcting, setCorrecting] = useState<ExtractedField | null>(null);
  if (!version.fields.length) {
    return (
      <div className="p-6 text-center">
        <Sparkles className="mx-auto size-6 text-violet" aria-hidden />
        <p className="mt-2 text-sm font-medium text-ink">No terms suggested yet</p>
        <p className="text-sm text-muted">Let OpsSentinel read the contract and suggest its key terms, each linked to the page it came from.</p>
        {editable && <Button className="mt-3" variant="ai" busy={mutate.isPending} onClick={() => mutate.mutate({path: "extract", body: {}})}>Read the contract</Button>}
      </div>
    );
  }
  const model = version.fields.find((f) => f.method.startsWith("model:"))?.method.slice(6);
  return (
    <div className="space-y-2 p-4">
      <div className="mb-1 flex flex-wrap items-center gap-2 text-xs text-muted">
        <Badge tone={model ? "violet" : "neutral"} icon={<Sparkles className="size-3" aria-hidden />}>{model ? "Suggested by AI" : "Suggested automatically"}</Badge>
        Check each term against the contract, then accept or correct it.
        {editable && <Button size="sm" variant="ghost" className="ml-auto" busy={mutate.isPending} onClick={() => mutate.mutate({path: "extract", body: {}})} icon={<RefreshCw className="size-3.5" aria-hidden />}>Read again</Button>}
      </div>
      {version.fields.map((f) => {
        const val = fieldValue(f);
        return (
          <div key={f.id} className={cx("rounded-xl border p-3", f.status === "ambiguous" ? "border-danger/40 bg-danger-soft/30" : f.status === "unknown" ? "border-warning/40 bg-warning-soft/30" : "border-line")}>
            <div className="flex items-start justify-between gap-2">
              <div className="min-w-0">
                <div className="text-xs text-muted">{f.label}</div>
                <div className={cx("mt-0.5 text-sm font-medium", val ? "text-ink" : "text-warning")}>{val ?? "Not found — review required"}</div>
              </div>
              <StatusBadge state={f.status} label={f.status_label} />
            </div>
            {f.source_refs.length > 0 && f.status !== "unknown" && <div className="mt-2 flex flex-wrap gap-1.5">{f.source_refs.slice(0, 4).map((s, i) => (
              <button key={i} onClick={() => onSource({documentId: s.document_id, page: s.page, quote: s.quote})} className="rounded-md focus-visible:outline-2"><SourceChip source={s} /></button>
            ))}</div>}
            {editable && !["accepted", "corrected"].includes(f.status) && (
              <div className="mt-2 flex gap-2">
                {f.status === "known" && <Button size="sm" busy={mutate.isPending} onClick={() => mutate.mutate({path: "field", body: {field_id: f.id, decision: "accept"}})} icon={<Check className="size-3.5" aria-hidden />}>Accept</Button>}
                <Button size="sm" variant="ghost" onClick={() => setCorrecting(f)} icon={<Pencil className="size-3.5" aria-hidden />}>{f.status === "known" ? "Correct" : "Enter value"}</Button>
              </div>
            )}
            {f.reviewed_by && <div className="mt-1.5 text-[11px] text-faint">Reviewed by {f.reviewed_by}</div>}
          </div>
        );
      })}
      {correcting && <FieldEditor field={correcting} mutate={mutate} onClose={() => setCorrecting(null)} />}
    </div>
  );
}

function FieldEditor({field, mutate, onClose}: {field: ExtractedField; mutate: Mutate; onClose: () => void}) {
  const v = field.normalized as Record<string, unknown> | string | number | unknown[] | null;
  const [text, setText] = useState(() => {
    if (field.path === "coverage.included_items" && Array.isArray(v)) return (v as {code: string; description: string}[]).map((i) => `${i.code} - ${i.description}`).join("\n");
    if (field.path === "coverage.asset_codes" && Array.isArray(v)) return (v as string[]).join(", ");
    if (field.path === "pm.frequency") return String((v as {kind?: string} | null)?.kind ?? "calendar_quarter");
    if (field.path === "sla.breakdown") return String((v as {hours?: number} | null)?.hours ?? "");
    return v === null || v === undefined ? "" : String(v);
  });
  const build = (): unknown => {
    switch (field.path) {
      case "renewal.notice_days": case "proof.report_days": return Number(text);
      case "pm.frequency": return {kind: text};
      case "sla.breakdown": return {hours: Number(text), clock: "elapsed"};
      case "coverage.included_items": return text.split("\n").map((l) => l.trim()).filter(Boolean).map((l) => {
        const [code, ...rest] = l.split(/\s*[-–:]\s*/); return {code: code.trim(), description: rest.join(" - ").trim()}; });
      case "coverage.asset_codes": return text.split(/[,\n]/).map((x) => x.trim()).filter(Boolean);
      default: return text.trim();
    }
  };
  const input = (() => {
    switch (field.path) {
      case "term.start": case "term.end": return <input type="date" required className="field" value={text} onChange={(e) => setText(e.target.value)} />;
      case "price.annual": case "price.quarterly": case "price.monthly": return <input inputMode="decimal" required className="field num" value={text} onChange={(e) => setText(e.target.value.replace(/[^0-9.]/g, ""))} placeholder="e.g. 600000" />;
      case "renewal.notice_days": return <div className="flex items-center gap-2"><input type="number" min={0} required className="field num w-32" value={text} onChange={(e) => setText(e.target.value)} /><span className="text-sm text-muted">days before the term ends</span></div>;
      case "proof.report_days": return <div className="flex items-center gap-2"><input type="number" min={0} required className="field num w-32" value={text} onChange={(e) => setText(e.target.value)} /><span className="text-sm text-muted">days after each visit</span></div>;
      case "pm.frequency": return <select className="field" value={text} onChange={(e) => setText(e.target.value)}><option value="calendar_week">Once every week</option><option value="calendar_month">Once every month</option><option value="calendar_quarter">Once every calendar quarter</option><option value="annual">Once a year</option></select>;
      case "sla.breakdown": return <div className="flex items-center gap-2"><span className="text-sm text-muted">Within</span><input type="number" min={1} required className="field num w-24" value={text} onChange={(e) => setText(e.target.value)} /><span className="text-sm text-muted">hours of a breakdown report</span></div>;
      case "coverage.included_items": return <textarea className="field min-h-32" value={text} onChange={(e) => setText(e.target.value)} placeholder={"One part per line, e.g.\nPRT-CTR-01 - Compressor contactor"} />;
      case "coverage.asset_codes": return <textarea className="field min-h-24" value={text} onChange={(e) => setText(e.target.value)} placeholder="HVAC-A01, HVAC-A02" />;
      default: return <input className="field" required value={text} onChange={(e) => setText(e.target.value)} />;
    }
  })();
  return (
    <Modal open onOpenChange={(o) => !o && onClose()} title={field.label} description="Enter the value exactly as the signed contract states it.">
      <form className="grid gap-3" onSubmit={(e) => { e.preventDefault(); mutate.mutate({path: "field", body: {field_id: field.id, decision: "correct", value: build()}}, {onSuccess: onClose}); }}>
        {input}
        <InlineError error={mutate.error} />
        <div className="flex justify-end gap-2"><Button type="button" variant="ghost" onClick={onClose}>Cancel</Button><Button variant="primary" busy={mutate.isPending}>Save</Button></div>
      </form>
    </Modal>
  );
}

function TermsPanel({version, mutate}: {version: Version; mutate: Mutate}) {
  const editable = version.status === "draft";
  const fee = version.fee_schedule[0];
  const [form, setForm] = useState({effective_start: version.effective_start ?? "", effective_end: version.effective_end ?? "", timezone: version.timezone,
    currency: version.currency, annual_value: version.annual_value ?? "", notice_days: version.notice_days?.toString() ?? "",
    auto_renews: version.auto_renews === null ? "" : String(version.auto_renews), fee: fee?.amount ?? "", fee_period: fee?.period ?? "calendar_month",
    amendment_note: version.amendment_note});
  const row = (label: string, value: React.ReactNode) => <div className="flex justify-between gap-4 border-b border-line py-2.5 text-sm last:border-0"><span className="text-muted">{label}</span><span className="text-right font-medium text-ink">{value}</span></div>;
  if (!editable) {
    return (
      <div className="p-4">
        {row("Term", `${date(version.effective_start)} – ${date(version.effective_end)} (inclusive)`)}
        {row("Time zone", version.timezone.replace(/_/g, " "))}{row("Annual value", money(version.annual_value, version.currency))}
        {row("Contract fee", version.fee_schedule.map((f) => `${money(f.amount, version.currency)} per ${FEE_PERIOD[f.period] ?? f.period}`).join("; ") || "Not recorded")}
        {row("Renewal notice", version.notice_days === null ? <Badge tone="warning">Unknown</Badge> : `${version.notice_days} days`)}
        {row("Auto-renews", version.auto_renews === null ? "Unknown" : version.auto_renews ? "Yes" : "No")}
        {row("Included parts", version.included_items.map((i) => i.code).join(", ") || "None recorded")}
        {row("Approved", version.approved_at ? `${version.approved_by} · ${date(version.approved_at)}` : "—")}
        {version.monitoring_from && row("Visits checked from", date(version.monitoring_from))}
      </div>
    );
  }
  const changes = () => ({
    effective_start: form.effective_start || null, effective_end: form.effective_end || null, timezone: form.timezone, currency: form.currency,
    annual_value: form.annual_value || null, notice_days: form.notice_days === "" ? null : Number(form.notice_days),
    auto_renews: form.auto_renews === "" ? null : form.auto_renews === "true", amendment_note: form.amendment_note,
    fee_schedule: form.fee ? [{period: form.fee_period, amount: form.fee}] : [],
  });
  return (
    <form className="grid gap-3 p-4" onSubmit={(e) => { e.preventDefault(); mutate.mutate({path: "terms", body: {revision: version.revision, changes: changes()}}, {onSuccess: () => toast.success("Draft terms saved.")}); }}>
      <div className="grid grid-cols-2 gap-3">
        <Field label="Term start"><input type="date" className="field" value={form.effective_start} onChange={(e) => setForm({...form, effective_start: e.target.value})} /></Field>
        <Field label="Term end (inclusive)"><input type="date" className="field" value={form.effective_end} onChange={(e) => setForm({...form, effective_end: e.target.value})} /></Field>
        <Field label="Time zone"><TimezonePicker value={form.timezone} onChange={(timezone) => setForm({...form, timezone})} /></Field>
        <Field label="Currency"><CurrencyPicker value={form.currency} onChange={(currency) => setForm({...form, currency})} /></Field>
        <Field label="Annual value"><input className="field num" inputMode="decimal" value={form.annual_value} onChange={(e) => setForm({...form, annual_value: e.target.value})} /></Field>
        <Field label="Contract fee" hint="Excluding taxes, exactly as the contract states it">
          <div className="flex gap-2">
            <input className="field num min-w-0 flex-1" inputMode="decimal" placeholder="e.g. 45000" value={form.fee} onChange={(e) => setForm({...form, fee: e.target.value.replace(/[^0-9.]/g, "")})} />
            <select aria-label="Billed every" className="field w-36" value={form.fee_period} onChange={(e) => setForm({...form, fee_period: e.target.value})}>
              <option value="calendar_month">per month</option><option value="calendar_quarter">per quarter</option><option value="annual">per year</option>
            </select>
          </div>
        </Field>
        <Field label="Renewal notice (days)" hint="Leave blank if the contract does not state it"><input className="field num" inputMode="numeric" value={form.notice_days} onChange={(e) => setForm({...form, notice_days: e.target.value})} /></Field>
        <Field label="Auto-renews"><select className="field" value={form.auto_renews} onChange={(e) => setForm({...form, auto_renews: e.target.value})}><option value="">Unknown</option><option value="true">Yes</option><option value="false">No</option></select></Field>
      </div>
      {version.number > 1 && <Field label="Amendment note"><input className="field" value={form.amendment_note} onChange={(e) => setForm({...form, amendment_note: e.target.value})} /></Field>}
      <InlineError error={mutate.error} />
      <Button variant="primary" busy={mutate.isPending} className="justify-self-start">Save terms</Button>
    </form>
  );
}

function ObligationsPanel({version, mutate}: {version: Version; mutate: Mutate}) {
  const editable = version.status === "draft";
  const [open, setOpen] = useState(false);
  const [editing, setEditing] = useState<Obligation | null>(null);
  const doc = version.documents[0];
  const blank = {kind: "preventive_maintenance", key: "", title: "", schedule: "calendar_quarter", months: "3", grace: "5", hours: "8",
    end_event: "arrived", confirm: false, report_days: "", page: "1", quote: "", notes: ""};
  const [form, setForm] = useState(blank);
  const startEdit = (o: Obligation) => {
    setEditing(o);
    setForm({...blank, kind: o.kind, key: o.key, title: o.title, schedule: String(o.schedule.kind ?? "calendar_quarter"),
      months: String(o.schedule.months ?? "3"), grace: String(o.schedule.grace_days ?? "0"), hours: String(o.sla.hours ?? "8"),
      end_event: String(o.sla.end_event ?? "arrived"), confirm: Boolean(o.proof.site_confirmation_required),
      report_days: o.proof.report_days ? String(o.proof.report_days) : "", notes: o.notes});
    setOpen(true);
  };
  const save = () => {
    const sched = form.kind === "preventive_maintenance" ? {kind: form.schedule, grace_days: Number(form.grace || 0), ...(form.schedule === "every_n_months" ? {months: Number(form.months), anchor: version.effective_start} : {})} : {};
    const obligation = {key: form.key || form.title.toLowerCase().replace(/[^a-z0-9]+/g, "-").slice(0, 40), kind: form.kind, title: form.title,
      scope_kind: form.kind === "breakdown_response" ? "site" : form.kind === "renewal_notice" ? "contract" : "asset", schedule: sched,
      sla: form.kind === "breakdown_response" ? {hours: Number(form.hours), end_event: form.end_event} : {},
      proof: form.kind === "preventive_maintenance" ? {required: ["asset_id", "service_date"], site_confirmation_required: form.confirm, ...(form.report_days ? {report_days: Number(form.report_days)} : {})} : {},
      source_refs: form.quote && doc ? [{document_id: doc.id, page: Number(form.page), quote: form.quote}] : editing?.source_refs ?? [], notes: form.notes};
    mutate.mutate({path: "obligation", body: {revision: version.revision, obligation}}, {onSuccess: () => { setOpen(false); setEditing(null); setForm(blank); }});
  };
  const describe = (o: Obligation) => o.kind === "preventive_maintenance"
    ? `${describeSchedule(o.schedule)} · ${o.proof.site_confirmation_required ? "needs on-site confirmation" : "vendor report accepted"}`
    : o.kind === "breakdown_response" ? describeSla(o.sla) : "Reviewed obligation";
  return (
    <div className="space-y-2 p-4">
      {version.obligations.length === 0 && <p className="rounded-lg bg-surface-2 p-4 text-sm text-muted">No obligations yet. Each obligation must cite its clause, or record a rationale.</p>}
      {version.obligations.map((o) => (
        <div key={o.id} className="rounded-xl border border-line p-3">
          <div className="flex items-start justify-between gap-2">
            <div><div className="text-sm font-medium text-ink">{o.title}</div><div className="text-xs text-muted">{describe(o)} · {SCOPE[o.scope_kind] ?? ""}</div></div>
            {editable && <div className="flex shrink-0 gap-2"><button aria-label={`Edit ${o.title}`} className="text-faint hover:text-accent" onClick={() => startEdit(o)}><Pencil className="size-4" aria-hidden /></button>
            <button aria-label={`Remove ${o.title}`} className="text-faint hover:text-danger" onClick={() => mutate.mutate({path: "obligation-delete", body: {revision: version.revision, key: o.key}})}><Trash2 className="size-4" aria-hidden /></button></div>}
          </div>
          <div className="mt-2 flex flex-wrap gap-1.5">{o.source_refs.map((s, i) => <SourceChip key={i} source={s} />)}{!o.source_refs.length && o.notes && <Badge>Reason: {o.notes}</Badge>}</div>
        </div>
      ))}
      {editable && <Button size="sm" onClick={() => { setEditing(null); setForm(blank); setOpen(true); }} icon={<Plus className="size-3.5" aria-hidden />}>Add obligation</Button>}
      <Modal open={open} onOpenChange={(o) => { setOpen(o); if (!o) setEditing(null); }} title={editing ? `Edit: ${editing.title}` : "Add obligation"} description="Choose exactly what the signed contract says." wide>
        <form className="grid gap-3" onSubmit={(e) => { e.preventDefault(); save(); }}>
          <div className="grid gap-3 sm:grid-cols-2">
            <Field label="Type"><select className="field" value={form.kind} onChange={(e) => setForm({...form, kind: e.target.value})}><option value="preventive_maintenance">Preventive maintenance</option><option value="breakdown_response">Breakdown response SLA</option><option value="other_reviewed">Other (reviewed)</option></select></Field>
            <Field label="Title"><input className="field" required value={form.title} onChange={(e) => setForm({...form, title: e.target.value})} /></Field>
          </div>
          {form.kind === "preventive_maintenance" && <div className="grid gap-3 sm:grid-cols-4">
            <Field label="Schedule" className="sm:col-span-2"><select className="field" value={form.schedule} onChange={(e) => setForm({...form, schedule: e.target.value})}><option value="calendar_week">Every week</option><option value="calendar_month">Every month</option><option value="calendar_quarter">Every calendar quarter</option><option value="every_n_months">Every few months from term start</option><option value="annual">Once a year</option></select></Field>
            {form.schedule === "every_n_months" && <Field label="Months"><input className="field" value={form.months} onChange={(e) => setForm({...form, months: e.target.value})} /></Field>}
            <Field label="Grace days"><input className="field" value={form.grace} onChange={(e) => setForm({...form, grace: e.target.value})} /></Field>
            <label className="flex items-center gap-2 text-sm sm:col-span-4"><input type="checkbox" checked={form.confirm} onChange={(e) => setForm({...form, confirm: e.target.checked})} /> Site confirmation required (documents alone are not enough)</label>
          </div>}
          {form.kind === "breakdown_response" && <div className="grid gap-3 sm:grid-cols-2">
            <Field label="Elapsed hours"><input className="field" value={form.hours} onChange={(e) => setForm({...form, hours: e.target.value})} /></Field>
            <Field label="Clock stops at"><select className="field" value={form.end_event} onChange={(e) => setForm({...form, end_event: e.target.value})}><option value="acknowledged">Acknowledgement</option><option value="arrived">Arrival on site</option><option value="restored">Restoration</option></select></Field>
          </div>}
          <div className="rounded-xl border border-line bg-surface-2/50 p-3">
            <div className="mb-2 flex items-center gap-1.5 text-xs font-medium text-muted"><Quote className="size-3.5" aria-hidden /> Source citation {doc ? `(${doc.title})` : ""}</div>
            <div className="grid gap-3 sm:grid-cols-[90px_1fr]">
              <Field label="Page"><input className="field" value={form.page} onChange={(e) => setForm({...form, page: e.target.value})} /></Field>
              <Field label="Exact quote" hint={editing?.source_refs.length ? "Leave empty to keep the existing citation." : undefined}><input className="field" value={form.quote} onChange={(e) => setForm({...form, quote: e.target.value})} placeholder="Copy the clause text" /></Field>
            </div>
            <Field label="No clause? Explain why this applies" className="mt-3"><input className="field" value={form.notes} onChange={(e) => setForm({...form, notes: e.target.value})} /></Field>
          </div>
          <InlineError error={mutate.error} />
          <div className="flex justify-end gap-2"><Button type="button" variant="ghost" onClick={() => setOpen(false)}>Cancel</Button><Button variant="primary" busy={mutate.isPending}>{editing ? "Save changes" : "Add to draft"}</Button></div>
        </form>
      </Modal>
    </div>
  );
}

function CoveragePanel({version, mutate}: {version: Version; mutate: Mutate}) {
  const editable = version.status === "draft";
  const assets = useRegistry("assets", editable);
  const sites = useRegistry("sites", editable);
  const [picked, setPicked] = useState<Set<string>>(new Set(version.coverage.map((c) => c.asset_id!).filter(Boolean)));
  useEffect(() => setPicked(new Set(version.coverage.map((c) => c.asset_id!).filter(Boolean))), [version.coverage]);
  const bySite = useMemo(() => {
    const map = new Map<string, typeof version.coverage>();
    version.coverage.forEach((c) => map.set(c.site, [...(map.get(c.site) ?? []), c]));
    return map;
  }, [version.coverage]);
  if (!editable) {
    return (
      <div className="space-y-3 p-4">
        {[...bySite.entries()].map(([site, rows]) => (
          <div key={site}><div className="mb-1.5 text-xs font-medium text-muted">{site} · {plural(rows.length, "item")}</div>
            <div className="flex flex-wrap gap-1.5">{rows.map((r) => <Badge key={r.asset_id}>{r.asset}{r.effective_to ? ` (until ${date(r.effective_to)})` : ""}</Badge>)}</div></div>
        ))}
        {!version.coverage.length && <p className="text-sm text-muted">No asset coverage.</p>}
      </div>
    );
  }
  const siteName = (id?: string) => sites.data?.find((s) => s.id === id)?.name ?? "Site";
  const grouped = new Map<string, typeof assets.data>();
  assets.data?.forEach((a) => grouped.set(a.site_id!, [...(grouped.get(a.site_id!) ?? []), a]));
  return (
    <div className="space-y-4 p-4">
      {assets.isLoading && <LoadingRows rows={3} />}
      {[...grouped.entries()].map(([siteId, rows]) => {
        const all = rows!.every((a) => picked.has(a.id));
        return (
          <fieldset key={siteId} className="rounded-xl border border-line p-3">
            <legend className="px-1 text-xs font-medium text-muted">{siteName(siteId)}</legend>
            <label className="mb-2 flex items-center gap-2 text-xs text-muted"><input type="checkbox" checked={all} onChange={() => setPicked((p) => { const n = new Set(p); rows!.forEach((a) => all ? n.delete(a.id) : n.add(a.id)); return n; })} /> Select all at this site</label>
            <div className="grid grid-cols-2 gap-1.5 sm:grid-cols-3">
              {rows!.map((a) => <label key={a.id} className="flex items-center gap-2 rounded-md px-1.5 py-1 text-sm hover:bg-surface-2"><input type="checkbox" checked={picked.has(a.id)} onChange={() => setPicked((p) => { const n = new Set(p); if (n.has(a.id)) n.delete(a.id); else n.add(a.id); return n; })} /><span className="truncate">{a.external_id || a.name}</span></label>)}
            </div>
          </fieldset>
        );
      })}
      <InlineError error={mutate.error} />
      <Button variant="primary" busy={mutate.isPending} onClick={() => mutate.mutate({path: "coverage", body: {revision: version.revision, asset_ids: [...picked]}}, {onSuccess: () => toast.success(`Coverage set to ${picked.size} asset(s).`)})}>Save coverage ({picked.size})</Button>
    </div>
  );
}

function ApprovePanel({contract, version, mutate}: {contract: Contract; version: Version; mutate: Mutate}) {
  const {can} = useWorkspace();
  const [confirm, setConfirm] = useState(false);
  const todayIso = new Date().toISOString().slice(0, 10);
  const [from, setFrom] = useState(todayIso);
  const ready = version.blockers.length === 0;
  const earlier = from < todayIso;
  return (
    <div className="space-y-4 p-4">
      <div className={cx("rounded-xl border p-4", ready ? "border-success/30 bg-success-soft/40" : "border-warning/30 bg-warning-soft/40")}>
        <div className="flex items-center gap-2 text-sm font-semibold text-ink">{ready ? <CheckCircle2 className="size-4 text-success" aria-hidden /> : <AlertTriangle className="size-4 text-warning" aria-hidden />}{ready ? "Ready for approval" : `${plural(version.blockers.length, "thing")} to fix before approval`}</div>
        {!ready && <ul className="mt-2 list-disc space-y-1 pl-5 text-sm text-ink">{version.blockers.map((b) => <li key={b}>{b}</li>)}</ul>}
      </div>
      <div>
        <h3 className="mb-2 text-sm font-semibold text-ink">What will be monitored</h3>
        {version.preview.map((p) => (
          <div key={p.key} className="mb-2 rounded-xl border border-line p-3">
            <div className="text-sm font-medium text-ink">{p.title}</div>
            {p.error ? <p className="text-sm text-danger">{p.error}</p> : p.periods.length ? <>
              <div className="num text-xs text-muted">{p.period_count} visit{p.period_count === 1 ? "" : "s"} per covered item × {p.scope_count} item{p.scope_count === 1 ? "" : "s"} = {(p.period_count ?? 0) * p.scope_count} checks from today onward</div>
              <div className="mt-2 flex flex-wrap gap-1.5">{p.periods.map((x) => <Badge key={x.key}>{periodLabel(x.key)} · due {date(x.due)}</Badge>)}</div>
            </> : <div className="text-xs text-muted">Checked each time a breakdown ticket is logged.</div>}
          </div>
        ))}
      </div>
      {can("contract.approve") && <Button variant="primary" disabled={!ready} onClick={() => setConfirm(true)} icon={<Lock className="size-4" aria-hidden />}>Approve version {version.number}…</Button>}
      <Modal open={confirm} onOpenChange={setConfirm} title={`Approve ${contract.reference} v${version.number}?`} description="Once approved, these terms are locked and monitoring starts right away. Later changes go through an amendment.">
        <ul className="space-y-1 text-sm text-ink"><li>Term: {date(version.effective_start)} – {date(version.effective_end)}</li><li>{version.obligations.length} requirement{version.obligations.length === 1 ? "" : "s"}, {version.coverage.length} covered item{version.coverage.length === 1 ? "" : "s"}</li><li>Notice period: {version.notice_days === null ? "not stated" : `${version.notice_days} days`}</li></ul>
        <Field label="Start checking visits from" className="mt-4" hint={earlier ? "Visits due since this date with no service report will be flagged as missing." : "Visits due before this date won't be checked, so past months don't raise alarms. Choose an earlier date to review past visits."}>
          <input type="date" className="field w-48" min={version.effective_start ?? undefined} max={version.effective_end ?? undefined} value={from} onChange={(e) => setFrom(e.target.value || todayIso)} />
        </Field>
        <InlineError error={mutate.error} />
        <div className="mt-4 flex justify-end gap-2"><Button variant="ghost" onClick={() => setConfirm(false)}>Cancel</Button>
          <Button variant="primary" busy={mutate.isPending} onClick={() => mutate.mutate({path: "approve", body: {revision: version.revision, monitoring_from: from}, key: newKey()}, {onSuccess: () => { setConfirm(false); toast.success("Approved. Monitoring is live."); }})}>Approve and monitor</Button></div>
      </Modal>
    </div>
  );
}

type Mutate = ReturnType<typeof useContractMutation>;
function useContractMutation(id: string) {
  const {ws, workspace} = useWorkspace();
  const client = useQueryClient();
  return useMutation({
    mutationFn: ({path, body, key}: {path: string; body: object; key?: string}) => api<Contract>(ws(`contracts/${id}/${path}`), {method: "POST", body, idempotencyKey: key}),
    onSuccess: (d) => { client.setQueryData([workspace.id, `contracts/${id}`], d); client.invalidateQueries({queryKey: [workspace.id, "overview"]}); },
    onError: (e) => toast.error(errorMessage(e)),
  });
}

export default function ContractPage() {
  const {id} = useParams<{id: string}>();
  const {can} = useWorkspace();
  const {data, error, isLoading, refetch} = useWsQuery<Contract>(`contracts/${id}`);
  const mutate = useContractMutation(id);
  const [versionNo, setVersionNo] = useState<number | null>(null);
  const [tab, setTab] = useState<"fields" | "terms" | "obligations" | "coverage" | "approve">("fields");
  const [selected, setSelected] = useState<Selected>(null);
  const [amend, setAmend] = useState(false);
  const [note, setNote] = useState("");
  if (isLoading) return <LoadingRows rows={8} />;
  if (error || !data?.versions) return <ErrorState error={error} retry={refetch} />;
  const version = data.versions.find((v) => v.number === versionNo) ?? data.versions[0];
  const draft = version.status === "draft";
  const tabs = [
    {value: "fields" as const, label: "Extracted terms", count: version.fields.filter((f) => !["accepted", "corrected"].includes(f.status)).length || undefined},
    {value: "terms" as const, label: "Terms"}, {value: "obligations" as const, label: "Obligations", count: version.obligations.length},
    {value: "coverage" as const, label: "Coverage", count: version.coverage.length},
    ...(draft ? [{value: "approve" as const, label: "Approve", count: version.blockers.length || undefined}] : []),
  ];
  return (
    <div className="mx-auto max-w-[1440px]">
      <Link href="/contracts" className="mb-3 inline-flex items-center gap-1 text-sm text-muted hover:text-ink"><ArrowLeft className="size-4" aria-hidden /> Contracts</Link>
      <div className="mb-4 flex flex-wrap items-end justify-between gap-3">
        <div>
          <div className="flex flex-wrap items-center gap-2"><h1 className="text-2xl font-semibold text-ink">{data.reference}</h1><StatusBadge state={data.status} />{data.synthetic && <Badge tone="violet">Synthetic</Badge>}</div>
          <p className="mt-1 text-sm text-muted">{data.title} · {data.vendor}</p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <label className="flex items-center gap-2 text-sm text-muted"><GitBranch className="size-4" aria-hidden />
            <select className="field h-9 w-auto py-0" value={version.number} onChange={(e) => setVersionNo(Number(e.target.value))} aria-label="Version">
              {data.versions.map((v) => <option key={v.id} value={v.number}>Version {v.number} · {v.status === "approved" ? "Approved" : v.status === "draft" ? "Draft" : "Replaced"}</option>)}
            </select></label>
          {!data.has_draft && data.status === "active" && can("contract.edit") && <Button onClick={() => setAmend(true)}>Start amendment</Button>}
        </div>
      </div>
      {draft ? <div className="mb-4 flex items-center gap-2 rounded-xl border border-info/30 bg-info-soft px-4 py-2.5 text-sm text-ink"><Pencil className="size-4 text-info" aria-hidden />Draft version {version.number}: nothing is monitored until it is approved.</div>
        : <div className="mb-4 flex items-center gap-2 rounded-xl border border-line bg-surface-2/60 px-4 py-2.5 text-sm text-muted"><Lock className="size-4" aria-hidden />Version {version.number} is {version.status === "approved" ? "approved and locked" : version.status}. To change its terms, start an amendment.</div>}
      <div className="grid gap-4 xl:grid-cols-[minmax(0,1fr)_minmax(0,1.05fr)]">
        <Card className="h-[calc(100dvh-260px)] min-h-[420px] overflow-hidden"><SourceViewer version={version} selected={selected} mutate={mutate} /></Card>
        <Card className="flex h-[calc(100dvh-260px)] min-h-[420px] flex-col overflow-hidden">
          <div className="border-b border-line p-3"><Tabs label="Review sections" tabs={tabs} value={tab} onChange={setTab} /></div>
          <div className="min-h-0 flex-1 overflow-y-auto">
            {tab === "fields" && <FieldsPanel contract={data} version={version} onSource={setSelected} mutate={mutate} />}
            {tab === "terms" && <TermsPanel key={version.revision} version={version} mutate={mutate} />}
            {tab === "obligations" && <ObligationsPanel version={version} mutate={mutate} />}
            {tab === "coverage" && <CoveragePanel version={version} mutate={mutate} />}
            {tab === "approve" && <ApprovePanel contract={data} version={version} mutate={mutate} />}
          </div>
        </Card>
      </div>
      <Modal open={amend} onOpenChange={setAmend} title="Start an amendment" description="Creates a new draft from the approved terms and re-reads the contract. History and closed occurrences are preserved; future occurrences change only after approval.">
        <Field label="What is changing?"><input className="field" value={note} onChange={(e) => setNote(e.target.value)} placeholder="e.g. Add two units at Tower B from 1 Jan" /></Field>
        <div className="mt-4 flex justify-end gap-2"><Button variant="ghost" onClick={() => setAmend(false)}>Cancel</Button>
          <Button variant="primary" busy={mutate.isPending} onClick={() => mutate.mutate({path: "amend", body: {note}}, {onSuccess: () => { setAmend(false); setVersionNo(null); setTab("terms"); }})}>Create draft</Button></div>
      </Modal>
    </div>
  );
}

