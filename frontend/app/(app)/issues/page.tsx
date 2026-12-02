"use client";
import {useMutation, useQueryClient} from "@tanstack/react-query";
import {
  ArrowLeft, BellOff, Check, CheckCircle2, ChevronRight, FileWarning, Inbox, Lock, Mail, MessageSquare, Pencil,
  RefreshCw, Search, Send, ShieldCheck, Sparkles, UserCheck, Wand2,
} from "lucide-react";
import {AnimatePresence, motion} from "motion/react";
import Link from "next/link";
import {usePathname, useRouter, useSearchParams} from "next/navigation";
import {useEffect, useMemo, useState} from "react";
import {toast} from "sonner";
import {
  ActorIcon, Badge, Button, EmptyState, ErrorState, Field, InlineError, LoadingRows, Modal, SeverityBadge, SeverityBar,
  SourceChip, StatusBadge, Tabs, cx,
} from "@/components/ui";
import {api, errorMessage, newKey} from "@/lib/api";
import {uploadDocument} from "@/lib/registry";
import {date, dateTime, money, relative} from "@/lib/format";
import {periodLabel, ruleLabel} from "@/lib/labels";
import type {AIResult, CaseDetail, CaseRow, Draft, Explanation, Page} from "@/lib/types";
import {useWorkspace, useWsQuery} from "@/lib/workspace";

type Tab = "open" | "mine" | "awaiting" | "snoozed" | "closed";
const KINDS = [["", "All types"], ["evidence", "Evidence"], ["invoice", "Invoice"], ["sla", "SLA"], ["renewal", "Renewal"]] as const;

