"use client";
import {useMutation, useQueryClient} from "@tanstack/react-query";
import {ArrowLeft, Check, CheckCheck, FileCheck2, FileUp, HelpCircle, Mail, ShieldCheck, Sparkles, Upload, X} from "lucide-react";
import {motion} from "motion/react";
import {usePathname, useRouter, useSearchParams} from "next/navigation";
import {useState} from "react";
import {toast} from "sonner";
import {Badge, Button, EmptyState, ErrorState, Field, InlineError, LoadingRows, Modal, StatusBadge, Tabs, cx} from "@/components/ui";
import {api, errorMessage} from "@/lib/api";
import {date, dateTime, plural, relative} from "@/lib/format";
import {CHANNEL, MATCH_METHOD, periodLabel} from "@/lib/labels";
import {uploadDocument, useRegistry} from "@/lib/registry";
import type {AIResult, AIStatus, EvidenceRecord, Page} from "@/lib/types";
import {useWorkspace, useWsQuery} from "@/lib/workspace";

type Tab = "review" | "matched" | "all";

function NewEvidence({open, setOpen}: {open: boolean; setOpen: (v: boolean) => void}) {
  const {ws, workspace} = useWorkspace();
  const client = useQueryClient();
  const vendors = useRegistry("vendors", open);
  const sites = useRegistry("sites", open);
  const ai = useWsQuery<AIStatus>(open ? "ai" : null);
  const [form, setForm] = useState({vendor_id: "", site_id: "", service_date: "", asset_refs: "", work_order_ref: ""});
  const [doc, setDoc] = useState<{id: string; title: string; duplicate: boolean} | null>(null);
  const [suggested, setSuggested] = useState<string | null>(null);
  const upload = useMutation({
    mutationFn: (file: File) => uploadDocument(ws, file, "service_report"),
    onSuccess: (d) => { setDoc(d); if (d.duplicate) toast.info("We already have this exact file, so we kept one copy."); },
  });
  const interpret = useMutation({
    mutationFn: () => api<AIResult<{model: string; suggestion: {service_date: string | null; asset_refs: string[]; work_order_ref: string; site_name: string | null; vendor_name: string | null}}>>(ws(`documents/${doc!.id}/interpret`), {method: "POST", body: {kind: "service_report"}}),
    onSuccess: (r) => {
      if (!r.ok) { toast.error(r.message); return; }
      const s = r.suggestion;
      const site = sites.data?.find((x) => s.site_name && x.name.toLowerCase().includes(s.site_name.toLowerCase()));
      const vendor = vendors.data?.find((x) => s.vendor_name && x.name.toLowerCase().includes(s.vendor_name.toLowerCase().split(" ")[0]));
      setForm((f) => ({...f, service_date: s.service_date ?? f.service_date, asset_refs: s.asset_refs.join(", ") || f.asset_refs,
        work_order_ref: s.work_order_ref || f.work_order_ref, site_id: site?.id ?? f.site_id, vendor_id: vendor?.id ?? f.vendor_id}));
      setSuggested(r.model);
    },
  });
  const save = useMutation({
    mutationFn: () => api<EvidenceRecord>(ws("evidence"), {method: "POST", body: {...form, site_id: form.site_id || null, document_id: doc?.id,
      asset_refs: form.asset_refs.split(/[,\n]/).map((s) => s.trim()).filter(Boolean)}}),
    onSuccess: (r) => {
      client.invalidateQueries({queryKey: [workspace.id]});
      setOpen(false); setDoc(null); setSuggested(null);
      setForm({vendor_id: "", site_id: "", service_date: "", asset_refs: "", work_order_ref: ""});
      toast.success(r.status === "matched" ? `Matched ${plural(r.accepted, "unit")} to scheduled visits.` : "Saved for review — some items need a decision.");
    },
  });
  return (
    <Modal open={open} onOpenChange={setOpen} title="Add service evidence" description="We match the report to your equipment automatically." wide>
      <form className="grid gap-4" onSubmit={(e) => { e.preventDefault(); save.mutate(); }}>
        <label className="flex cursor-pointer items-center gap-3 rounded-xl border border-dashed border-line-strong bg-surface-2/50 px-4 py-4 hover:border-accent">
          <Upload className="size-5 text-muted" aria-hidden />
          <span className="flex-1 text-sm">{upload.isPending ? "Uploading and parsing…" : doc ? <><b className="font-medium">{doc.title}</b> uploaded{doc.duplicate ? " (duplicate receipt)" : ""}</> : "Choose the service report (PDF, Word, Excel, image or text)"}</span>
          <input type="file" className="sr-only" accept=".pdf,.docx,.xlsx,.csv,.png,.jpg,.jpeg,.txt,.eml" onChange={(e) => e.target.files?.[0] && upload.mutate(e.target.files[0])} />
        </label>
        <InlineError error={upload.error} />
        {doc && (
          <div className="flex flex-wrap items-center gap-3 rounded-xl border border-violet/25 bg-violet-soft/40 px-4 py-3">
            <Sparkles className="size-4 text-violet" aria-hidden />
            <span className="flex-1 text-sm text-ink">{suggested ? "Filled in by AI. Please check each value against the report." : ai.data?.ready ? "Let AI read the report and fill in the form for you." : "Fill in the details below."}</span>
            {ai.data?.ready && !suggested && <Button size="sm" variant="ai" busy={interpret.isPending} type="button" onClick={() => interpret.mutate()}>Read report</Button>}
          </div>
        )}
        <div className="grid gap-3 sm:grid-cols-3">
          <Field label="Vendor"><select className="field" required value={form.vendor_id} onChange={(e) => setForm({...form, vendor_id: e.target.value})}><option value="">Select…</option>{vendors.data?.map((v) => <option key={v.id} value={v.id}>{v.name}</option>)}</select></Field>
          <Field label="Site" hint="Leave blank only if the report does not state it"><select className="field" value={form.site_id} onChange={(e) => setForm({...form, site_id: e.target.value})}><option value="">Not stated</option>{sites.data?.map((v) => <option key={v.id} value={v.id}>{v.name}</option>)}</select></Field>
          <Field label="Service date"><input type="date" className="field" value={form.service_date} onChange={(e) => setForm({...form, service_date: e.target.value})} /></Field>
        </div>
        <Field label="Equipment serviced" hint="As written in the report, separated by commas.">
          <textarea className="field min-h-20 font-mono text-[13px]" required value={form.asset_refs} onChange={(e) => setForm({...form, asset_refs: e.target.value})} placeholder="HVAC-A01, HVAC-A02" />
        </Field>
        <Field label="Work order reference (optional)"><input className="field" value={form.work_order_ref} onChange={(e) => setForm({...form, work_order_ref: e.target.value})} /></Field>
        <InlineError error={save.error} />
        <div className="flex justify-end gap-2"><Button type="button" variant="ghost" onClick={() => setOpen(false)}>Cancel</Button><Button variant="primary" busy={save.isPending}>Save and match</Button></div>
      </form>
    </Modal>
  );
}

