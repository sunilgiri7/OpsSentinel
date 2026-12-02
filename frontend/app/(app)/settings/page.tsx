"use client";
import {useMutation, useQueryClient} from "@tanstack/react-query";
import {CheckCircle2, Copy, Link2, Lock, ShieldCheck, Sparkles, UserPlus, Users} from "lucide-react";
import {usePathname, useRouter, useSearchParams} from "next/navigation";
import {useEffect, useState} from "react";
import {toast} from "sonner";
import {CurrencyPicker, LanguagePicker, TimezonePicker} from "@/components/pickers";
import {Badge, Button, Card, ErrorState, Field, InlineError, LoadingRows, PageHeader, SectionTitle, Tabs, cx} from "@/components/ui";
import {api} from "@/lib/api";
import {relative} from "@/lib/format";
import {useRegistry} from "@/lib/registry";
import type {AIStatus} from "@/lib/types";
import {useWorkspace, useWsQuery} from "@/lib/workspace";

type Tab = "general" | "security";
type Defaults = {timezone: string; locale: string; currency: string; working_calendar: {weekdays?: number[]}; notification_policy: {weekly_digest?: boolean; quiet_hours?: {start: string; end: string}}};
type Member = {id: string; role: string; all_sites: boolean; active: boolean; user__username: string};
const ROLES: [string, string, string][] = [
  ["owner", "Owner", "Full control, including team and billing"], ["admin", "Administrator", "Settings, registry and integrations"],
  ["fm", "Facilities manager", "Contracts, issues and vendor follow-ups"], ["verifier", "Site verifier", "Confirms service on site"],
  ["finance", "Finance reviewer", "Invoice decisions and credits"], ["viewer", "Viewer", "Read-only"], ["auditor", "Auditor", "Read-only with exports"],
];

function General() {
  const {ws, workspace, can} = useWorkspace();
  const client = useQueryClient();
  const {data, error, isLoading, refetch} = useWsQuery<Defaults>("settings");
  const [form, setForm] = useState<Defaults | null>(null);
  useEffect(() => { if (data) setForm(data); }, [data]);
  const save = useMutation({
    mutationFn: () => api<Defaults>(ws("settings"), {method: "POST", body: form!}),
    onSuccess: (d) => { client.setQueryData([workspace.id, "settings"], d); toast.success("Settings saved."); },
  });
  if (isLoading || !form) return <LoadingRows />;
  if (error) return <ErrorState error={error} retry={refetch} />;
  const editable = can("agent.control");
  const days = form.working_calendar.weekdays ?? [];
  return (
    <form className="grid max-w-2xl gap-5" onSubmit={(e) => { e.preventDefault(); save.mutate(); }}>
      <Card className="grid gap-4 p-5 sm:grid-cols-3">
        <Field label="Currency" hint="Used for new contracts"><CurrencyPicker disabled={!editable} value={form.currency} onChange={(currency) => setForm({...form, currency})} /></Field>
        <Field label="Time zone" hint="Used for deadlines"><TimezonePicker disabled={!editable} value={form.timezone} onChange={(timezone) => setForm({...form, timezone})} /></Field>
        <Field label="Language & format" hint="Dates and numbers"><LanguagePicker disabled={!editable} value={form.locale} onChange={(locale) => setForm({...form, locale})} /></Field>
      </Card>
      <Card className="p-5">
        <div className="mb-3 text-[13px] font-medium text-ink">Working days</div>
        <div className="flex flex-wrap gap-2">{["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"].map((d, i) => {
          const on = days.includes(i + 1);
          return <button type="button" key={d} disabled={!editable} aria-pressed={on}
            onClick={() => setForm({...form, working_calendar: {...form.working_calendar, weekdays: on ? days.filter((x) => x !== i + 1) : [...days, i + 1].sort()}})}
            className={cx("h-9 w-14 rounded-lg border text-sm font-medium transition-colors", on ? "border-accent bg-accent-soft text-accent" : "border-line text-muted hover:border-line-strong")}>{d}</button>;
        })}</div>
      </Card>
      <Card className="grid gap-4 p-5 sm:grid-cols-2">
        <label className="flex items-center gap-2 text-sm sm:col-span-2"><input type="checkbox" disabled={!editable} checked={Boolean(form.notification_policy.weekly_digest)} onChange={(e) => setForm({...form, notification_policy: {...form.notification_policy, weekly_digest: e.target.checked}})} /> Send me a weekly summary</label>
        <Field label="Do not disturb from"><input type="time" className="field" disabled={!editable} value={form.notification_policy.quiet_hours?.start ?? ""} onChange={(e) => setForm({...form, notification_policy: {...form.notification_policy, quiet_hours: {start: e.target.value, end: form.notification_policy.quiet_hours?.end ?? "07:00"}}})} /></Field>
        <Field label="Until"><input type="time" className="field" disabled={!editable} value={form.notification_policy.quiet_hours?.end ?? ""} onChange={(e) => setForm({...form, notification_policy: {...form.notification_policy, quiet_hours: {start: form.notification_policy.quiet_hours?.start ?? "21:00", end: e.target.value}}})} /></Field>
      </Card>
      <p className="text-xs text-muted">Changing these never alters contracts you have already approved.</p>
      <InlineError error={save.error} />
      {editable && <Button variant="primary" busy={save.isPending} className="justify-self-start">Save settings</Button>}
    </form>
  );
}

function Security() {
  const items = [
    ["Your data stays separate", "People only see records their role and sites allow."],
    ["Approved contracts are locked", "Changes go through an amendment."],
    ["Complete history", "Every decision is recorded and can't be edited."],
    ["Nothing sent without approval", "Vendor emails need approval of the exact text."],
    ["Private documents", "Only people with access can download files."],
    ["No payment access", "OpsSentinel can't hold, release or change payments."],
    ["AI that assists, not decides", "AI only suggests. Your documents never train AI models."],
  ];
  return (
    <div className="grid gap-3 md:grid-cols-2">
      {items.map(([t, d]) => <Card key={t} className="flex gap-3 p-4"><ShieldCheck className="mt-0.5 size-5 shrink-0 text-accent" aria-hidden /><div><div className="text-sm font-semibold text-ink">{t}</div><p className="text-sm text-muted">{d}</p></div></Card>)}
    </div>
  );
}

export default function SettingsPage() {
  const params = useSearchParams();
  const router = useRouter();
  const pathname = usePathname();
  const tab = (params.get("tab") as Tab) === "security" ? "security" : "general";
  return (
    <div className="mx-auto max-w-[1440px]">
      <PageHeader title="Settings" description="Workspace preferences, privacy and security." />
      <div className="mb-5"><Tabs label="Settings sections" value={tab} onChange={(v) => router.replace(`${pathname}?tab=${v}`)} tabs={[
        {value: "general", label: "General"}, {value: "security", label: "Privacy & security"}]} /></div>
      {tab === "general" ? <General /> : <Security />}
    </div>
  );
}
