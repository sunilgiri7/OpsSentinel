"use client";
import {useMutation, useQueryClient} from "@tanstack/react-query";
import {ArrowRight, Building2} from "lucide-react";
import {useRouter, useSearchParams} from "next/navigation";
import {Suspense, useEffect, useState} from "react";
import {CurrencyPicker, TimezonePicker} from "@/components/pickers";
import {Brand} from "@/components/shell";
import {Button, Card, Field, InlineError} from "@/components/ui";
import {api} from "@/lib/api";
import {useSession, useSwitchWorkspace, useWorkspaces} from "@/lib/workspace";

function Setup() {
  const router = useRouter();
  const params = useSearchParams();
  const client = useQueryClient();
  const session = useSession();
  const workspaces = useWorkspaces(Boolean(session.data?.authenticated));
  const switcher = useSwitchWorkspace();
  const [form, setForm] = useState({name: "", currency: "INR", timezone: "Asia/Kolkata"});
  useEffect(() => {
    if (session.data && !session.data.authenticated) router.replace("/login");
    setForm((f) => ({...f, timezone: Intl.DateTimeFormat().resolvedOptions().timeZone || f.timezone}));
  }, [session.data, router]);
  const create = useMutation({
    mutationFn: () => api("workspaces", {method: "POST", body: form}),
    onSuccess: async () => {
      await client.invalidateQueries();
      router.replace("/overview");
    },
  });
  const existing = workspaces.data?.items ?? [];
  return (
    <div className="w-full max-w-md">
      <div className="mb-8"><Brand /></div>
      {existing.length > 0 && !params.get("new") && (
        <Card className="mb-6 p-2">
          <div className="px-3 py-2 text-xs font-medium text-muted">Choose a workspace</div>
          {existing.map((w) => (
            <button key={w.id} onClick={() => switcher.mutate(w.id, {onSuccess: () => router.replace("/overview")})}
              className="flex w-full items-center gap-3 rounded-lg px-3 py-2.5 text-left text-sm hover:bg-surface-2">
              <span className="flex size-7 items-center justify-center rounded-lg bg-accent-soft text-xs font-bold text-accent">{w.name[0]}</span>
              <span className="flex-1 font-medium text-ink">{w.name}</span>
              <ArrowRight className="size-4 text-faint" aria-hidden />
            </button>
          ))}
        </Card>
      )}
      <h1 className="flex items-center gap-2 text-xl font-semibold text-ink"><Building2 className="size-5 text-accent" aria-hidden /> Create a workspace</h1>
      <p className="mb-5 mt-1 text-sm text-muted">One workspace per buyer organisation. You become its owner.</p>
      <form className="grid gap-4" onSubmit={(e) => {
        e.preventDefault();
        create.mutate();
      }}>
        <Field label="Organisation name"><input className="field" required value={form.name} onChange={(e) => setForm({...form, name: e.target.value})} placeholder="e.g. Harbor Facilities" /></Field>
        <div className="grid grid-cols-2 gap-3">
          <Field label="Currency"><CurrencyPicker value={form.currency} onChange={(currency) => setForm({...form, currency})} /></Field>
          <Field label="Time zone"><TimezonePicker value={form.timezone} onChange={(timezone) => setForm({...form, timezone})} /></Field>
        </div>
        <InlineError error={create.error} />
        <Button variant="primary" busy={create.isPending} icon={<ArrowRight className="size-4" aria-hidden />}>Create workspace</Button>
      </form>
    </div>
  );
}

export default function SetupPage() {
  return <main className="ambient flex min-h-dvh items-center justify-center p-6"><Suspense fallback={null}><Setup /></Suspense></main>;
}
