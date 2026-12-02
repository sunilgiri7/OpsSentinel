"use client";
import {useMutation, useQueryClient} from "@tanstack/react-query";
import {AlertTriangle, ArrowLeft, CheckCircle2, ChevronRight, Scale} from "lucide-react";
import Link from "next/link";
import {useParams} from "next/navigation";
import {useState} from "react";
import {toast} from "sonner";
import {Badge, Button, Card, ErrorState, Field, InlineError, LoadingRows, Modal, StatusBadge, cx} from "@/components/ui";
import {api} from "@/lib/api";
import {date, money} from "@/lib/format";
import {FEE_PERIOD, categoryLabel, ruleLabel} from "@/lib/labels";
import {duration} from "@/app/(app)/work-orders/ticket";
import type {Invoice, InvoiceLine} from "@/lib/types";
import {useWorkspace, useWsQuery} from "@/lib/workspace";

function WorkOrderNote({line}: {line: InvoiceLine}) {
  if (!line.work_order_ref) return null;
  const wo = line.work_order;
  const facts: string[] = [];
  if (wo) {
    if (wo.outcome === "pass") facts.push(`The vendor responded within ${wo.hours} hours.`);
    else if (wo.outcome === "breach") facts.push(`The vendor was late by ${duration(wo.late_minutes ?? 0)}.`);
    else if (wo.outcome === "unknown") facts.push("The vendor's response time was not fully recorded.");
    else if (wo.outcome === "not_due") facts.push("The response is still within the contract time.");
    else facts.push("No contract response time applies to this work order.");
    facts.push(wo.status === "verified" ? "The work has been verified." : wo.status === "cancelled"
      ? "This work order was cancelled. Check whether the charge is valid." : "The work has not been verified yet.");
  }
  return (
    <div className="rounded-xl border border-line p-3">
      <div className="text-xs text-muted">Work order on this line</div>
      {wo ? (
        <div className="space-y-1 text-sm">
          <div className="flex flex-wrap items-center gap-2"><Link href={`/work-orders/${wo.id}`} className="font-medium text-accent hover:underline">{wo.reference}</Link><Badge>{wo.status_label}</Badge></div>
          <p className="text-ink">{facts.join(" ")}</p>
        </div>
      ) : (
        <p className="text-sm text-ink">{line.work_order_ref} is not logged as a work order you can see. <Link href="/work-orders" className="text-accent hover:underline">Log it</Link> to check the vendor&apos;s response against this charge.</p>
      )}
    </div>
  );
}

const DECISIONS = [["approve", "Recommend approval"], ["challenge", "Challenge"], ["needs_evidence", "Needs evidence"], ["not_applicable", "Not applicable"]] as const;

