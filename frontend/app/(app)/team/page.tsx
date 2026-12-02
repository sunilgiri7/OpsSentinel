"use client";
import {useMutation, useQueryClient} from "@tanstack/react-query";
import {Check, Copy, KeyRound, MapPin, Pencil, ShieldCheck, UserMinus, UserPlus, Users} from "lucide-react";
import {useState} from "react";
import {toast} from "sonner";
import {Badge, Button, Card, EmptyState, ErrorState, Field, InlineError, LoadingRows, Modal, PageHeader, cx} from "@/components/ui";
import {api} from "@/lib/api";
import {relative} from "@/lib/format";
import {useRegistry} from "@/lib/registry";
import type {Person} from "@/lib/types";
import {useWorkspace, useWsQuery} from "@/lib/workspace";

const ROLES: {value: string; label: string; description: string}[] = [
  {value: "owner", label: "Owner", description: "Everything, including managing owners"},
  {value: "admin", label: "Administrator", description: "Team, settings, sites, vendors and equipment"},
  {value: "fm", label: "Facilities manager", description: "Contracts, issues and vendor follow-ups"},
  {value: "verifier", label: "Site verifier", description: "Confirms service on site"},
  {value: "finance", label: "Finance reviewer", description: "Invoice decisions and credits"},
  {value: "auditor", label: "Auditor", description: "Read-only, with exports"},
  {value: "viewer", label: "Viewer", description: "Read-only"},
];
const roleLabel = (r: string) => ROLES.find((x) => x.value === r)?.label ?? r;
type TeamData = {people: Person[]; you: number; you_are_owner: boolean};

function TemporaryPassword({username, password, onClose}: {username: string; password: string; onClose: () => void}) {
  const [copied, setCopied] = useState(false);
  const text = `Sign in at ${typeof window !== "undefined" ? window.location.origin : ""}/login\nUsername: ${username}\nTemporary password: ${password}`;
  return (
    <Modal open onOpenChange={(o) => !o && onClose()} title="Share these sign-in details" description="Shown only once. They'll be asked to choose their own password when they first sign in.">
      <div className="space-y-2 rounded-xl border border-line bg-surface-2 p-4 text-sm">
        <div><span className="text-muted">Username</span><div className="font-medium text-ink">{username}</div></div>
        <div><span className="text-muted">Temporary password</span><div className="font-mono text-base font-semibold tracking-wide text-ink">{password}</div></div>
      </div>
      <div className="mt-4 flex justify-end gap-2">
        <Button icon={copied ? <Check className="size-4" aria-hidden /> : <Copy className="size-4" aria-hidden />}
          onClick={() => { navigator.clipboard?.writeText(text); setCopied(true); }}>{copied ? "Copied" : "Copy details"}</Button>
        <Button variant="primary" onClick={onClose}>Done</Button>
      </div>
    </Modal>
  );
}