function CaseList({tab, selected, onSelect}: {tab: Tab; selected: string | null; onSelect: (id: string) => void}) {
  const [kind, setKind] = useState("");
  const [query, setQuery] = useState("");
  const [severity, setSeverity] = useState("");
  const params = new URLSearchParams({tab, limit: "100"});
  if (kind) params.set("kind", kind);
  if (severity) params.set("severity", severity);
  if (query.trim()) params.set("q", query.trim());
  const {data, error, isLoading, refetch} = useWsQuery<Page<CaseRow>>(`cases?${params}`, {refetchInterval: 45_000});
  const filtered = Boolean(kind || severity || query);
  return (
    <div className="flex h-full flex-col">
      <div className="space-y-2 border-b border-line p-3">
        <div className="flex items-center gap-2 rounded-lg border border-line bg-surface px-2.5">
          <Search className="size-4 text-faint" aria-hidden />
          <input value={query} onChange={(e) => setQuery(e.target.value)} placeholder="Filter issues" aria-label="Filter issues by title" className="h-9 flex-1 bg-transparent text-sm outline-none placeholder:text-faint" />
        </div>
        <div className="flex gap-2">
          <select aria-label="Issue type" className="field h-8 min-h-8 py-0 text-[13px]" value={kind} onChange={(e) => setKind(e.target.value)}>
            {KINDS.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
          </select>
          <select aria-label="Severity" className="field h-8 min-h-8 py-0 text-[13px]" value={severity} onChange={(e) => setSeverity(e.target.value)}>
            <option value="">All severities</option><option value="critical,high">High+</option><option value="medium">Medium</option><option value="low">Low</option>
          </select>
        </div>
      </div>
      <div className="min-h-0 flex-1 overflow-y-auto">
        {isLoading ? <LoadingRows rows={6} /> : error ? <ErrorState error={error} retry={refetch} /> : !data?.items.length ? (
          filtered ? <EmptyState title="No issues match these filters"><button className="font-medium text-accent" onClick={() => { setKind(""); setSeverity(""); setQuery(""); }}>Clear filters</button></EmptyState>
            : <EmptyState icon={<CheckCircle2 className="size-5" aria-hidden />} title={tab === "closed" ? "No closed issues yet" : "Nothing here"}>
              {tab === "open" ? "No open exceptions on your approved obligations." : "Issues appear here as their status changes."}
            </EmptyState>
        ) : (
          <ul className="divide-y divide-line" aria-label="Issues">
            {data.items.map((c) => (
              <li key={c.id}>
                <button onClick={() => onSelect(c.id)} aria-current={selected === c.id}
                  className={cx("flex w-full items-stretch gap-3 px-3 py-3 text-left transition-colors", selected === c.id ? "bg-accent-soft/60" : "hover:bg-surface-2/70")}>
                  <SeverityBar severity={c.severity} />
                  <div className="min-w-0 flex-1">
                    <div className="flex items-center justify-between gap-2 text-[11px] text-faint">
                      <span className="num">#{c.number} · {ruleLabel(c.rule_id)}</span><span>{relative(c.opened_at)}</span>
                    </div>
                    <div className="mt-0.5 line-clamp-2 text-[13.5px] font-medium leading-snug text-ink">{c.title}</div>
                    <div className="mt-1.5 flex flex-wrap items-center gap-1.5">
                      <StatusBadge state={c.state} label={c.state_label} />
                      {c.amount && <span className="num text-xs font-semibold text-ink">{money(c.amount, c.currency)}</span>}
                      <span className="truncate text-xs text-muted">{c.site ?? c.vendor}</span>
                    </div>
                  </div>
                </button>
              </li>
            ))}
          </ul>
        )}
      </div>
    </div>
  );
}

function ExplainCard({caseId, cached}: {caseId: string; cached?: Explanation}) {
  const {ws} = useWorkspace();
  const [result, setResult] = useState<Explanation | undefined>(cached);
  useEffect(() => setResult(cached), [cached, caseId]);
  const explain = useMutation({
    mutationFn: (refresh: boolean) => api<AIResult<Explanation>>(ws(`cases/${caseId}/explain`), {method: "POST", body: {refresh}}),
    onSuccess: (r) => r.ok ? setResult(r) : toast.error(r.message),
    onError: (e) => toast.error(errorMessage(e)),
  });
  if (!result) {
    return (
      <button onClick={() => explain.mutate(false)} disabled={explain.isPending}
        className="group flex w-full items-center gap-3 rounded-xl border border-dashed border-violet/40 bg-violet-soft/40 px-4 py-3 text-left transition-colors hover:bg-violet-soft">
        <span className="flex size-8 items-center justify-center rounded-lg bg-violet-soft text-violet">{explain.isPending ? <RefreshCw className="size-4 animate-spin" aria-hidden /> : <Sparkles className="size-4" aria-hidden />}</span>
        <span><span className="block text-sm font-medium text-ink">{explain.isPending ? "Reading the evidence…" : "Explain this issue"}</span>
          <span className="text-xs text-muted">A plain-language summary of what happened and what to do next.</span></span>
      </button>
    );
  }
  return (
    <motion.div initial={{opacity: 0, y: 4}} animate={{opacity: 1, y: 0}} className="relative overflow-hidden rounded-xl border border-violet/25 bg-violet-soft/30 p-4">
      <div className="mb-2 flex items-center gap-2 text-xs font-medium text-violet"><Sparkles className="size-3.5" aria-hidden /> AI summary
        <button onClick={() => explain.mutate(true)} className="ml-auto text-faint hover:text-violet" aria-label="Regenerate summary"><RefreshCw className={cx("size-3.5", explain.isPending && "animate-spin")} aria-hidden /></button></div>
      <p className="text-sm font-semibold text-ink">{result.headline}</p>
      <p className="mt-1 text-sm text-ink/90">{result.explanation}</p>
      {result.why_it_matters && <p className="mt-2 text-sm text-muted"><b className="font-medium text-ink">Why it matters: </b>{result.why_it_matters}</p>}
      {result.next_steps.length > 0 && <ul className="mt-2 space-y-1">{result.next_steps.map((s) => <li key={s} className="flex gap-2 text-sm text-ink"><ChevronRight className="mt-0.5 size-4 shrink-0 text-violet" aria-hidden />{s}</li>)}</ul>}
      {result.uncertainties.length > 0 && <p className="mt-2 text-xs text-warning">{result.uncertainties.join(" ")}</p>}
    </motion.div>
  );
}

function DraftCard({draft, caseId, revision}: {draft: Draft; caseId: string; revision: number}) {
  const {ws, can, workspace} = useWorkspace();
  const client = useQueryClient();
  const [editing, setEditing] = useState(false);
  const [text, setText] = useState({subject: draft.subject, body: draft.body});
  const [confirm, setConfirm] = useState(false);
  const refresh = (d: CaseDetail) => client.setQueryData([workspace.id, `cases/${caseId}`], d);
  const mutate = (path: string, method: "POST" | "PATCH", body: object, key?: string) =>
    api<CaseDetail>(ws(path), {method, body, idempotencyKey: key});
  const save = useMutation({mutationFn: () => mutate(`drafts/${draft.id}`, "PATCH", {revision: draft.revision, ...text}),
    onSuccess: (d) => { refresh(d); setEditing(false); toast.success(draft.status === "approved" ? "Saved. Because the text changed, it needs approval again." : "Draft saved."); }});
  const approve = useMutation({mutationFn: () => mutate(`drafts/${draft.id}/approve`, "POST", {revision: draft.revision}),
    onSuccess: (d) => { refresh(d); toast.success("Approved. You can send it within the next 3 days."); }});
  const send = useMutation({mutationFn: () => mutate(`drafts/${draft.id}/send`, "POST", {}, newKey()),
    onSuccess: (d) => { refresh(d); setConfirm(false); toast.success("Recorded. Email delivery is in test mode, so nothing was delivered to the vendor."); client.invalidateQueries({queryKey: [workspace.id]}); },
    onError: () => client.invalidateQueries({queryKey: [workspace.id, `cases/${caseId}`]})});
  const error = save.error || approve.error || send.error;
  return (
    <div className="rounded-xl border border-line bg-surface">
      <div className="flex flex-wrap items-center gap-2 border-b border-line px-4 py-2.5 text-xs">
        <Mail className="size-4 text-muted" aria-hidden />
        <span className="font-medium text-ink">To {draft.to_email}</span>
        {draft.contact_verified ? <Badge tone="success" icon={<ShieldCheck className="size-3" aria-hidden />}>Verified contact</Badge> : <Badge tone="warning">Unverified contact</Badge>}
        <Badge tone={draft.generator.startsWith("model") ? "violet" : "neutral"}>{draft.generator.startsWith("model") ? "Written with AI" : "Standard message"}</Badge>
        <span className="ml-auto"><StatusBadge state={draft.status} label={draft.status_label} /></span>
      </div>
      {!draft.contact_verified && ["draft", "approved"].includes(draft.status) && (
        <p role="note" className="border-b border-line bg-warning-soft/50 px-4 py-2 text-xs text-ink">
          Verify this contact first in <a className="font-medium text-accent" href="/directory?tab=contacts">Assets &amp; vendors → Contacts</a>.
        </p>
      )}
      <div className="p-4">
        {editing ? (
          <div className="grid gap-3">
            <Field label="Subject"><input className="field" value={text.subject} onChange={(e) => setText({...text, subject: e.target.value})} /></Field>
            <Field label="Message"><textarea className="field min-h-48 font-[inherit]" value={text.body} onChange={(e) => setText({...text, body: e.target.value})} /></Field>
            {draft.status === "approved" && <p className="text-xs text-warning">Saving changes invalidates the current approval.</p>}
            <div className="flex gap-2"><Button variant="primary" size="sm" busy={save.isPending} onClick={() => save.mutate()}>Save draft</Button><Button size="sm" variant="ghost" onClick={() => setEditing(false)}>Cancel</Button></div>
          </div>
        ) : (
          <>
            <div className="text-sm font-semibold text-ink">{draft.subject}</div>
            <pre className="mt-2 whitespace-pre-wrap font-sans text-sm leading-relaxed text-ink/90">{draft.body}</pre>
          </>
        )}
        <InlineError error={error} />
        {draft.attempts.length > 0 && <ul className="mt-3 space-y-1 text-xs text-muted">{draft.attempts.map((a, i) => <li key={i}><StatusBadge state={a.outcome === "accepted" ? "sent" : a.outcome} label={a.outcome} /> {a.detail} · {relative(a.created_at)}</li>)}</ul>}
      </div>
      {!editing && ["draft", "approved"].includes(draft.status) && (
        <div className="flex flex-wrap items-center gap-2 border-t border-line bg-surface-2/50 px-4 py-2.5">
          <Button size="sm" variant="ghost" icon={<Pencil className="size-3.5" aria-hidden />} onClick={() => { setText({subject: draft.subject, body: draft.body}); setEditing(true); }}>Edit</Button>
          {draft.status === "draft" && can("action.approve") && <Button size="sm" busy={approve.isPending} onClick={() => approve.mutate()} icon={<Check className="size-3.5" aria-hidden />}>Approve</Button>}
          {draft.status === "approved" && can("action.approve") && <Button size="sm" variant="primary" onClick={() => setConfirm(true)} icon={<Send className="size-3.5" aria-hidden />}>Send…</Button>}
        </div>
      )}
      <Modal open={confirm} onOpenChange={setConfirm} title="Send this exact message?" description="Right before sending we check again that this exact text is approved, the contact is verified and sending isn't paused.">
        <div className="rounded-lg border border-line bg-surface-2 p-3 text-sm"><div className="text-xs text-muted">To</div><div className="font-medium">{draft.to_email}</div>
          <div className="mt-2 text-xs text-muted">Subject</div><div className="font-medium">{draft.subject}</div></div>
        <p className="mt-3 flex items-center gap-2 text-xs text-muted"><Lock className="size-3.5" aria-hidden /> Email delivery is in test mode: the message is recorded but not delivered.</p>
        <InlineError error={send.error} />
        <div className="mt-4 flex justify-end gap-2"><Button variant="ghost" onClick={() => setConfirm(false)}>Cancel</Button><Button variant="primary" busy={send.isPending} onClick={() => send.mutate()} icon={<Send className="size-4" aria-hidden />}>Send</Button></div>
      </Modal>
    </div>
  );
}

function ActionBar({data}: {data: CaseDetail}) {
  const {ws, can, workspace, session} = useWorkspace();
  const client = useQueryClient();
  const [dialog, setDialog] = useState<null | {action: string; title: string; needsReason: boolean; extra?: "snooze" | "evidence" | "exposure"}>(null);
  const [form, setForm] = useState({reason: "", until: "", evidence_note: "", amount: "", kind: "confirmed"});
  const [proof, setProof] = useState<File | null>(null);
  const active = !["resolved_verified", "waived", "false_positive"].includes(data.state);
  const run = useMutation({
    mutationFn: async (body: object) => {
      if (dialog?.extra !== "exposure") return api<CaseDetail>(ws(`cases/${data.id}/transitions`), {method: "POST", body: {...body, revision: data.revision}});
      const proofId = proof ? (await uploadDocument(ws, proof, "invoice")).id : undefined;  // credit note or payment record
      return api<CaseDetail>(ws(`cases/${data.id}/exposure`), {method: "POST", body: {...body, proof_document_id: proofId}});
    },
    onSuccess: (d) => {
      client.setQueryData([workspace.id, `cases/${data.id}`], d);
      client.invalidateQueries({queryKey: [workspace.id]});
      setDialog(null);
      setForm({reason: "", until: "", evidence_note: "", amount: "", kind: "confirmed"});
      setProof(null);
      toast.success("Issue updated.");
    },
  });
  const open = (action: string, title: string, needsReason = true, extra?: "snooze" | "evidence" | "exposure") => { run.reset(); setDialog({action, title, needsReason, extra}); };
  if (!can("case.manage") && !(data.invoice_id && can("finance.review"))) return null;
  return (
    <div className="flex flex-wrap gap-2">
      {active ? <>
        {data.owner !== session.username && <Button size="sm" icon={<UserCheck className="size-3.5" aria-hidden />} onClick={() => run.mutate({action: "assign", owner_id: session.user_id})}>Assign to me</Button>}
        {data.state === "open" && <Button size="sm" onClick={() => run.mutate({action: "investigate"})}>Start investigating</Button>}
        <Button size="sm" onClick={() => open("resolve", "Resolve as verified", true, "evidence")} icon={<CheckCircle2 className="size-3.5" aria-hidden />}>Resolve…</Button>
        <Button size="sm" variant="ghost" onClick={() => open("snooze", "Snooze reminders", true, "snooze")} icon={<BellOff className="size-3.5" aria-hidden />}>Snooze</Button>
        <Button size="sm" variant="ghost" onClick={() => open("dispute", "Mark as disputed")}>Dispute</Button>
        <Button size="sm" variant="ghost" onClick={() => open("waive", "Waive with reason")}>Waive</Button>
        <Button size="sm" variant="ghost" onClick={() => open("false_positive", "Dismiss as false positive")}>False positive</Button>
      </> : <Button size="sm" onClick={() => open("reopen", "Reopen issue")}>Reopen</Button>}
      <Button size="sm" variant="ghost" onClick={() => open("comment", "Add comment")} icon={<MessageSquare className="size-3.5" aria-hidden />}>Comment</Button>
      {data.currency && can("finance.review") && <Button size="sm" variant="ghost" onClick={() => open("exposure", "Record financial outcome", false, "exposure")}>Record outcome…</Button>}
      <Modal open={Boolean(dialog)} onOpenChange={(o) => !o && setDialog(null)} title={dialog?.title ?? ""}
        description={dialog?.action === "resolve" ? "Add proof or a note on what verified it."
          : dialog?.action === "waive" ? "Waived issues don't count toward recovered value." : dialog?.extra === "exposure" ? "Recovered money needs a credit note or payment record." : undefined}>
        <form className="grid gap-3" onSubmit={(e) => {
          e.preventDefault();
          if (dialog?.extra === "exposure") run.mutate({kind: form.kind, amount: form.amount, note: form.reason});
          else run.mutate({action: dialog!.action, reason: form.reason, until: form.until || undefined, evidence_note: form.evidence_note || undefined});
        }}>
          {dialog?.extra === "exposure" && <div className="grid grid-cols-2 gap-3">
            <Field label="Type"><select className="field" value={form.kind} onChange={(e) => setForm({...form, kind: e.target.value})}><option value="confirmed">Confirmed adjustment</option><option value="applied">Money recovered (needs proof)</option><option value="reversal">Reversal</option></select></Field>
            <Field label={`Amount (${data.currency})`}><input className="field num" inputMode="decimal" required value={form.amount} onChange={(e) => setForm({...form, amount: e.target.value.replace(/[^0-9.]/g, "")})} /></Field>
            {form.kind === "applied" && <Field label="Credit note or payment record" className="col-span-2" hint="Recovered money is only counted with proof. PDF, Word, Excel or image.">
              <input type="file" required className="field" accept=".pdf,.docx,.xlsx,.png,.jpg,.jpeg,.txt" onChange={(e) => setProof(e.target.files?.[0] ?? null)} /></Field>}
          </div>}
          {dialog?.extra === "snooze" && <Field label="Snooze until"><input type="datetime-local" required className="field" value={form.until} onChange={(e) => setForm({...form, until: e.target.value})} /></Field>}
          {dialog?.extra === "evidence" && <Field label="Verifying evidence" hint="Optional when the rule already passes on accepted proof."><input className="field" value={form.evidence_note} onChange={(e) => setForm({...form, evidence_note: e.target.value})} placeholder="e.g. Site supervisor confirmed log book entries for B07, B08" /></Field>}
          <Field label={dialog?.action === "comment" ? "Comment" : dialog?.extra === "exposure" ? "Note" : "Reason"}>
            <textarea className="field min-h-24" required={dialog?.needsReason} value={form.reason} onChange={(e) => setForm({...form, reason: e.target.value})} />
          </Field>
          <InlineError error={run.error} />
          <div className="flex justify-end gap-2"><Button type="button" variant="ghost" onClick={() => setDialog(null)}>Cancel</Button><Button variant="primary" busy={run.isPending}>Confirm</Button></div>
        </form>
      </Modal>
    </div>
  );
}

function CaseDetailPane({id, onBack}: {id: string; onBack: () => void}) {
  const {ws, can, workspace} = useWorkspace();
  const client = useQueryClient();
  const {data, error, isLoading, refetch} = useWsQuery<CaseDetail>(`cases/${id}`);
  const [contact, setContact] = useState("");
  const draft = useMutation({
    mutationFn: (use_ai: boolean) => api<CaseDetail>(ws(`cases/${id}/drafts`), {method: "POST", body: {contact_id: contact || data?.contacts[0]?.id, use_ai}}),
    onSuccess: (d) => { client.setQueryData([workspace.id, `cases/${id}`], d); toast.success("Draft ready. Review it, then approve to send."); },
  });
  if (isLoading) return <LoadingRows rows={8} />;
  if (error || !data) return <ErrorState error={error} retry={refetch} />;
  const facts = data.evaluation.facts ?? {};
  const openDrafts = data.drafts.filter((d) => ["draft", "approved"].includes(d.status));
  return (
    <motion.article key={id} initial={{opacity: 0, x: 8}} animate={{opacity: 1, x: 0}} transition={{duration: 0.16}} className="mx-auto max-w-3xl space-y-6 p-4 sm:p-6">
      <button onClick={onBack} className="flex items-center gap-1 text-sm text-muted hover:text-ink lg:hidden"><ArrowLeft className="size-4" aria-hidden /> All issues</button>
      <header>
        <div className="flex flex-wrap items-center gap-2 text-xs text-muted">
          <span className="num font-medium">Issue #{data.number}</span><span>·</span><span>{ruleLabel(data.rule_id)}</span><span>·</span><span>Opened {date(data.opened_at)}</span>
        </div>
        <h1 className="mt-1.5 text-xl font-semibold leading-snug text-ink">{data.title}</h1>
        <div className="mt-3 flex flex-wrap items-center gap-2">
          <SeverityBadge severity={data.severity} /><StatusBadge state={data.state} label={data.state_label} />
          {data.snoozed_until && <Badge tone="violet" icon={<BellOff className="size-3" aria-hidden />}>Snoozed until {dateTime(data.snoozed_until)}</Badge>}
          {data.owner && <Badge icon={<UserCheck className="size-3" aria-hidden />}>{data.owner}</Badge>}
        </div>
        <dl className="mt-4 grid grid-cols-2 gap-4 rounded-xl border border-line bg-surface-2/50 p-4 sm:grid-cols-4">
          <div><dt className="text-xs text-muted">Vendor</dt><dd className="truncate text-sm font-medium text-ink">{data.vendor ?? "—"}</dd></div>
          <div><dt className="text-xs text-muted">Site</dt><dd className="text-sm font-medium text-ink">{data.site ?? "Workspace-wide"}</dd></div>
          <div><dt className="text-xs text-muted">{data.currency ? "Possible overcharge" : "Financial impact"}</dt><dd className="num text-sm font-semibold text-ink">{data.currency ? money(data.amount, data.currency) : "Not financial"}</dd></div>
          <div><dt className="text-xs text-muted">Source</dt><dd className="truncate text-sm font-medium">{data.contract_id ? <Link className="text-accent" href={`/contracts/${data.contract_id}`}>{data.contract}</Link> : "—"}{data.invoice_id && <> · <Link className="text-accent" href={`/invoices/${data.invoice_id}`}>{data.invoice}</Link></>}</dd></div>
        </dl>
      </header>

      {data.next_action && <div className="flex items-center gap-3 rounded-xl border border-accent/30 bg-accent-soft/50 px-4 py-3"><ChevronRight className="size-4 text-accent" aria-hidden /><span className="text-sm"><b className="font-semibold text-ink">Next action:</b> <span className="text-ink">{data.next_action}</span></span></div>}

      <section aria-labelledby="why">
        <h2 id="why" className="mb-2 text-sm font-semibold text-ink">Why this was flagged</h2>
        <ul className="space-y-1.5 rounded-xl border border-line p-4">
          {data.evaluation.reasons.map((r) => <li key={r} className="flex gap-2 text-sm text-ink"><FileWarning className="mt-0.5 size-4 shrink-0 text-muted" aria-hidden />{r}</li>)}
          <li className="pt-1 text-xs text-faint">Checked automatically {relative(data.evaluation.evaluated_at)}</li>
        </ul>
        {data.source_refs && data.source_refs.length > 0 && <div className="mt-2 flex flex-wrap items-center gap-1.5 text-xs text-muted">Approved terms: {data.source_refs.map((s, i) => <SourceChip key={i} source={s} />)}</div>}
        <div className="mt-3"><ExplainCard caseId={data.id} cached={data.evaluation.explanation} /></div>
      </section>

      {data.occurrences.length > 0 && (
        <section aria-labelledby="evidence-h">
          <h2 id="evidence-h" className="mb-2 text-sm font-semibold text-ink">Which units have a report</h2>
          <div className="overflow-hidden rounded-xl border border-line">
            <table className="w-full text-sm">
              <thead className="bg-surface-2/70 text-left text-xs text-muted"><tr><th className="px-4 py-2 font-medium">Asset</th><th className="px-4 py-2 font-medium">Period</th><th className="px-4 py-2 font-medium">Due</th><th className="px-4 py-2 font-medium">Evidence</th></tr></thead>
              <tbody className="divide-y divide-line">
                {data.occurrences.map((o) => (
                  <tr key={o.id}><td className="px-4 py-2 font-medium">{o.asset}</td><td className="px-4 py-2 text-muted">{periodLabel(o.period)}</td><td className="px-4 py-2 text-muted">{date(o.due_date)}</td>
                    <td className="px-4 py-2"><StatusBadge state={o.evidence_state} label={o.evidence_state === "matched" ? "Report received" : o.evidence_state === "confirmed" ? "Confirmed on site" : "No report yet"} /></td></tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}

      {Boolean(facts.deadline || facts.notice_deadline) && (
        <section className="grid gap-3 rounded-xl border border-line p-4 sm:grid-cols-3">
          {facts.reported_at ? <div><div className="text-xs text-muted">Reported</div><div className="text-sm font-medium">{dateTime(String(facts.reported_at))}</div></div> : null}
          {facts.deadline ? <div><div className="text-xs text-muted">SLA deadline</div><div className="text-sm font-medium">{dateTime(String(facts.deadline))}</div></div> : null}
          {facts.end_at ? <div><div className="text-xs text-muted">Recorded {String(facts.end_event)}</div><div className="text-sm font-medium">{dateTime(String(facts.end_at))}</div></div> : facts.deadline ? <div><div className="text-xs text-muted">Recorded {String(facts.end_event)}</div><div className="text-sm font-medium text-warning">Not recorded</div></div> : null}
          {facts.notice_deadline ? <div><div className="text-xs text-muted">Last day to serve notice</div><div className="text-sm font-semibold">{date(String(facts.notice_deadline))}</div></div> : null}
          {facts.term_end ? <div><div className="text-xs text-muted">Term ends</div><div className="text-sm font-medium">{date(String(facts.term_end))}</div></div> : null}
        </section>
      )}

      {data.exposure.length > 0 && (
        <section aria-labelledby="ledger-h">
          <h2 id="ledger-h" className="mb-2 text-sm font-semibold text-ink">Financial ledger</h2>
          <ul className="divide-y divide-line rounded-xl border border-line">
            {data.exposure.map((e, i) => <li key={i} className="flex items-center justify-between gap-3 px-4 py-2.5 text-sm"><span><Badge tone={e.kind === "applied" ? "success" : e.kind === "reversal" ? "danger" : e.kind === "confirmed" ? "accent" : "warning"}>{e.label}</Badge> <span className="ml-1 text-muted">{e.note}</span></span><span className="num font-semibold">{money(e.amount, e.currency)}</span></li>)}
          </ul>
        </section>
      )}

      <section aria-labelledby="actions-h"><h2 id="actions-h" className="mb-2 text-sm font-semibold text-ink">Decide</h2><ActionBar data={data} /></section>

      {data.vendor_id && can("action.draft") && (
        <section aria-labelledby="followup-h" className="space-y-3">
          <div className="flex flex-wrap items-end justify-between gap-2">
            <div><h2 id="followup-h" className="text-sm font-semibold text-ink">Vendor follow-up</h2><p className="text-xs text-muted">Nothing is sent until someone approves the exact message.</p></div>
            {openDrafts.length === 0 && ["open", "investigating", "awaiting_vendor", "awaiting_internal", "disputed"].includes(data.state) && (
              <div className="flex flex-wrap items-center gap-2">
                {data.contacts.length > 1 && <select aria-label="Recipient" className="field h-8 min-h-8 w-auto py-0 text-[13px]" value={contact} onChange={(e) => setContact(e.target.value)}>
                  {data.contacts.map((c) => <option key={c.id} value={c.id}>{c.name}{c.verified ? " ✓" : ""}</option>)}</select>}
                <Button size="sm" busy={draft.isPending && draft.variables === false} disabled={!data.contacts.length} onClick={() => draft.mutate(false)}>Use standard message</Button>
                <Button size="sm" variant="ai" busy={draft.isPending && draft.variables === true} disabled={!data.contacts.length} onClick={() => draft.mutate(true)} icon={<Wand2 className="size-3.5" aria-hidden />}>Draft with AI</Button>
              </div>
            )}
          </div>
          {!data.contacts.length && <p className="text-sm text-muted">Add a vendor contact in <Link className="text-accent" href="/directory?tab=contacts">Assets & vendors</Link> first.</p>}
          <InlineError error={draft.error} />
          {data.drafts.map((d) => <DraftCard key={d.id + d.revision + d.status} draft={d} caseId={data.id} revision={data.revision} />)}
        </section>
      )}

      <section aria-labelledby="timeline-h">
        <h2 id="timeline-h" className="mb-3 text-sm font-semibold text-ink">Timeline</h2>
        <ol className="relative space-y-4 before:absolute before:bottom-2 before:left-3 before:top-2 before:w-px before:bg-line">
          {[...data.timeline].reverse().map((e) => (
            <li key={e.id} className="relative flex gap-3">
              <span className="z-10"><ActorIcon type={e.actor_type} /></span>
              <div className="min-w-0 pt-0.5"><p className="text-sm text-ink">{e.message}</p><p className="text-xs text-faint">{e.actor ?? (e.actor_type === "rule" ? "Rule engine" : "System")} · {dateTime(e.created_at)}</p></div>
            </li>
          ))}
        </ol>
      </section>
    </motion.article>
  );
}

export default function CasesPage() {
  const router = useRouter();
  const pathname = usePathname();
  const params = useSearchParams();
  const selected = params.get("id");
  const tab = (params.get("tab") as Tab) || "open";
  const counts = useWsQuery<{kpis: {open_cases: {value: number; snoozed: number}}}>("overview");
  const setParam = (key: string, value: string | null) => {
    const next = new URLSearchParams(params.toString());
    if (value) next.set(key, value); else next.delete(key);
    router.replace(`${pathname}?${next}`, {scroll: false});
  };
  const tabs = useMemo(() => [
    {value: "open" as Tab, label: "Open", count: counts.data?.kpis.open_cases.value},
    {value: "mine" as Tab, label: "My work"}, {value: "awaiting" as Tab, label: "Awaiting"},
    {value: "snoozed" as Tab, label: "Snoozed", count: counts.data?.kpis.open_cases.snoozed || undefined},
    {value: "closed" as Tab, label: "Closed"},
  ], [counts.data]);
  return (
    <div className="-mx-4 -mt-6 -mb-16 flex h-[calc(100dvh-56px)] sm:-mx-6 lg:-mx-8">
      <div className={cx("flex w-full flex-col border-r border-line bg-surface lg:w-[400px] lg:shrink-0", selected && "hidden lg:flex")}>
        <div className="border-b border-line px-3 pb-3 pt-4">
          <div className="mb-3 flex items-center justify-between px-1"><h1 className="flex items-center gap-2 text-lg font-semibold text-ink"><Inbox className="size-5 text-accent" aria-hidden /> Issues</h1></div>
          <Tabs label="Issue queues" tabs={tabs} value={tab} onChange={(v) => setParam("tab", v)} />
        </div>
        <div className="min-h-0 flex-1"><CaseList tab={tab} selected={selected} onSelect={(id) => setParam("id", id)} /></div>
      </div>
      <div className={cx("min-w-0 flex-1 overflow-y-auto", !selected && "hidden lg:block")}>
        <AnimatePresence mode="wait">
          {selected ? <CaseDetailPane key={selected} id={selected} onBack={() => setParam("id", null)} />
            : <EmptyState icon={<Inbox className="size-5" aria-hidden />} title="Select an issue">Each case shows what happened, why it was flagged, the evidence, and what to do next.</EmptyState>}
        </AnimatePresence>
      </div>
    </div>
  );
}

