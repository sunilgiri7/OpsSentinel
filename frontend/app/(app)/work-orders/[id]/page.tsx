"use client";

import Link from "next/link";
import {useParams} from "next/navigation";
import {useMutation, useQueryClient} from "@tanstack/react-query";
import {ArrowLeft, CheckCircle2, FileCheck2, History, Receipt, ShieldAlert} from "lucide-react";
import {useState} from "react";
import {toast} from "sonner";
import {Button, Card, ErrorState, InlineError, LoadingRows, PageHeader, SectionTitle, cx} from "@/components/ui";
import {api} from "@/lib/api";
import {date, inZone, money, plural} from "@/lib/format";
import type {Ticket, TicketDetail} from "@/lib/types";
import {useWorkspace, useWsQuery} from "@/lib/workspace";
import {ActionDialog, PriorityBadge, ResponseBadge, TicketDialog, WorkStatusBadge, duration} from "../ticket";

const MILESTONES = [
  ["reported_at", "Reported", null], ["acknowledged_at", "Vendor acknowledged", "acknowledged"],
  ["arrived_at", "Vendor arrived", "arrived"], ["restored_at", "Service restored", "restored"],
] as const;

const covers = (grant: unknown, siteId: string) => grant === "all" || (Array.isArray(grant) && grant.includes(siteId));

