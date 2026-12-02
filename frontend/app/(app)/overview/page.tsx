"use client";
import {useMutation, useQueryClient} from "@tanstack/react-query";
import {
  AlertTriangle, ArrowRight, ArrowUpRight, CalendarClock, CheckCircle2, CircleDashed, FileCheck2, FileText, Inbox,
  Banknote, Info, RefreshCw, Siren, Sparkles,
} from "lucide-react";
import {motion} from "motion/react";
import Link from "next/link";
import type {ReactNode} from "react";
import {toast} from "sonner";
import {ActorIcon, Badge, Button, Card, ErrorState, Meter, SectionTitle, SeverityBar, Skeleton, StatusBadge, Tip, cx} from "@/components/ui";
import {api, errorMessage} from "@/lib/api";
import {date, money, pct, plural, relative} from "@/lib/format";
import type {Overview} from "@/lib/types";
import {useWorkspace, useWsQuery} from "@/lib/workspace";

const rise = (i: number) => ({initial: {opacity: 0, y: 6}, animate: {opacity: 1, y: 0}, transition: {delay: i * 0.04, duration: 0.25}});

/** Consecutive identical entries (e.g. routine checks that changed nothing) become one line with a count. */
function collapse(events: Overview["activity"]) {
  const rows: {event: Overview["activity"][number]; repeats: number}[] = [];
  for (const event of events) {
    const last = rows[rows.length - 1];
    if (last && last.event.summary === event.summary && last.event.actor_type === event.actor_type) last.repeats += 1;
    else rows.push({event, repeats: 1});
  }
  return rows;
}

function greeting() {
  const h = new Date().getHours();
  return h < 12 ? "Good morning" : h < 17 ? "Good afternoon" : "Good evening";
}

function Kpi({href, label, value, sub, icon, definition, tone = "neutral", children, i}: {
  href: string; label: string; value: ReactNode; sub?: ReactNode; icon: ReactNode; definition: string;
  tone?: "neutral" | "warning" | "danger" | "accent"; children?: ReactNode; i: number;
}) {
  const ring = {neutral: "text-muted bg-surface-2", warning: "text-warning bg-warning-soft", danger: "text-danger bg-danger-soft", accent: "text-accent bg-accent-soft"}[tone];
  return (
    <motion.div {...rise(i)}>
      <Link href={href} className="card group relative block h-full p-4 transition-all hover:-translate-y-px hover:border-line-strong hover:shadow-pop">
        <div className="flex items-start justify-between">
          <span className={cx("flex size-8 items-center justify-center rounded-lg", ring)}>{icon}</span>
          <Tip label={definition}><span tabIndex={0} aria-label={`How ${label} is calculated`} className="text-faint hover:text-muted"><Info className="size-3.5" aria-hidden /></span></Tip>
        </div>
        <div className="mt-3 text-[13px] text-muted">{label}</div>
        <div className="num mt-0.5 flex items-baseline gap-2 text-[26px] font-semibold leading-tight tracking-tight text-ink">{value}</div>
        {sub && <div className="mt-1 text-xs text-muted">{sub}</div>}
        {children && <div className="mt-3">{children}</div>}
        <ArrowUpRight className="absolute right-3 bottom-3 size-4 text-faint opacity-0 transition-opacity group-hover:opacity-100" aria-hidden />
      </Link>
    </motion.div>
  );
}

function WorkOrdersCard({data}: {data: Overview["work_orders"]}) {
  const stats = [
    {href: "/work-orders?tab=open", label: "Open", value: data.open, tone: "text-ink"},
    {href: "/work-orders", label: "Late response", value: data.late, tone: data.late ? "text-danger" : "text-ink"},
    {href: "/work-orders?tab=all&status=awaiting_verification", label: "To verify", value: data.awaiting_verification, tone: data.awaiting_verification ? "text-warning" : "text-ink"},
  ];
  return (
    <Card className="p-5">
      <SectionTitle title={<span id="work-orders-title">Work orders</span>} hint="Breakdowns and vendor response"
        action={<Link href="/work-orders" className="text-sm font-medium text-accent">All →</Link>} />
      <div className="grid grid-cols-3 gap-2">
        {stats.map((stat) => (
          <Link key={stat.label} href={stat.href} className="rounded-xl border border-line px-3 py-2 transition-colors hover:bg-surface-2">
            <div className={cx("num text-xl font-semibold leading-tight", stat.tone)}>{stat.value}</div>
            <div className="text-[11px] text-muted">{stat.label}</div>
          </Link>
        ))}
      </div>
      {data.items.length ? (
        <ul className="mt-3 divide-y divide-line">
          {data.items.map((item) => (
            <li key={item.id}>
              <Link href={`/work-orders/${item.id}`} className="block py-2.5 hover:text-accent">
                <div className="flex items-center justify-between gap-2">
                  <span className="truncate text-sm font-medium text-ink">{item.reference}</span>
                  <Badge tone={item.late ? "danger" : "warning"}>{item.status_label}</Badge>
                </div>
                <div className="truncate text-xs text-muted">{item.next_step} · {item.site} · {item.vendor}</div>
              </Link>
            </li>
          ))}
        </ul>
      ) : (
        <p className="mt-3 flex items-center gap-2 text-sm text-muted">
          <Siren className="size-4 shrink-0 text-faint" aria-hidden />{data.open ? "No late responses and nothing waiting for verification." : "No open work orders."}
        </p>
      )}
      {data.attention > data.items.length && <Link href="/work-orders" className="mt-2 block text-xs font-medium text-accent">+{data.attention - data.items.length} more need attention</Link>}
    </Card>
  );
}

