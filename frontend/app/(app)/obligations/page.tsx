"use client";
import {CalendarClock} from "lucide-react";
import Link from "next/link";
import {useRouter, useSearchParams} from "next/navigation";
import {useMemo} from "react";
import {Card, EmptyState, ErrorState, LoadingRows, PageHeader, StatusBadge, Tabs, cx} from "@/components/ui";
import {date} from "@/lib/format";
import {periodLabel} from "@/lib/labels";
import type {Occurrence, Page} from "@/lib/types";
import {useWsQuery} from "@/lib/workspace";

type View = "upcoming" | "due" | "gaps" | "documented" | "all";
const today = () => new Date().toISOString().slice(0, 10);
const plus = (days: number) => new Date(Date.now() + days * 864e5).toISOString().slice(0, 10);

export default function ObligationsPage() {
  const params = useSearchParams();
  const router = useRouter();
  const view = (params.get("view") as View) || "upcoming";
  const contract = params.get("contract");
  const query = new URLSearchParams({limit: "100"});
  if (contract) query.set("contract_id", contract);
  if (view === "upcoming") { query.set("from", today()); query.set("to", plus(60)); }
  if (view === "due") { query.set("from", today()); query.set("to", plus(7)); query.set("evidence", "missing,conflicting"); }
  if (view === "gaps") query.set("state", "overdue_unverified");
  if (view === "documented") query.set("evidence", "matched,confirmed");
  const {data, error, isLoading, refetch} = useWsQuery<Page<Occurrence>>(`obligations?${query}`);
  const heat = useWsQuery<Page<Occurrence>>(`obligations?limit=100&from=${new Date(Date.now() - 270 * 864e5).toISOString().slice(0, 10)}&to=${plus(90)}`);
  const months = useMemo(() => {
    const map = new Map<string, {total: number; ok: number; gap: number}>();
    heat.data?.items.forEach((o) => {
      const key = o.due_date.slice(0, 7);
      const m = map.get(key) ?? {total: 0, ok: 0, gap: 0};
      m.total += 1;
      if (["matched", "confirmed"].includes(o.evidence_state)) m.ok += 1;
      if (o.state === "overdue_unverified") m.gap += 1;
      map.set(key, m);
    });
    return [...map.entries()].sort();
  }, [heat.data]);
  const groups = useMemo(() => {
    const map = new Map<string, Occurrence[]>();
    data?.items.forEach((o) => {
      const key = `${o.due_date}|${o.title}|${o.site ?? ""}|${o.contract}`;
      map.set(key, [...(map.get(key) ?? []), o]);
    });
    return [...map.entries()];
  }, [data]);
  const setView = (v: View) => {
    const next = new URLSearchParams(params.toString());
    next.set("view", v);
    router.replace(`/obligations?${next}`);
  };
  return (
    <div className="mx-auto max-w-[1440px]">
      <PageHeader title="Obligations" description="Every service visit your approved contracts require, and whether proof has arrived." />
      {months.length > 0 && (
        <Card className="mb-5 p-4">
          <div className="mb-3 flex items-center justify-between text-xs text-muted"><span>Proof received by month</span>
            <span className="flex items-center gap-3"><span className="flex items-center gap-1"><i className="inline-block size-2 rounded-sm bg-accent" />documented</span><span className="flex items-center gap-1"><i className="inline-block size-2 rounded-sm bg-danger" />overdue, no proof</span></span></div>
          <div className="flex gap-2 overflow-x-auto pb-1">
            {months.map(([m, s]) => (
              <div key={m} className="w-20 shrink-0">
                <div className="flex h-16 flex-col-reverse overflow-hidden rounded-md bg-surface-3" aria-label={`${m}: ${s.ok} of ${s.total} documented, ${s.gap} overdue`}>
                  <div className="bg-accent/80" style={{height: `${(s.ok / s.total) * 100}%`}} />
                  <div className="bg-danger/80" style={{height: `${(s.gap / s.total) * 100}%`}} />
                </div>
                <div className="mt-1 text-center text-[11px] text-muted">{new Date(`${m}-01T00:00:00`).toLocaleString("en", {month: "short", year: "2-digit"})}</div>
                <div className="num text-center text-[11px] text-faint">{s.ok}/{s.total}</div>
              </div>
            ))}
          </div>
        </Card>
      )}
      <div className="mb-4 flex flex-wrap items-center gap-3">
        <Tabs label="Obligation views" value={view} onChange={setView} tabs={[
          {value: "upcoming", label: "Next 60 days"}, {value: "due", label: "Due in 7 days"}, {value: "gaps", label: "Overdue without proof"},
          {value: "documented", label: "Documented"}, {value: "all", label: "All"}]} />
        {contract && <Link href="/obligations" className="text-sm text-accent">Clear contract filter</Link>}
      </div>
      <Card className="overflow-hidden">
        {isLoading ? <LoadingRows /> : error ? <ErrorState error={error} retry={refetch} /> : !groups.length ? (
          <EmptyState icon={<CalendarClock className="size-5" aria-hidden />} title="No visits in this view">{view === "gaps" ? "No overdue obligations without accepted proof." : "Approve a contract to generate monitored obligations."}</EmptyState>
        ) : (
          <ul className="divide-y divide-line">
            {groups.map(([key, items]) => {
              const first = items[0];
              const ok = items.filter((o) => ["matched", "confirmed"].includes(o.evidence_state)).length;
              const confirmed = items.filter((o) => o.evidence_state === "confirmed").length;
              return (
                <li key={key} className="px-4 py-3.5">
                  <div className="flex flex-wrap items-start justify-between gap-3">
                    <div className="flex gap-3">
                      <div className="flex size-11 shrink-0 flex-col items-center justify-center rounded-xl border border-line bg-surface-2 text-center">
                        <span className="text-[9px] font-semibold uppercase text-muted">{new Date(`${first.due_date}T00:00:00`).toLocaleString("en", {month: "short"})}</span>
                        <span className="num text-sm font-semibold text-ink">{new Date(`${first.due_date}T00:00:00`).getDate()}</span>
                      </div>
                      <div>
                        <div className="text-sm font-medium text-ink">{first.title} <span className="text-muted">· {periodLabel(first.period)}</span></div>
                        <div className="text-xs text-muted"><Link href={`/contracts/${first.contract_id}`} className="hover:text-accent">{first.contract}</Link> · {first.vendor}{first.site ? ` · ${first.site}` : ""} · window {date(first.window_start)} – {date(first.due_date)}</div>
                      </div>
                    </div>
                    <div className="flex items-center gap-3">
                      <span className="num text-xs text-muted">{ok}/{items.length} documented{first.confirmation_required ? ` · ${confirmed} confirmed` : ""}</span>
                      <StatusBadge state={first.state} label={first.state_label} />
                    </div>
                  </div>
                  <div className="mt-2.5 flex flex-wrap gap-1 pl-14">
                    {items.map((o) => (
                      <span key={o.id} title={`${o.asset}: ${o.evidence_state}`} className={cx("rounded-md px-1.5 py-0.5 text-[11px] font-medium",
                        o.evidence_state === "confirmed" ? "bg-success-soft text-success" : o.evidence_state === "matched" ? "bg-accent-soft text-accent"
                          : o.state === "overdue_unverified" ? "bg-danger-soft text-danger" : "bg-surface-3 text-muted")}>
                        {o.asset ?? "Contract"}{o.evidence_state === "missing" && o.state === "overdue_unverified" ? " ✕" : o.evidence_state === "confirmed" ? " ✓✓" : o.evidence_state === "matched" ? " ✓" : ""}
                      </span>
                    ))}
                  </div>
                </li>
              );
            })}
          </ul>
        )}
      </Card>
      <p className="mt-3 text-xs text-faint">✓ report received · ✓✓ confirmed on site · ✕ no report</p>
    </div>
  );
}