export default function WorkOrderDetailPage() {
  const {id} = useParams<{id: string}>();
  const {capabilities, ws, workspace} = useWorkspace();
  const client = useQueryClient();
  const {data: ticket, isLoading, error, refetch} = useWsQuery<TicketDetail>(`work-orders/${id}`);
  const [dialog, setDialog] = useState<"edit" | "verify" | "cancel" | null>(null);
  const reopen = useMutation({
    mutationFn: (t: Ticket) => api<Ticket>(ws(`work-orders/${t.id}/reopen`), {method: "POST", body: {revision: t.revision}}),
    onSuccess: () => { client.invalidateQueries({queryKey: [workspace.id]}); toast.success("Work order reopened."); },
  });
  if (isLoading) return <LoadingRows />;
  if (error || !ticket) return <ErrorState error={error} retry={refetch} />;

  const canEdit = covers(capabilities["evidence.add"], ticket.site_id);
  const canVerify = covers(capabilities["evidence.confirm"], ticket.site_id);
  const live = ticket.status !== "verified" && ticket.status !== "cancelled";
  const needsAttention = ticket.open_issues > 0 || ticket.status === "awaiting_verification";
  const reported = ticket.reported_at ? new Date(ticket.reported_at).getTime() : null;
  const checkFor = (event: string | null) => ticket.response_checks.find((check) => check.end_event === event);

  return (
    <div className="mx-auto max-w-5xl space-y-4">
      <Link href="/work-orders" className="inline-flex items-center gap-1 text-sm text-accent hover:underline"><ArrowLeft className="size-3.5" aria-hidden />Work orders</Link>
      <PageHeader title={ticket.reference}
        description={[ticket.site, ticket.asset, ticket.vendor].filter(Boolean).join(" · ")}
        actions={canEdit && live && <Button onClick={() => setDialog("edit")}>Update work order</Button>} />
      {ticket.description && <p className="break-words text-sm">{ticket.description}</p>}

      <Card className={cx("flex flex-wrap items-center justify-between gap-3 p-4", needsAttention && "border-warning/40")}>
        <div className="min-w-0 space-y-1">
          <div className="flex flex-wrap items-center gap-2"><WorkStatusBadge ticket={ticket} /><PriorityBadge ticket={ticket} always /></div>
          <p className="text-xs uppercase tracking-wide text-muted">Next step</p>
          <p className="break-words text-base font-semibold">{ticket.next_step}</p>
          {ticket.status === "verified" && <p className="text-sm text-muted">Verified{ticket.verified_by && ` by ${ticket.verified_by}`}{ticket.verified_at && ` on ${date(ticket.verified_at)}`}{ticket.status_note && ` · ${ticket.status_note}`}</p>}
          {ticket.status === "cancelled" && ticket.status_note && <p className="text-sm text-muted">Reason: {ticket.status_note}</p>}
        </div>
        <div className="flex flex-wrap gap-2">
          {ticket.status === "awaiting_verification" && canVerify && <Button variant="primary" icon={<CheckCircle2 className="size-4" aria-hidden />} onClick={() => setDialog("verify")}>Verify work</Button>}
          {live && canEdit && <Button variant="ghost" onClick={() => setDialog("cancel")}>Cancel</Button>}
          {!live && canEdit && <Button busy={reopen.isPending} onClick={() => reopen.mutate(ticket)}>Reopen</Button>}
        </div>
        <InlineError error={reopen.error} />
      </Card>

      <div className="grid gap-4 lg:grid-cols-[minmax(0,3fr)_minmax(0,2fr)]">
        <div className="space-y-4">
          <Card className="space-y-3 p-4">
            <SectionTitle title="Contract response" />
            {ticket.response_checks.length ? ticket.response_checks.map((check) => (
              <section key={check.key} className="space-y-2 border-t border-line pt-3 first:border-0 first:pt-0">
                <div className="flex flex-wrap items-center gap-2"><h3 className="text-sm font-medium">{check.title}</h3>
                  <ResponseBadge check={check} match={ticket.contract_match} /></div>
                <p className="text-sm text-muted">The vendor must reach the site within {plural(check.hours, "hour")} of the report.
                  {check.deadline && <> Deadline <span className="text-ink">{inZone(check.deadline, ticket.timezone)}</span>.</>}
                  {!check.deadline && " Add the reported time to see the deadline."}</p>
                {check.contract_id && <Link href={`/contracts/${check.contract_id}`} className="text-sm text-accent hover:underline">{check.contract} · Version {check.version}</Link>}
              </section>
            )) : <ResponseBadge match={ticket.contract_match} />}
            {ticket.contract_match === "ambiguous" && <p className="text-sm text-muted">More than one contract covers this site and vendor. Review the contracts before relying on a deadline.</p>}
          </Card>

          <Card className="p-4">
            <SectionTitle title="Timeline" hint={`Times in ${ticket.timezone.replaceAll("_", " ")}`} />
            <ol className="mt-3 space-y-0">
              {MILESTONES.map(([key, label, event], index) => {
                const value = ticket[key];
                const check = checkFor(event);
                const elapsed = value && reported !== null && key !== "reported_at" ? Math.round((new Date(value).getTime() - reported) / 60000) : null;
                return (
                  <li key={key} className="relative flex gap-3 pb-4 last:pb-0">
                    {index < MILESTONES.length - 1 && <span className="absolute left-[7px] top-4 h-full w-px bg-line" aria-hidden />}
                    <span className={cx("relative mt-1 size-4 shrink-0 rounded-full border-2", value ? "border-accent bg-accent" : "border-line-strong bg-surface")} aria-hidden />
                    <div className="min-w-0 flex-1 text-sm">
                      <div className="flex flex-wrap justify-between gap-x-3">
                        <span className="font-medium">{label}</span>
                        <span className={value ? "text-ink" : "text-muted"}>{value ? inZone(value, ticket.timezone) : "Not recorded"}</span>
                      </div>
                      {elapsed !== null && elapsed >= 0 && <p className="text-xs text-muted">{duration(elapsed)} after the report{check && ` · limit ${check.hours}h`}</p>}
                    </div>
                  </li>
                );
              })}
            </ol>
          </Card>
        </div>

        <div className="space-y-4">
          <Card className="space-y-3 p-4">
            <SectionTitle title="Linked records" />
            <div>
              <h3 className="mb-1 flex items-center gap-1.5 text-sm font-medium"><FileCheck2 className="size-4 text-muted" aria-hidden />Service reports</h3>
              {ticket.reports.length ? <ul className="divide-y divide-line">
                {ticket.reports.map((report) => <li key={report.id} className="py-2 text-sm">
                  <Link href={`/evidence?id=${report.id}`} className="break-words text-accent hover:underline">{report.title}</Link>
                  <div className="text-xs text-muted">{report.status_label}{report.service_date && ` · ${date(report.service_date)}`}</div>
                </li>)}
              </ul> : <p className="text-sm text-muted">No service report quotes {ticket.reference} yet. <Link href="/evidence" className="text-accent hover:underline">Add a report</Link> that lists it as the work-order number.</p>}
            </div>
            <div className="border-t border-line pt-3">
              <h3 className="mb-1 flex items-center gap-1.5 text-sm font-medium"><Receipt className="size-4 text-muted" aria-hidden />Invoice lines</h3>
              {ticket.invoice_lines.length ? <ul className="divide-y divide-line">
                {ticket.invoice_lines.map((line) => <li key={line.id} className="py-2 text-sm">
                  <Link href={`/invoices/${line.invoice_id}`} className="break-words text-accent hover:underline">Invoice {line.invoice} · line {line.number}</Link>
                  <div className="break-words text-xs text-muted">{line.description} · {money(line.amount, line.currency)} · {line.decision_label}</div>
                </li>)}
              </ul> : <p className="text-sm text-muted">No invoice line quotes this work order.</p>}
            </div>
            <div className="border-t border-line pt-3">
              <h3 className="mb-1 flex items-center gap-1.5 text-sm font-medium"><ShieldAlert className="size-4 text-muted" aria-hidden />Issues</h3>
              {ticket.issues.length ? <ul className="divide-y divide-line">
                {ticket.issues.map((issue) => <li key={issue.id} className="py-2 text-sm">
                  <Link href={`/issues?id=${issue.id}`} className="break-words text-accent hover:underline">#{issue.number} · {issue.title}</Link>
                  <div className="text-xs text-muted">{issue.state}</div>
                </li>)}
              </ul> : <p className="text-sm text-muted">No issues for this work order.</p>}
            </div>
          </Card>

          <Card className="space-y-2 p-4">
            <SectionTitle title="Recent updates" />
            {ticket.history.length ? <ul className="divide-y divide-line">
              {ticket.history.map((event) => <li key={event.id} className="flex gap-2 py-2 text-sm">
                <History className="mt-0.5 size-4 shrink-0 text-muted" aria-hidden />
                <div className="min-w-0"><p className="break-words">{event.summary}</p>
                  <p className="text-xs text-muted">{inZone(event.occurred_at, ticket.timezone)}{event.actor && ` · ${event.actor}`}</p></div>
              </li>)}
            </ul> : <p className="text-sm text-muted">No updates yet.</p>}
          </Card>
        </div>
      </div>
      {dialog === "edit" && <TicketDialog ticket={ticket} onClose={() => setDialog(null)} />}
      {(dialog === "verify" || dialog === "cancel") && <ActionDialog ticket={ticket} action={dialog} onClose={() => setDialog(null)} />}
    </div>
  );
}