function Detail({id, onBack}: {id: string; onBack: () => void}) {
  const {ws, can, workspace} = useWorkspace();
  const client = useQueryClient();
  const {data, error, isLoading, refetch} = useWsQuery<EvidenceRecord>(`evidence/${id}`);
  const [reject, setReject] = useState<string | null>(null);
  const [reason, setReason] = useState("");
  const decide = useMutation({
    mutationFn: ({link, decision, reason}: {link: string; decision: string; reason?: string}) =>
      api<EvidenceRecord>(ws(`evidence-links/${link}/decision`), {method: "POST", body: {decision, reason}}),
    onSuccess: (d) => { client.setQueryData([workspace.id, `evidence/${id}`], d); client.invalidateQueries({queryKey: [workspace.id]}); setReject(null); setReason(""); toast.success("Evidence decision recorded and rules re-evaluated."); },
    onError: (e) => toast.error(errorMessage(e)),
  });
  const [picks, setPicks] = useState<Record<string, string>>({});
  const link = useMutation({
    mutationFn: ({asset, occurrence}: {asset: string; occurrence: string}) =>
      api<EvidenceRecord>(ws(`evidence/${id}/link`), {method: "POST", body: {occurrence_id: occurrence, asset_ref: asset}}),
    onSuccess: (d) => { client.setQueryData([workspace.id, `evidence/${id}`], d); client.invalidateQueries({queryKey: [workspace.id]}); toast.success("Linked. Issues are re-checked."); },
    onError: (e) => toast.error(errorMessage(e)),
  });
  if (isLoading) return <LoadingRows rows={6} />;
  if (error || !data) return <ErrorState error={error} retry={refetch} />;
  const choices = [...(data.choices ?? [])];
  return (
    <motion.div key={id} initial={{opacity: 0, x: 8}} animate={{opacity: 1, x: 0}} className="mx-auto max-w-3xl space-y-5 p-4 sm:p-6">
      <button onClick={onBack} className="flex items-center gap-1 text-sm text-muted hover:text-ink lg:hidden"><ArrowLeft className="size-4" aria-hidden /> Evidence</button>
      <header>
        <div className="flex flex-wrap items-center gap-2"><h1 className="text-xl font-semibold text-ink">{data.vendor}</h1><StatusBadge state={data.status} label={data.status_label} />{data.synthetic && <Badge tone="violet">Synthetic</Badge>}</div>
        <dl className="mt-3 grid grid-cols-2 gap-3 rounded-xl border border-line bg-surface-2/50 p-4 text-sm sm:grid-cols-4">
          <div><dt className="text-xs text-muted">Service date</dt><dd className="font-medium">{date(data.service_date)}</dd></div>
          <div><dt className="text-xs text-muted">Received</dt><dd className="font-medium">{dateTime(data.received_at)}</dd></div>
          <div><dt className="text-xs text-muted">Site</dt><dd className="font-medium">{data.site ?? <span className="text-warning">Not stated</span>}</dd></div>
          <div><dt className="text-xs text-muted">Channel</dt><dd className="flex items-center gap-1 font-medium">{data.channel === "email" ? <Mail className="size-3.5" aria-hidden /> : <FileUp className="size-3.5" aria-hidden />}{CHANNEL[data.channel] ?? data.channel}</dd></div>
        </dl>
      </header>
      {data.match_notes.length > 0 && (
        <section className="rounded-xl border border-warning/30 bg-warning-soft/40 p-4">
          <h2 className="mb-2 flex items-center gap-2 text-sm font-semibold text-ink"><HelpCircle className="size-4 text-warning" aria-hidden /> Needs a decision</h2>
          <ul className="space-y-3 text-sm text-ink">{data.match_notes.map((n, i) => {
            const mine = n.asset ? [...choices].sort((a, b) => Number(b.asset === n.asset) - Number(a.asset === n.asset)) : [];
            return (
              <li key={i}>
                <div>{n.text}</div>
                {n.asset && can("evidence.add") && (mine.length ? (
                  <div className="mt-1.5 flex flex-wrap items-center gap-2">
                    <select aria-label={`Visit to link ${n.asset} to`} className="field h-9 min-h-9 max-w-md py-0 text-[13px]" value={picks[n.asset] ?? ""} onChange={(e) => setPicks({...picks, [n.asset!]: e.target.value})}>
                      <option value="">Choose the visit this report is for…</option>
                      {mine.map((c) => <option key={c.id} value={c.id}>{c.label} · {periodLabel(c.period)}{c.site ? ` · ${c.site}` : ""}</option>)}
                    </select>
                    <Button size="sm" disabled={!picks[n.asset]} busy={link.isPending} onClick={() => link.mutate({asset: n.asset!, occurrence: picks[n.asset!]})}>Link</Button>
                  </div>
                ) : <p className="mt-1 text-xs text-muted">No matching visit.</p>)}
              </li>
            );
          })}</ul>
        </section>
      )}
      <section>
        <h2 className="mb-2 text-sm font-semibold text-ink">Visits this report counts for ({data.accepted} of {data.asset_refs.length} units)</h2>
        <div className="overflow-hidden rounded-xl border border-line">
          <table className="w-full text-sm">
            <thead className="bg-surface-2/70 text-left text-xs text-muted"><tr><th className="px-3 py-2 font-medium">Unit in the report</th><th className="px-3 py-2 font-medium">Visit</th><th className="px-3 py-2 font-medium">Match</th><th className="px-3 py-2 font-medium">Level</th><th className="px-3 py-2" /></tr></thead>
            <tbody className="divide-y divide-line">
              {data.links?.map((l) => (
                <tr key={l.id}>
                  <td className="px-3 py-2 font-mono text-[12.5px]">{l.asset_ref}</td>
                  <td className="px-3 py-2"><div className="font-medium">{l.asset} · {periodLabel(l.period)}</div><div className="text-xs text-muted">{l.obligation}</div></td>
                  <td className="px-3 py-2"><StatusBadge state={l.state} /><div className="mt-0.5 text-[11px] text-faint">{MATCH_METHOD[l.method] ?? ""}</div></td>
                  <td className="px-3 py-2">{l.level === "site_confirmed" ? <Badge tone="success" icon={<CheckCheck className="size-3" aria-hidden />}>Site confirmed</Badge> : l.state === "accepted" ? <Badge tone="accent">Vendor report</Badge> : "—"}</td>
                  <td className="px-3 py-2 text-right">
                    <div className="flex justify-end gap-1">
                      {l.state === "candidate" && can("evidence.add") && <Button size="sm" onClick={() => decide.mutate({link: l.id, decision: "accept"})} icon={<Check className="size-3.5" aria-hidden />}>Accept</Button>}
                      {l.state === "accepted" && l.level !== "site_confirmed" && can("evidence.confirm") && <Button size="sm" onClick={() => decide.mutate({link: l.id, decision: "confirm", reason: "Confirmed on site."})} icon={<ShieldCheck className="size-3.5" aria-hidden />}>Confirm on site</Button>}
                      {l.state !== "rejected" && can("evidence.add") && <Button size="sm" variant="ghost" onClick={() => setReject(l.id)} aria-label="Reject match"><X className="size-3.5" aria-hidden /></Button>}
                    </div>
                  </td>
                </tr>
              ))}
              {!data.links?.length && <tr><td colSpan={5} className="px-3 py-6 text-center text-muted">No scheduled visit was matched automatically.</td></tr>}
            </tbody>
          </table>
        </div>
      </section>
      {data.document && (
        <section>
          <h2 className="mb-2 text-sm font-semibold text-ink">Source · {data.document.title}</h2>
          <div className="text-xs text-muted">Received {data.document.receipts.length === 1 ? "once" : `${data.document.receipts.length} times`}: {data.document.receipts.map((r) => `${CHANNEL[r.channel] ?? r.channel} ${relative(r.received_at)}`).join(", ")}</div>
          <div className="mt-2 max-h-80 overflow-y-auto rounded-xl border border-line bg-surface-2/40 p-4">
            {data.document.pages?.map((p) => <p key={p.number} className="whitespace-pre-wrap text-[13px] text-ink/90">{p.text}</p>)}
          </div>
        </section>
      )}
      <Modal open={Boolean(reject)} onOpenChange={(o) => !o && setReject(null)} title="Reject this match" description="Rejected evidence stays in history and re-opens any case it had satisfied.">
        <Field label="Reason"><textarea className="field min-h-20" required value={reason} onChange={(e) => setReason(e.target.value)} /></Field>
        <div className="mt-4 flex justify-end gap-2"><Button variant="ghost" onClick={() => setReject(null)}>Cancel</Button><Button variant="danger" busy={decide.isPending} disabled={!reason.trim()} onClick={() => decide.mutate({link: reject!, decision: "reject", reason})}>Reject</Button></div>
      </Modal>
    </motion.div>
  );
}