function OverviewSkeleton() {
  return (
    <div className="space-y-6" role="status" aria-label="Loading overview">
      <Skeleton className="h-8 w-72" />
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">{[0, 1, 2, 3].map((i) => <Skeleton key={i} className="h-40" />)}</div>
      <div className="grid gap-4 xl:grid-cols-3"><Skeleton className="h-96 xl:col-span-2" /><Skeleton className="h-96" /></div>
    </div>
  );
}

function SetupChecklist({setup}: {setup: Overview["setup"]}) {
  const steps = [
    {done: setup.sites > 0, label: "Register sites", href: "/directory?tab=sites"},
    {done: (setup.vendors ?? 1) > 0, label: "Add vendors and verified contacts", href: "/directory?tab=vendors"},
    {done: setup.assets > 0, label: "Import your asset register", href: "/directory?tab=assets"},
    {done: setup.contracts > 0, label: "Upload a signed contract", href: "/contracts?new=1"},
    {done: setup.active_contracts > 0, label: "Review and approve obligations", href: "/contracts"},
    {done: setup.evidence > 0, label: "Add service evidence", href: "/evidence"},
  ];
  const done = steps.filter((s) => s.done).length;
  return (
    <Card className="mb-6 overflow-hidden">
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-line bg-accent-soft/40 px-5 py-4">
        <div>
          <h2 className="text-[15px] font-semibold text-ink">Set up monitoring</h2>
          <p className="text-sm text-muted">Nothing is monitored until a contract version is approved. We never show “all clear” without coverage.</p>
        </div>
        <span className="num text-sm text-muted">{done} of {steps.length} done</span>
      </div>
      <ol className="grid gap-px bg-line sm:grid-cols-2 lg:grid-cols-3">
        {steps.map((s, i) => (
          <li key={s.label} className="bg-surface">
            <Link href={s.href} className="flex items-center gap-3 px-5 py-3.5 text-sm hover:bg-surface-2">
              {s.done ? <CheckCircle2 className="size-5 text-success" aria-label="Done" /> : <CircleDashed className="size-5 text-faint" aria-label="To do" />}
              <span className={cx("flex-1", s.done ? "text-muted line-through" : "font-medium text-ink")}>{i + 1}. {s.label}</span>
              {!s.done && <ArrowRight className="size-4 text-faint" aria-hidden />}
            </Link>
          </li>
        ))}
      </ol>
    </Card>
  );
}

