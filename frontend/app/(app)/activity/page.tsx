"use client";
import {useMutation, useQueryClient} from "@tanstack/react-query";
import {Activity, Cpu, Pause, Play, RefreshCw, Send} from "lucide-react";
import {motion} from "motion/react";
import {useState} from "react";
import {toast} from "sonner";
import {ActorIcon, Badge, Button, Card, EmptyState, ErrorState, Field, InlineError, LoadingRows, Modal, PageHeader, SectionTitle, StatusBadge, Tabs, cx} from "@/components/ui";
import {api} from "@/lib/api";
import {dateTime, relative} from "@/lib/format";
import type {ActivityEvent, Page} from "@/lib/types";
import {useWorkspace, useWsQuery} from "@/lib/workspace";

type Agent = {ai: {available: boolean; total: number; tasks: {task: string; count: number}[]};
  outbound_paused: boolean; monitoring_paused: boolean; reason: string; updated_at: string; updated_by: string | null;
  runs: {id: string; handler: string; status: string; started_at: string; finished_at: string | null; result: Record<string, unknown>; error: string}[];
  outbound_provider: string; model_provider: string};

function Control({title, description, paused, icon, onToggle, disabled}: {title: string; description: string; paused: boolean; icon: React.ReactNode; onToggle: () => void; disabled: boolean}) {
  return (
    <div className={cx("flex items-start gap-3 rounded-xl border p-4", paused ? "border-warning/40 bg-warning-soft/40" : "border-line")}>
      <span className={cx("flex size-9 items-center justify-center rounded-lg", paused ? "bg-warning-soft text-warning" : "bg-accent-soft text-accent")}>{icon}</span>
      <div className="min-w-0 flex-1">
        <div className="flex items-center gap-2 text-sm font-semibold text-ink">{title}<Badge tone={paused ? "warning" : "success"}>{paused ? "Paused" : "Active"}</Badge></div>
        <p className="text-xs text-muted">{description}</p>
      </div>
      <Button size="sm" variant={paused ? "primary" : "secondary"} disabled={disabled} onClick={onToggle} icon={paused ? <Play className="size-3.5" aria-hidden /> : <Pause className="size-3.5" aria-hidden />}>{paused ? "Resume" : "Pause"}</Button>
    </div>
  );
}