function AccessForm({initial, isOwner, onSubmit, busy, error, submitLabel, withIdentity, lockOwner}: {
  initial: {name: string; email: string; roles: string[]; all_sites: boolean; site_ids: string[]}; isOwner: boolean; busy: boolean; error: unknown;
  onSubmit: (v: {name: string; email: string; roles: string[]; all_sites: boolean; site_ids: string[]}) => void; submitLabel: string;
  withIdentity: "new" | "edit" | "none"; lockOwner?: boolean;
}) {
  const sites = useRegistry("sites");
  const [form, setForm] = useState(initial);
  const toggleRole = (role: string) => setForm((f) => ({...f, roles: f.roles.includes(role) ? f.roles.filter((r) => r !== role) : [...f.roles, role]}));
  const ownerSelected = form.roles.includes("owner");
  return (
    <form className="grid gap-4" onSubmit={(e) => { e.preventDefault(); onSubmit(form); }}>
      {withIdentity !== "none" && <div className="grid gap-3 sm:grid-cols-2">
        <Field label="Full name"><input className="field" required value={form.name} onChange={(e) => setForm({...form, name: e.target.value})} placeholder="e.g. Priya Sharma" /></Field>
        <Field label="Work email" hint={withIdentity === "new" ? "This becomes their username." : undefined}>
          <input className="field" type="email" required disabled={withIdentity === "edit"} value={form.email} onChange={(e) => setForm({...form, email: e.target.value})} placeholder="name@company.com" />
        </Field>
      </div>}
      <fieldset>
        <legend className="mb-2 text-[13px] font-medium text-ink">Roles <span className="font-normal text-muted">— choose one or more</span></legend>
        <div className="grid gap-2 sm:grid-cols-2">
          {ROLES.filter((r) => r.value !== "owner" || isOwner).map((r) => {
            const on = form.roles.includes(r.value);
            return (
              <label key={r.value} className={cx("flex cursor-pointer items-start gap-3 rounded-xl border px-3 py-2.5", on ? "border-accent bg-accent-soft/40" : "border-line hover:border-line-strong",
                lockOwner && r.value === "owner" && "opacity-60")}>
                <input type="checkbox" className="mt-0.5" checked={on} disabled={lockOwner && r.value === "owner"} onChange={() => toggleRole(r.value)} />
                <span><span className="block text-sm font-medium text-ink">{r.label}</span><span className="text-xs text-muted">{r.description}</span></span>
              </label>
            );
          })}
        </div>
      </fieldset>
      <fieldset>
        <legend className="mb-2 text-[13px] font-medium text-ink">Site access</legend>
        <div className="flex flex-wrap gap-2">
          <button type="button" aria-pressed={form.all_sites || ownerSelected} onClick={() => setForm({...form, all_sites: true, site_ids: []})}
            className={cx("rounded-lg border px-3 py-1.5 text-sm", form.all_sites || ownerSelected ? "border-accent bg-accent-soft/50 font-medium text-ink" : "border-line text-muted")}>All sites</button>
          <button type="button" disabled={ownerSelected} aria-pressed={!form.all_sites && !ownerSelected} onClick={() => setForm({...form, all_sites: false})}
            className={cx("rounded-lg border px-3 py-1.5 text-sm disabled:opacity-50", !form.all_sites && !ownerSelected ? "border-accent bg-accent-soft/50 font-medium text-ink" : "border-line text-muted")}>Selected sites only</button>
        </div>
        {!form.all_sites && !ownerSelected && (
          <div className="mt-3 grid gap-1.5 rounded-xl border border-line p-3 sm:grid-cols-2">
            {sites.data?.length ? sites.data.map((s) => (
              <label key={s.id} className="flex items-center gap-2 text-sm">
                <input type="checkbox" checked={form.site_ids.includes(s.id)} onChange={() => setForm({...form, site_ids: form.site_ids.includes(s.id) ? form.site_ids.filter((x) => x !== s.id) : [...form.site_ids, s.id]})} />{s.name}
              </label>)) : <p className="text-sm text-muted">Add sites first in Assets & vendors.</p>}
          </div>
        )}
      </fieldset>
      <InlineError error={error} />
      <Button variant="primary" busy={busy} disabled={!form.roles.length} className="justify-self-start">{submitLabel}</Button>
    </form>
  );
}