export default function InvoicePage() {
  const {id} = useParams<{id: string}>();
  const {ws, can, workspace} = useWorkspace();
  const client = useQueryClient();
  const {data, error, isLoading, refetch} = useWsQuery<Invoice>(`invoices/${id}`);
  const [selected, setSelected] = useState<string | null>(null);
  const [pick, setPick] = useState("");
  const linkContract = useMutation({
    mutationFn: () => api<Invoice>(ws(`invoices/${id}/contract`), {method: "POST", body: {contract_id: pick}}),
    onSuccess: (d) => { client.setQueryData([workspace.id, `invoices/${id}`], d); client.invalidateQueries({queryKey: [workspace.id]}); toast.success("Linked. The invoice has been re-checked against this contract."); },
    onError: (e) => toast.error((e as Error).message),
  });
  const [deciding, setDeciding] = useState<{line: InvoiceLine; decision: string} | null>(null);
  const [reason, setReason] = useState("");
  const decide = useMutation({
    mutationFn: () => api<Invoice>(ws(`invoices/${id}/lines/${deciding!.line.id}/decision`), {method: "POST", body: {decision: deciding!.decision, reason, revision: data!.revision}}),
    onSuccess: (d) => { client.setQueryData([workspace.id, `invoices/${id}`], d); client.invalidateQueries({queryKey: [workspace.id, "overview"]}); setDeciding(null); setReason(""); toast.success("Line decision recorded."); },
  });
  if (isLoading) return <LoadingRows rows={8} />;
  if (error || !data?.lines) return <ErrorState error={error} retry={refetch} />;
  const line = data.lines.find((l) => l.id === selected) ?? data.lines.find((l) => l.cases.length) ?? data.lines[0];
  const included = data.approved_terms?.included_items.find((i) => line.item_code && i.code.toUpperCase() === line.item_code.toUpperCase());
  const fees = data.approved_terms?.fee_schedule ?? [];
  const lineSum = data.lines.reduce((s, l) => s + Number(l.amount ?? 0), 0);
  return (
    <div className="mx-auto max-w-[1440px]">
      <Link href="/invoices" className="mb-3 inline-flex items-center gap-1 text-sm text-muted hover:text-ink"><ArrowLeft className="size-4" aria-hidden /> Invoices</Link>
      <div className="mb-5 flex flex-wrap items-end justify-between gap-3">
        <div>
          <div className="flex flex-wrap items-center gap-2"><h1 className="text-2xl font-semibold text-ink">Invoice {data.number}</h1><StatusBadge state={data.status} label={data.status_label} />{data.synthetic && <Badge tone="violet">Synthetic</Badge>}</div>
          <p className="mt-1 text-sm text-muted">{data.vendor} · {data.contract ? <Link className="text-accent" href={`/contracts/${data.contract_id}`}>{data.contract}</Link> : <span className="text-warning">No contract linked</span>} · period {date(data.period_start)} – {date(data.period_end)} · issued {date(data.issue_date)}</p>
        </div>
        <div className="grid grid-cols-3 gap-2 text-right">
          {data.ledger && [["Potential", data.ledger.potential, "text-warning"], ["Confirmed", data.ledger.confirmed, "text-ink"], ["Realized", data.ledger.realized, "text-success"]].map(([l, v, c]) => (
            <div key={l} className="rounded-xl border border-line bg-surface px-3 py-2"><div className="text-[11px] text-muted">{l}</div><div className={cx("num text-sm font-semibold", c)}>{money(v, data.currency)}</div></div>
          ))}
        </div>
      </div>

      {!data.contract_id && (data.contract_options?.length ?? 0) > 0 && can("invoice.add") && (
        <div className="mb-4 flex flex-wrap items-center gap-3 rounded-xl border border-warning/30 bg-warning-soft/50 px-4 py-3 text-sm">
          <span className="text-ink">Which contract is this invoice under?</span>
          <select aria-label="Contract" className="field h-9 min-h-9 w-auto py-0 text-[13px]" value={pick} onChange={(e) => setPick(e.target.value)}>
            <option value="">Choose…</option>{data.contract_options!.map((c) => <option key={c.id} value={c.id}>{c.reference} — {c.title}</option>)}</select>
          <Button size="sm" variant="primary" disabled={!pick} busy={linkContract.isPending} onClick={() => linkContract.mutate()}>Link contract</Button>
        </div>
      )}
      {data.invoice_cases && data.invoice_cases.length > 0 && (
        <div className="mb-4 space-y-2">{data.invoice_cases.map((c) => (
          <Link key={c.id} href={`/issues?id=${c.id}`} className="flex items-center gap-3 rounded-xl border border-warning/30 bg-warning-soft/50 px-4 py-2.5 text-sm hover:bg-warning-soft">
            <AlertTriangle className="size-4 shrink-0 text-warning" aria-hidden /><span className="flex-1 text-ink">#{c.number} {c.title}</span><StatusBadge state={c.state} label={c.state_label} /><ChevronRight className="size-4 text-faint" aria-hidden /></Link>))}</div>
      )}

      <div className="grid gap-4 xl:grid-cols-[1.35fr_1fr]">
        <Card className="overflow-hidden">
          <div className="border-b border-line px-4 py-3"><h2 className="text-[15px] font-semibold text-ink">Lines</h2><p className="text-xs text-muted">Select a line to compare it with approved terms.</p></div>
          <div className="overflow-x-auto" role="region" aria-label="Invoice lines" tabIndex={0}>
            <table className="w-full min-w-[640px] text-sm">
              <thead className="text-left text-xs text-muted"><tr className="border-b border-line"><th className="px-4 py-2 font-medium">#</th><th className="px-3 py-2 font-medium">Description</th><th className="px-3 py-2 font-medium">Code</th><th className="px-3 py-2 text-right font-medium">Net</th><th className="px-3 py-2 font-medium">Finding</th><th className="px-4 py-2 font-medium">Decision</th></tr></thead>
              <tbody className="divide-y divide-line">
                {data.lines.map((l) => (
                  <tr key={l.id} onClick={() => setSelected(l.id)} className={cx("cursor-pointer", line.id === l.id ? "bg-accent-soft/50" : "hover:bg-surface-2/60")}>
                    <td className="num px-4 py-2.5 text-muted">{l.number}</td>
                    <td className="px-3 py-2.5"><button className="text-left font-medium text-ink" onClick={() => setSelected(l.id)}>{l.description}</button><span className="block text-xs text-muted">{categoryLabel(l.category)}</span></td>
                    <td className="whitespace-nowrap px-3 py-2.5 font-mono text-xs">{l.item_code || "—"}</td>
                    <td className="num px-3 py-2.5 text-right font-medium">{money(l.amount, data.currency)}</td>
                    <td className="px-3 py-2.5">{l.cases.length ? l.cases.map((c) => <Badge key={c.id} tone={c.state === "resolved_verified" ? "success" : "danger"}>{ruleLabel(c.rule_id)}</Badge>) : <Badge tone="success" icon={<CheckCircle2 className="size-3" aria-hidden />}>No finding</Badge>}</td>
                    <td className="px-4 py-2.5"><StatusBadge state={l.decision === "approve" ? "approved" : l.decision === "challenge" ? "disputed" : l.decision === "pending" ? "draft" : "needs_review"} label={l.decision_label} /></td>
                  </tr>
                ))}
              </tbody>
              <tfoot className="border-t border-line text-sm">
                <tr><td colSpan={3} className="px-4 py-2 text-right text-muted">Line sum</td><td className="num px-3 py-2 text-right">{money(String(lineSum), data.currency)}</td><td colSpan={2} /></tr>
                <tr><td colSpan={3} className="px-4 py-1 text-right text-muted">Stated subtotal · tax · total</td><td className="num px-3 py-1 text-right" colSpan={3}>{money(data.subtotal, data.currency)} · {money(data.tax, data.currency)} · <b>{money(data.total, data.currency)}</b></td></tr>
              </tfoot>
            </table>
          </div>
        </Card>

        <Card className="p-4">
          <h2 className="mb-3 flex items-center gap-2 text-[15px] font-semibold text-ink"><Scale className="size-4 text-accent" aria-hidden /> Line {line.number} comparison</h2>
          <div className="grid gap-3">
            <div className="rounded-xl border border-line p-3"><div className="text-xs text-muted">Billed</div><div className="font-medium text-ink">{line.description}</div><div className="num text-lg font-semibold">{money(line.amount, data.currency)}</div></div>
            <div className="rounded-xl border border-line p-3">
              <div className="text-xs text-muted">What the contract says</div>
              {!data.approved_terms ? <p className="text-sm text-warning">No approved contract covers this period, so we can't check these charges yet.</p>
                : line.category === "base_fee" ? <p className="text-sm text-ink">Contract fee: <b className="num">{fees.length ? fees.map((f) => `${money(f.amount, data.currency)} per ${FEE_PERIOD[f.period] ?? f.period}`).join("; ") : "not recorded"}</b></p>
                  : included ? <p className="text-sm text-ink"><b>{included.code}</b> — {included.description} is <b>included</b> in the contract price (Annexure B).</p>
                    : <p className="text-sm text-ink">Not listed as an included item. Chargeable if an approved PO or change order covers it.</p>}
            </div>
            {data.approved_terms?.monitoring_from && data.period_start && data.approved_terms.monitoring_from > data.period_start &&
              <p className="rounded-xl bg-surface-2 p-3 text-xs text-muted">Service visits before {date(data.approved_terms.monitoring_from)} weren&apos;t monitored, so this invoice can&apos;t be checked against service reports for earlier dates.</p>}
            <WorkOrderNote line={line} />
            {line.cases.map((c) => (
              <Link key={c.id} href={`/issues?id=${c.id}`} className="block rounded-xl border border-danger/30 bg-danger-soft/40 p-3 hover:bg-danger-soft/60">
                <div className="flex items-center justify-between gap-2"><span className="text-sm font-medium text-ink">#{c.number} {c.title}</span><StatusBadge state={c.state} label={c.state_label} /></div>
                {c.amount && <div className="num mt-1 text-sm text-danger">Potential {money(c.amount, c.currency)}</div>}
              </Link>
            ))}
            {!line.cases.length && <p className="rounded-xl bg-success-soft/50 p-3 text-sm text-ink">No rule flagged this line{line.item_code ? " — an approved authorization or the approved terms cover it." : "."}</p>}
            {line.decision !== "pending" && <p className="text-xs text-muted">Decision by {line.decided_by}: {line.decision_label}{line.decision_reason ? ` — ${line.decision_reason}` : ""}</p>}
            {can("finance.review") ? (
              <div className="flex flex-wrap gap-2 border-t border-line pt-3">
                {DECISIONS.map(([v, l]) => <Button key={v} size="sm" variant={v === "challenge" ? "danger" : v === "approve" ? "primary" : "secondary"} onClick={() => setDeciding({line, decision: v})}>{l}</Button>)}
              </div>
            ) : <p className="text-xs text-muted">{can("team.manage") ? <>Deciding on invoice lines needs the Finance reviewer role. <Link href="/team" className="font-medium text-accent">Add it to your access in Team</Link>.</>
              : "Deciding on invoice lines needs the Finance reviewer role. Ask a workspace owner to give it to you."}</p>}
          </div>
        </Card>
      </div>
      <Modal open={Boolean(deciding)} onOpenChange={(o) => !o && setDeciding(null)} title={`${DECISIONS.find(([v]) => v === deciding?.decision)?.[1]} — line ${deciding?.line.number}`} description="This is your review decision. It does not change any payment.">
        <Field label={deciding?.decision === "approve" ? "Note (optional)" : "Reason (required)"}><textarea className="field min-h-20" value={reason} onChange={(e) => setReason(e.target.value)} /></Field>
        <InlineError error={decide.error} />
        <div className="mt-4 flex justify-end gap-2"><Button variant="ghost" onClick={() => setDeciding(null)}>Cancel</Button><Button variant="primary" busy={decide.isPending} onClick={() => decide.mutate()}>Record decision</Button></div>
      </Modal>
    </div>
  );
}