export default function ActivityPage() {
  const {ws, can, workspace} = useWorkspace();
  const client = useQueryClient();
  const [filter, setFilter] = useState<"" | "rule" | "human" | "model" | "system">("");
  const events = useWsQuery<Page<ActivityEvent>>(`activity?limit=100${filter ? `&actor_type=${filter}` : ""}`, {refetchInterval: 30_000});
  const agent = useWsQuery<Agent>("agent", {refetchInterval: 30_000});
  const [pending, setPending] = useState<null | {key: "outbound_paused" | "monitoring_paused"; value: boolean}>(null);
  const [reason, setReason] = useState("");
  const toggle = useMutation({
    mutationFn: () => api<Agent>(ws("agent"), {method: "POST", body: {[pending!.key]: pending!.value, reason}}),
    onSuccess: () => { client.invalidateQueries({queryKey: [workspace.id]}); setPending(null); setReason(""); toast.success("Saved. Your change has been recorded."); },
  });
  const run = useMutation({mutationFn: () => api(ws("agent/run"), {method: "POST", body: {}}), onSuccess: () => client.invalidateQueries({queryKey: [workspace.id]})});
  return (
    <div className="mx-auto max-w-[1440px]">
      <PageHeader title="Agent activity" description="Everything OpsSentinel checked and every decision your team made, in order."
        actions={can("agent.control") && <Button onClick={() => run.mutate()} busy={run.isPending} icon={<RefreshCw className="size-4" aria-hidden />}>Run check now</Button>} />
      <div className="grid gap-6 xl:h-[calc(100dvh-232px)] xl:min-h-[420px] xl:grid-cols-[1fr_400px]">
        <Card className="flex h-[70dvh] min-h-[360px] flex-col overflow-hidden xl:h-full">
          <div className="flex shrink-0 flex-wrap items-center justify-between gap-3 border-b border-line px-4 py-3">
            <h2 className="text-[15px] font-semibold text-ink">Event stream</h2>
            <Tabs label="Filter" value={filter} onChange={setFilter} tabs={[{value: "", label: "All"}, {value: "rule", label: "Automatic checks"}, {value: "human", label: "Team"}, {value: "model", label: "AI assistant"}, {value: "system", label: "System"}]} />
          </div>
          {events.isLoading ? <LoadingRows rows={8} /> : events.error ? <ErrorState error={events.error} retry={events.refetch} /> : !events.data?.items.length ? <EmptyState icon={<Activity className="size-5" aria-hidden />} title="No activity yet" /> : (
            <ol className="min-h-0 flex-1 divide-y divide-line overflow-y-auto" aria-label="Event stream" tabIndex={0}>
              {events.data.items.map((e, i) => (
                <motion.li key={e.id} initial={{opacity: 0}} animate={{opacity: 1}} transition={{delay: Math.min(i, 12) * 0.02}} className="flex gap-3 px-4 py-3">
                  <ActorIcon type={e.actor_type} />
                  <div className="min-w-0 flex-1">
                    <p className="text-sm text-ink">{e.summary}</p>
                    <p className="mt-0.5 flex flex-wrap gap-x-2 text-xs text-faint"><span>{e.actor_type === "model" ? `AI assistant${e.actor ? ` · for ${e.actor}` : ""}` : e.actor ?? {rule: "Automatic check", system: "OpsSentinel", human: "Team member"}[e.actor_type]}</span><span>· {dateTime(e.occurred_at)}</span>
                      {typeof e.details.reason === "string" && e.details.reason && <span>· “{e.details.reason}”</span>}</p>
                  </div>
                </motion.li>
              ))}
            </ol>
          )}
        </Card>
        <div className="space-y-6 xl:min-h-0 xl:overflow-y-auto xl:pr-1">
          <Card className="p-4">
            <SectionTitle title="Controls" hint="Pause automatic work at any time. Changes are recorded with your reason." />
            {agent.data && <div className="space-y-3">
              <Control title="Monitoring" icon={<Activity className="size-4" aria-hidden />} paused={agent.data.monitoring_paused} disabled={!can("agent.control")}
                description="Deadline and issue checks" onToggle={() => setPending({key: "monitoring_paused", value: !agent.data!.monitoring_paused})} />
              <Control title="Outbound follow-ups" icon={<Send className="size-4" aria-hidden />} paused={agent.data.outbound_paused} disabled={!can("agent.control")}
                description="Approved vendor emails (test mode)" onToggle={() => setPending({key: "outbound_paused", value: !agent.data!.outbound_paused})} />
              {agent.data.reason && <p className="text-xs text-muted">Last change by {agent.data.updated_by ?? "system"} {relative(agent.data.updated_at)}: “{agent.data.reason}”</p>}
            </div>}
          </Card>
          <Card className="p-4">
            <SectionTitle title={<span className="flex items-center gap-2"><Cpu className="size-4 text-violet" aria-hidden /> AI assistant</span>} hint="What it did for your team in the last 30 days" />
            {agent.data && (agent.data.ai.available ? (
              agent.data.ai.tasks.length ? <ul className="space-y-2">{agent.data.ai.tasks.map((t) => (
                <li key={t.task} className="flex items-center justify-between text-sm"><span className="text-ink">{t.task}</span><span className="num text-muted">{t.count}×</span></li>))}</ul>
                : <p className="text-sm text-muted">Ready when you need it.</p>
            ) : <p className="text-sm text-muted">Unavailable right now.</p>)}
          </Card>
          <Card className="p-4">
            <SectionTitle title="Automatic checks" hint="Runs every minute. A quiet check means nothing changed." />
            <ul className="space-y-2">
              {agent.data?.runs.map((r) => (
                <li key={r.id} className="flex items-center justify-between gap-2 text-sm">
                  <span className="flex items-center gap-2"><StatusBadge state={r.status === "succeeded" ? "confirmed" : r.status === "failed" ? "blocked" : "due"} label={r.status === "succeeded" ? "Done" : r.status === "failed" ? "Failed" : "Running"} /><span className="text-xs text-muted">{relative(r.started_at)}</span></span>
                  <span className="num text-xs text-muted">{r.error ? "Didn't complete" : r.result.skipped ? "Paused" : `${r.result.opened ?? 0} new or updated · ${r.result.resolved ?? 0} resolved`}</span>
                </li>
              ))}
              {agent.data && !agent.data.runs.length && <li className="text-sm text-muted">No checks yet.</li>}
            </ul>
          </Card>
        </div>
      </div>
      <Modal open={Boolean(pending)} onOpenChange={(o) => !o && setPending(null)} title={`${pending?.value ? "Pause" : "Resume"} ${pending?.key === "monitoring_paused" ? "monitoring" : "outbound follow-ups"}`}
        description={pending?.key === "monitoring_paused" && pending.value ? "Deadlines won't be watched while paused." : undefined}>
        
        <Field label="Reason" className="mt-3"><textarea className="field min-h-20" required value={reason} onChange={(e) => setReason(e.target.value)} /></Field>
        <InlineError error={toggle.error} />
        <div className="mt-4 flex justify-end gap-2"><Button variant="ghost" onClick={() => setPending(null)}>Cancel</Button><Button variant="primary" disabled={!reason.trim()} busy={toggle.isPending} onClick={() => toggle.mutate()}>Confirm</Button></div>
      </Modal>
    </div>
  );
}