export default function TeamPage() {
  const {ws, workspace, capabilities} = useWorkspace();
  const client = useQueryClient();
  const {data, error, isLoading, refetch} = useWsQuery<TeamData>("people");
  const [adding, setAdding] = useState(false);
  const [editing, setEditing] = useState<Person | null>(null);
  const [credentials, setCredentials] = useState<{username: string; password: string} | null>(null);
  const [filter, setFilter] = useState("");
  const update = (people: Person[]) => client.setQueryData([workspace.id, "people"], (old: TeamData | undefined) => old ? {...old, people} : old);
  const add = useMutation({
    mutationFn: (v: object) => api<{people: Person[]; username: string; temporary_password: string | null; existing_account: boolean}>(ws("people"), {method: "POST", body: v}),
    onSuccess: (r) => {
      update(r.people); setAdding(false);
      if (r.temporary_password) setCredentials({username: r.username, password: r.temporary_password});
      else toast.success("Added. They already have an OpsSentinel login and can sign in with their existing password.");
    },
  });
  const save = useMutation({
    mutationFn: ({id, v}: {id: number; v: object}) => api<{people: Person[]}>(ws(`people/${id}/access`), {method: "POST", body: v}),
    onSuccess: (r) => { update(r.people); setEditing(null); toast.success("Access updated. It applies immediately."); },
  });
  const remove = useMutation({
    mutationFn: (id: number) => api<{people: Person[]}>(ws(`people/${id}/remove`), {method: "POST", body: {}}),
    onSuccess: (r) => { update(r.people); toast.success("Removed. Their access ended immediately."); },
    onError: (e) => toast.error((e as Error).message),
  });
  const reset = useMutation({
    mutationFn: (id: number) => api<{username: string; temporary_password: string}>(ws(`people/${id}/reset-password`), {method: "POST", body: {}}),
    onSuccess: (r) => setCredentials({username: r.username, password: r.temporary_password}),
    onError: (e) => toast.error((e as Error).message),
  });
  if (capabilities["team.manage"] !== "all") {
    return <EmptyState icon={<ShieldCheck className="size-5" aria-hidden />} title="Only owners and administrators can manage the team" />;
  }
  const list = (data?.people ?? []).filter((p) => !filter || `${p.name} ${p.email}`.toLowerCase().includes(filter.toLowerCase()));
  const active = data?.people.filter((p) => p.active).length ?? 0;
  return (
    <div className="mx-auto max-w-[1440px]">
      <PageHeader title="Team" description="Add the people in your organisation and choose what each of them can do."
        actions={<Button variant="primary" onClick={() => { add.reset(); setAdding(true); }} icon={<UserPlus className="size-4" aria-hidden />}>Add person</Button>} />
      <Card className="overflow-hidden">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-line px-4 py-3">
          <div className="text-sm text-muted"><b className="text-ink">{active}</b> active {active === 1 ? "person" : "people"}</div>
          <input value={filter} onChange={(e) => setFilter(e.target.value)} placeholder="Search by name or email" aria-label="Search people" className="field h-9 max-w-xs" />
        </div>
        {isLoading ? <LoadingRows /> : error ? <ErrorState error={error} retry={refetch} /> : !list.length ? (
          <EmptyState icon={<Users className="size-5" aria-hidden />} title={filter ? "No one matches" : "Just you so far"}>{!filter && "Add your facilities, finance and site teams."}</EmptyState>
        ) : (
          <div className="overflow-x-auto" role="region" aria-label="People" tabIndex={0}>
            <table className="w-full min-w-[820px] text-sm">
              <thead className="text-left text-xs text-muted"><tr className="border-b border-line">
                <th className="px-4 py-2.5 font-medium">Person</th><th className="px-3 py-2.5 font-medium">Roles</th><th className="px-3 py-2.5 font-medium">Sites</th>
                <th className="px-3 py-2.5 font-medium">Last sign-in</th><th className="px-4 py-2.5" /></tr></thead>
              <tbody className="divide-y divide-line">
                {list.map((p) => {
                  const you = p.user_id === data!.you;
                  const ownerRow = p.roles.includes("owner");
                  const canEdit = p.active && (data!.you_are_owner || (!ownerRow && !you));
                  return (
                    <tr key={p.user_id} className={cx(!p.active && "opacity-60")}>
                      <td className="px-4 py-3">
                        <div className="flex items-center gap-3">
                          <span className="flex size-9 shrink-0 items-center justify-center rounded-full bg-accent-soft text-sm font-semibold uppercase text-accent">{p.name[0]}</span>
                          <div className="min-w-0"><div className="truncate font-medium text-ink">{p.name}{you && <span className="ml-1.5 text-xs font-normal text-muted">(you)</span>}</div>
                            <div className="truncate text-xs text-muted">{p.email || p.username}</div></div>
                        </div>
                      </td>
                      <td className="px-3 py-3"><div className="flex flex-wrap gap-1">{p.active ? p.roles.map((r) => <Badge key={r} tone={r === "owner" ? "violet" : r === "admin" ? "info" : "neutral"}>{roleLabel(r)}</Badge>) : <Badge>Removed</Badge>}</div></td>
                      <td className="px-3 py-3 text-muted">{p.all_sites ? "All sites" : p.sites.length ? <span className="flex items-center gap-1 whitespace-nowrap"><MapPin className="size-3.5" aria-hidden />{p.sites.map((s) => s.name).join(", ")}</span> : "—"}</td>
                      <td className="px-3 py-3 text-muted">{p.must_change_password ? <Badge tone="warning">Hasn&apos;t signed in yet</Badge> : p.last_login ? relative(p.last_login) : "Never"}</td>
                      <td className="px-4 py-3">
                        <div className="flex justify-end gap-1">
                          {canEdit && <Button size="sm" variant="ghost" icon={<Pencil className="size-3.5" aria-hidden />} onClick={() => { save.reset(); setEditing(p); }}>{p.active ? "Edit access" : "Restore"}</Button>}
                          {!p.active && (data!.you_are_owner || !ownerRow) && <Button size="sm" variant="ghost" onClick={() => { save.reset(); setEditing(p); }}>Restore access</Button>}
                          {p.active && !you && p.can_reset_password && (data!.you_are_owner || !ownerRow) &&
                            <Button size="sm" variant="ghost" icon={<KeyRound className="size-3.5" aria-hidden />} busy={reset.isPending && reset.variables === p.user_id}
                              onClick={() => confirm(`Create a new temporary password for ${p.name}? Their current password will stop working.`) && reset.mutate(p.user_id)}>Reset password</Button>}
                          {p.active && !you && (data!.you_are_owner || !ownerRow) &&
                            <Button size="sm" variant="ghost" icon={<UserMinus className="size-3.5" aria-hidden />}
                              onClick={() => confirm(`Remove ${p.name}? Their access ends immediately; their history is kept.`) && remove.mutate(p.user_id)}>Remove</Button>}
                        </div>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </Card>

      {adding && <Modal open onOpenChange={(o) => !o && setAdding(false)} title="Add a person" description="They'll get a temporary password to sign in and choose their own." wide>
        <AccessForm withIdentity="new" isOwner={data?.you_are_owner ?? false} busy={add.isPending} error={add.error} submitLabel="Add person"
          initial={{name: "", email: "", roles: ["fm"], all_sites: true, site_ids: []}} onSubmit={(v) => add.mutate(v)} />
      </Modal>}
      {editing && <Modal open onOpenChange={(o) => !o && setEditing(null)} title={`${editing.active ? "Edit access" : "Restore access"} — ${editing.name}`} wide>
        <AccessForm withIdentity={editing.can_reset_password ? "edit" : "none"} isOwner={data?.you_are_owner ?? false} busy={save.isPending} error={save.error}
          submitLabel={editing.active ? "Save access" : "Restore access"} lockOwner={!data?.you_are_owner}
          initial={{name: editing.name, email: editing.email, roles: editing.active ? editing.roles : ["viewer"], all_sites: editing.all_sites || !editing.sites.length, site_ids: editing.sites.map((s) => s.id)}}
          onSubmit={(v) => save.mutate({id: editing.user_id, v: {roles: v.roles, all_sites: v.all_sites, site_ids: v.site_ids, ...(editing.can_reset_password ? {name: v.name} : {})}})} />
      </Modal>}
      {credentials && <TemporaryPassword username={credentials.username} password={credentials.password} onClose={() => setCredentials(null)} />}
    </div>
  );
}