export default function OverviewPage() {
  const {session, ws, can, workspace} = useWorkspace();
  const client = useQueryClient();
  const {data, error, isLoading, refetch, dataUpdatedAt} = useWsQuery<Overview>("overview", {refetchInterval: 60_000});
  const run = useMutation({
    mutationFn: () => api<{status: string; result: Record<string, number>}>(ws("agent/run"), {method: "POST", body: {}}),
    onSuccess: (r) => {
      toast.success(`Check complete: ${plural(r.result.opened ?? 0, "issue")} opened or updated, ${r.result.resolved ?? 0} resolved.`);
      client.invalidateQueries({queryKey: [workspace.id]});
    },
    onError: (e) => toast.error(errorMessage(e)),
  });
  if (isLoading) return <OverviewSkeleton />;
  if (error || !data) return <ErrorState error={error} retry={refetch} />;
  const {kpis} = data;
  const currencies = Object.entries(kpis.exposure).filter(([c]) => c !== "?");
  const coverage = pct(kpis.evidence_coverage.numerator, kpis.evidence_coverage.denominator);
  const sev = kpis.open_cases.by_severity;
  const urgent = (sev.critical ?? 0) + (sev.high ?? 0);
  return (
    <div className="mx-auto max-w-[1440px]">
      <motion.div {...rise(0)} className="mb-6 flex flex-wrap items-end justify-between gap-4">
        <div>
          <div className="mb-1 flex items-center gap-2 text-xs text-muted">
            <span>{date(data.today, {weekday: "long", day: "numeric", month: "long"})}</span><span aria-hidden>·</span>
            <span>{data.workspace.timezone}</span><span aria-hidden>·</span>
            <span>Updated {relative(new Date(dataUpdatedAt).toISOString())}</span>
          </div>
          <h1 className="text-2xl font-semibold tracking-tight text-ink">{greeting()}, {session.username}</h1>
          <p className="mt-1 text-sm text-muted">
            {kpis.open_cases.value === 0 && data.setup.active_contracts > 0 ? "Everything is on track across your contracts."
              : <>You have <b className="font-semibold text-ink">{urgent} urgent</b> and {kpis.open_cases.value - urgent} other open issue{kpis.open_cases.value - urgent === 1 ? "" : "s"}.</>}
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          {can("agent.control") && <Button onClick={() => run.mutate()} busy={run.isPending} icon={<RefreshCw className="size-4" aria-hidden />}>Run check now</Button>}
          {can("contract.edit") && <Link href="/contracts?new=1"><Button variant="primary" icon={<FileText className="size-4" aria-hidden />}>Add contract</Button></Link>}
        </div>
      </motion.div>

      {data.setup.active_contracts === 0 && <SetupChecklist setup={data.setup} />}
      {(data.agent.monitoring_paused || data.agent.outbound_paused) && (
        <div role="status" className="mb-6 flex items-center gap-3 rounded-xl border border-warning/30 bg-warning-soft px-4 py-3 text-sm text-ink">
          <AlertTriangle className="size-4 text-warning" aria-hidden />
          {data.agent.monitoring_paused ? "Monitoring is paused by an administrator — deadlines are not being evaluated." : "Outbound follow-ups are paused. Monitoring and manual work continue."}
          <Link href="/activity" className="ml-auto font-medium text-accent">Review controls</Link>
        </div>
      )}

      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <Kpi i={1} href="/issues" label="Open issues" icon={<Inbox className="size-4" aria-hidden />} tone={urgent ? "danger" : "neutral"}
          value={kpis.open_cases.value} definition={kpis.open_cases.definition}
          sub={kpis.open_cases.snoozed ? `Plus ${kpis.open_cases.snoozed} snoozed` : "Need action from your team"}>
          <div className="flex h-1.5 overflow-hidden rounded-full bg-surface-3" aria-hidden>
            {(["critical", "high", "medium", "low"] as const).map((s) => sev[s] ? (
              <div key={s} style={{width: `${(sev[s] / Math.max(1, kpis.open_cases.value)) * 100}%`}}
                className={{critical: "bg-danger", high: "bg-danger/80", medium: "bg-warning", low: "bg-info"}[s]} />) : null)}
          </div>
          <div className="mt-1.5 flex gap-3 text-[11px] text-muted">{(["high", "medium", "low"] as const).map((s) => <span key={s}>{sev[s] ?? 0} {s}</span>)}</div>
        </Kpi>
        <Kpi i={2} href="/obligations?view=due" label="Visits due this week" icon={<CalendarClock className="size-4" aria-hidden />}
          tone={kpis.due_7_days.value ? "warning" : "neutral"} value={kpis.due_7_days.value} definition={kpis.due_7_days.definition}
          sub="Still waiting for proof" />
        <Kpi i={3} href="/invoices" label="Possible overcharges" icon={<Banknote className="size-4" aria-hidden />} tone="warning"
          definition="Charges that may not match the contract and are still under review. Confirmed means finance agreed; recovered means a credit or avoided payment was recorded with proof."
          value={currencies.length ? money(currencies[0][1].potential, currencies[0][0]) : money("0", data.workspace.currency)}
          sub={currencies.length ? <>Confirmed {money(currencies[0][1].confirmed, currencies[0][0])} · <span className="text-success">Recovered {money(currencies[0][1].realized, currencies[0][0])}</span>
            {currencies[0][1].unknown ? <> · {currencies[0][1].unknown} to assess</> : null}</> : "Nothing flagged"} />
        <Kpi i={4} href="/obligations?view=gaps" label="Service proof received" icon={<FileCheck2 className="size-4" aria-hidden />}
          tone={coverage !== null && coverage < 90 ? "warning" : "accent"} definition={kpis.evidence_coverage.definition}
          value={coverage === null ? "—" : <>{coverage}<span className="text-base text-muted">%</span></>}
          sub={<span className="num">{kpis.evidence_coverage.numerator} of {kpis.evidence_coverage.denominator} visits · {kpis.evidence_coverage.confirmed} confirmed on site</span>}>
          <Meter value={kpis.evidence_coverage.numerator} max={kpis.evidence_coverage.denominator} label="Service proof received" tone={coverage !== null && coverage < 90 ? "warning" : "accent"} />
        </Kpi>
      </div>

      {/* Two independent columns so a tall card never leaves a gap beside it. Below xl the wrappers vanish and `order` sets a sensible single-column sequence. */}
      <div className="mt-6 flex flex-col gap-6 xl:grid xl:grid-cols-3 xl:items-start">
        <div className="contents xl:col-span-2 xl:block xl:space-y-6">
        <motion.section {...rise(5)} className="order-1 min-w-0" aria-labelledby="queue-title">
          <Card className="overflow-hidden">
            <div className="flex items-center justify-between border-b border-line px-5 py-3.5">
              <div>
                <h2 id="queue-title" className="text-[15px] font-semibold text-ink">Needs your attention</h2>
                <p className="text-xs text-muted">Most urgent first.</p>
                
              </div>
              <Link href="/issues" className="text-sm font-medium text-accent">All issues →</Link>
            </div>
            {data.queue.length === 0 ? (
              <div className="px-5 py-12 text-center text-sm text-muted">
                {data.setup.active_contracts ? "No open exceptions. Monitoring continues on every approved obligation." : "No contracts are monitored yet."}
              </div>
            ) : (
              <ul className="divide-y divide-line">
                {data.queue.map((c) => (
                  <li key={c.id}>
                    <Link href={`/issues?id=${c.id}`} className="flex items-stretch gap-3 px-5 py-3.5 transition-colors hover:bg-surface-2/60">
                      <SeverityBar severity={c.severity} />
                      <div className="min-w-0 flex-1">
                        <div className="flex items-center gap-2">
                          <span className="num text-xs text-faint">#{c.number}</span>
                          <span className="truncate text-sm font-medium text-ink">{c.title}</span>
                        </div>
                        <div className="mt-1 flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-muted">
                          {c.vendor && <span>{c.vendor}</span>}{c.site && <span>· {c.site}</span>}
                          {c.next_action && <span className="text-accent">→ {c.next_action}</span>}
                        </div>
                      </div>
                      <div className="flex shrink-0 flex-col items-end justify-center gap-1">
                        {c.amount ? <span className="num text-sm font-semibold text-ink">{money(c.amount, c.currency)}</span> : null}
                        <StatusBadge state={c.state} label={c.state_label} />
                      </div>
                    </Link>
                  </li>
                ))}
              </ul>
            )}
          </Card>
        </motion.section>

        <motion.section {...rise(7)} className="order-3 min-w-0 xl:order-none">
          <Card className="overflow-hidden">
            <div className="border-b border-line px-5 py-3.5">
              <h2 className="text-[15px] font-semibold text-ink">Vendor performance</h2>
              <p className="text-xs text-muted">Based on each vendor&apos;s own contract.</p>
              
            </div>
            <div className="overflow-x-auto" role="region" aria-label="Vendor performance table" tabIndex={0}>
              <table className="w-full min-w-[560px] text-sm">
                <thead><tr className="text-left text-xs text-muted">
                  <th className="px-5 py-2.5 font-medium">Vendor</th><th className="px-3 py-2.5 font-medium">Proof received</th>
                  <th className="px-3 py-2.5 font-medium">Confirmed on site</th><th className="px-3 py-2.5 font-medium">Late responses</th>
                  <th className="px-5 py-2.5 text-right font-medium">Open issues</th>
                </tr></thead>
                <tbody className="divide-y divide-line">
                  {data.vendors.length === 0 && <tr><td colSpan={5} className="px-5 py-8 text-center text-muted">Vendor results appear after the first service deadline passes.</td></tr>}
                  {data.vendors.map((v) => {
                    const p = pct(v.documented, v.eligible);
                    return (
                      <tr key={v.vendor_id}>
                        <td className="px-5 py-3 font-medium text-ink">{v.vendor}</td>
                        <td className="px-3 py-3"><div className="flex items-center gap-2"><div className="w-24"><Meter value={v.documented} max={v.eligible} label={`${v.vendor} documented`} tone={p !== null && p < 90 ? "warning" : "accent"} /></div><span className="num text-xs text-muted">{v.documented}/{v.eligible}</span></div></td>
                        <td className="num px-3 py-3 text-muted">{v.confirmed}/{v.eligible}</td>
                        <td className="num px-3 py-3">{v.sla_events ? <span className={v.sla_breaches ? "text-danger" : "text-muted"}>{v.sla_breaches} of {v.sla_events} work orders</span> : <span className="text-faint">No work orders</span>}</td>
                        <td className="num px-5 py-3 text-right">{v.open_cases}</td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </Card>
        </motion.section>
        </div>
        <div className="contents xl:block xl:space-y-6">
        <motion.section {...rise(5)} className="order-2 min-w-0" aria-labelledby="work-orders-title"><WorkOrdersCard data={data.work_orders} /></motion.section>
        <motion.section {...rise(6)} className="order-4 min-w-0" aria-labelledby="upcoming-title">
          <Card className="h-full p-5">
            <SectionTitle title={<span id="upcoming-title">Upcoming deadlines</span>} hint="Next 45 days" action={<Link href="/obligations" className="text-sm font-medium text-accent">Calendar →</Link>} />
            {data.upcoming.length === 0 ? <p className="py-8 text-center text-sm text-muted">No approved deadlines in the next 45 days.</p> : (
              <ol className="relative space-y-4 before:absolute before:bottom-1 before:left-[19px] before:top-1 before:w-px before:bg-line">
                {data.upcoming.map((u, i) => {
                  const d = new Date(`${u.date}T00:00:00`);
                  return (
                    <li key={i} className="relative flex gap-3">
                      <div className={cx("z-10 flex size-10 shrink-0 flex-col items-center justify-center rounded-xl border text-center",
                        u.kind === "renewal" ? "border-violet/30 bg-violet-soft text-violet" : "border-line bg-surface text-ink")}>
                        <span className="text-[9px] font-semibold uppercase leading-none">{d.toLocaleString("en", {month: "short"})}</span>
                        <span className="num text-sm font-semibold leading-tight">{d.getDate()}</span>
                      </div>
                      <div className="min-w-0 pt-0.5">
                        <Link href={u.kind === "renewal" ? `/contracts/${u.contract_id}` : `/obligations?contract=${u.contract_id}`} className="block truncate text-sm font-medium text-ink hover:text-accent">{u.title}</Link>
                        <div className="text-xs text-muted">{u.vendor}{u.site ? ` · ${u.site}` : ""}</div>
                        {u.kind === "obligation" && <div className="num mt-1 text-xs text-muted">{u.documented} of {u.count} reported</div>}
                      </div>
                    </li>
                  );
                })}
              </ol>
            )}
          </Card>
        </motion.section>
        <motion.section {...rise(8)} className="order-5 min-w-0 xl:order-none">
          <Card className="h-full p-5">
            <SectionTitle title={<span className="flex items-center gap-2">Agent activity <span className="pulse-dot inline-block size-1.5 rounded-full bg-accent text-accent" aria-hidden /></span>} hint="What OpsSentinel and your team did"
              action={<Link href="/activity" className="text-sm font-medium text-accent">All →</Link>} />
            <ul className="space-y-3.5">
              {collapse(data.activity).slice(0, 5).map(({event: e, repeats}) => (
                <li key={e.id} className="flex gap-2.5">
                  <ActorIcon type={e.actor_type} />
                  <div className="min-w-0">
                    <p className="line-clamp-2 text-[13px] leading-snug text-ink">{e.summary}{repeats > 1 && <span className="text-faint"> · {repeats} times</span>}</p>
                    <p className="text-[11px] text-faint">{e.actor ?? e.actor_type} · {relative(e.occurred_at)}</p>
                  </div>
                </li>
              ))}
            </ul>
            <button onClick={() => window.dispatchEvent(new KeyboardEvent("keydown", {key: "j", metaKey: true}))}
              className="mt-5 flex w-full items-center gap-2 rounded-xl border border-dashed border-violet/40 bg-violet-soft/50 px-3 py-2.5 text-left text-sm text-violet hover:bg-violet-soft">
              <Sparkles className="size-4" aria-hidden /> Ask “what changed since yesterday?”
            </button>
          </Card>
        </motion.section>
        </div>
      </div>

      <p className="mt-6 flex items-center gap-1.5 text-xs text-faint"><Badge>as of {date(data.as_of, {hour: "2-digit", minute: "2-digit", day: "numeric", month: "short"})}</Badge> Numbers include only the sites you have access to.</p>
    </div>
  );
}