export default function EvidencePage() {
  const params = useSearchParams();
  const router = useRouter();
  const pathname = usePathname();
  const {can} = useWorkspace();
  const [open, setOpen] = useState(false);
  const tab = (params.get("tab") as Tab) || "review";
  const selected = params.get("id");
  const status = tab === "review" ? "needs_review,partial" : tab === "matched" ? "matched" : "";
  const {data, error, isLoading, refetch} = useWsQuery<Page<EvidenceRecord>>(`evidence?limit=100${status ? `&status=${status}` : ""}`);
  const set = (key: string, value: string | null) => {
    const next = new URLSearchParams(params.toString());
    if (value) next.set(key, value); else next.delete(key);
    router.replace(`${pathname}?${next}`, {scroll: false});
  };
  return (
    <div className="-mx-4 -mt-6 -mb-16 flex h-[calc(100dvh-56px)] sm:-mx-6 lg:-mx-8">
      <div className={cx("flex w-full flex-col border-r border-line bg-surface lg:w-[400px] lg:shrink-0", selected && "hidden lg:flex")}>
        <div className="space-y-3 border-b border-line px-3 pb-3 pt-4">
          <div className="flex items-center justify-between px-1"><h1 className="flex items-center gap-2 text-lg font-semibold text-ink"><FileCheck2 className="size-5 text-accent" aria-hidden /> Evidence</h1>
            {can("evidence.add") && <Button size="sm" variant="primary" onClick={() => setOpen(true)} icon={<Upload className="size-3.5" aria-hidden />}>Add</Button>}</div>
          <Tabs label="Evidence queues" value={tab} onChange={(v) => set("tab", v)} tabs={[{value: "review", label: "Needs review"}, {value: "matched", label: "Matched"}, {value: "all", label: "All"}]} />
        </div>
        <div className="min-h-0 flex-1 overflow-y-auto">
          {isLoading ? <LoadingRows /> : error ? <ErrorState error={error} retry={refetch} /> : !data?.items.length ? (
            <EmptyState icon={<FileCheck2 className="size-5" aria-hidden />} title={tab === "review" ? "Nothing to review" : "No evidence yet"}>{tab === "review" ? "All received evidence matched exact asset IDs." : "Upload service reports or forward them by email."}</EmptyState>
          ) : (
            <ul className="divide-y divide-line">
              {data.items.map((r) => (
                <li key={r.id}><button onClick={() => set("id", r.id)} className={cx("w-full px-4 py-3 text-left", selected === r.id ? "bg-accent-soft/60" : "hover:bg-surface-2/70")}>
                  <div className="flex items-center justify-between gap-2 text-[11px] text-faint"><span>{CHANNEL[r.channel] ?? r.channel} · {relative(r.received_at)}</span><StatusBadge state={r.status} label={r.status_label} /></div>
                  <div className="mt-1 text-sm font-medium text-ink">{r.vendor}</div>
                  <div className="text-xs text-muted">{r.site ?? "Site not stated"} · serviced {date(r.service_date)} · {r.accepted}/{r.asset_refs.length} matched</div>
                </button></li>
              ))}
            </ul>
          )}
        </div>
      </div>
      <div className={cx("min-w-0 flex-1 overflow-y-auto", !selected && "hidden lg:block")}>
        {selected ? <Detail id={selected} onBack={() => set("id", null)} /> : <EmptyState icon={<Sparkles className="size-5" aria-hidden />} title="Select evidence to review">Exact matches are linked automatically; anything ambiguous waits for you here.</EmptyState>}
      </div>
      <NewEvidence open={open} setOpen={setOpen} />
    </div>
  );
}
