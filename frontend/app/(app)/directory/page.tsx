"use client";
import {useMutation, useQueryClient} from "@tanstack/react-query";
import {Archive, Building2, Download, FileSpreadsheet, MapPin, Pencil, Plus, Search, ShieldCheck, Upload, Users, Wrench} from "lucide-react";
import {usePathname, useRouter, useSearchParams} from "next/navigation";
import {useState} from "react";
import {toast} from "sonner";
import {TimezonePicker} from "@/components/pickers";
import {Badge, Button, Card, EmptyState, ErrorState, Field, InlineError, LoadingRows, Modal, PageHeader, Tabs} from "@/components/ui";
import {api} from "@/lib/api";
import {plural} from "@/lib/format";
import {useRegistry} from "@/lib/registry";
import type {RegistryItem} from "@/lib/types";
import {useWorkspace, useWsQuery} from "@/lib/workspace";

type Kind = "sites" | "vendors" | "assets" | "contacts";
const EXTRA: Record<Kind, string[]> = {sites: ["timezone"], vendors: [], assets: ["site_id", "equipment_type", "serial"], contacts: ["vendor_id", "email"]};
const LABEL: Record<string, string> = {name: "Name", external_id: "Reference code", aliases: "Also known as (comma separated)", timezone: "Time zone", site_id: "Site",
  vendor_id: "Vendor", equipment_type: "Equipment type", serial: "Serial", email: "Email"};
const ICON = {sites: MapPin, vendors: Building2, assets: Wrench, contacts: Users};
type Perms = {manage: boolean; export: boolean; team: boolean; all_sites: boolean};
type Preview = {id: string; rows: {row: number; action: string; values: Record<string, unknown>}[]; errors: {row: number; message: string}[]};

function Editor({kind, item, onClose}: {kind: Kind; item: RegistryItem | "new"; onClose: () => void}) {
  const {ws, workspace} = useWorkspace();
  const client = useQueryClient();
  const sites = useRegistry("sites", kind === "assets");
  const vendors = useRegistry("vendors", kind === "contacts");
  const existing = item === "new" ? null : item;
  const [form, setForm] = useState<Record<string, string>>(() => {
    const base: Record<string, string> = {name: existing?.name ?? "", external_id: existing?.external_id ?? "", aliases: existing?.aliases.join(", ") ?? ""};
    EXTRA[kind].forEach((f) => base[f] = String((existing as Record<string, unknown> | null)?.[f] ?? (f === "timezone" ? Intl.DateTimeFormat().resolvedOptions().timeZone : "")));
    return base;
  });
  const save = useMutation({
    mutationFn: () => {
      const body = {...form, aliases: form.aliases.split(",").map((s) => s.trim()).filter(Boolean)};
      return existing ? api(ws(`${kind}/${existing.id}`), {method: "PATCH", body: {...body, version: existing.version}}) : api(ws(kind), {method: "POST", body});
    },
    onSuccess: () => { client.invalidateQueries({queryKey: [workspace.id]}); toast.success(existing ? "Saved." : "Created."); onClose(); },
  });
  const options = kind === "assets" ? sites.data : vendors.data;
  return (
    <Modal open onOpenChange={(o) => !o && onClose()} title={`${existing ? "Edit" : "Add"} ${kind.slice(0, -1)}`}>
      <form className="grid gap-3" onSubmit={(e) => { e.preventDefault(); save.mutate(); }}>
        {["name", "external_id", "aliases", ...EXTRA[kind]].map((f) => (
          <Field key={f} label={LABEL[f]} hint={f === "external_id" ? "e.g. HVAC-A01 — used to match service reports." : f === "email" && existing ? "Changing the email clears verification." : undefined}>
            {f === "site_id" || f === "vendor_id" ? (
              <select className="field" required value={form[f]} onChange={(e) => setForm({...form, [f]: e.target.value})}><option value="">Select…</option>{options?.map((o) => <option key={o.id} value={o.id}>{o.name}</option>)}</select>
            ) : f === "timezone" ? <TimezonePicker value={form[f]} onChange={(v) => setForm({...form, timezone: v})} />
            : <input className="field" required={!["external_id", "aliases", "serial"].includes(f)} type={f === "email" ? "email" : "text"} value={form[f]} onChange={(e) => setForm({...form, [f]: e.target.value})} />}
          </Field>
        ))}
        <InlineError error={save.error} />
        <div className="flex justify-end gap-2"><Button type="button" variant="ghost" onClick={onClose}>Cancel</Button><Button variant="primary" busy={save.isPending}>Save</Button></div>
      </form>
    </Modal>
  );
}

function ImportDialog({kind, onClose}: {kind: Kind; onClose: () => void}) {
  const {ws, workspace} = useWorkspace();
  const client = useQueryClient();
  const [preview, setPreview] = useState<Preview | null>(null);
  const run = useMutation({mutationFn: (form: FormData) => api<Preview>(ws("imports/preview"), {method: "POST", body: form}), onSuccess: setPreview});
  const commit = useMutation({
    mutationFn: () => api(ws(`imports/${preview!.id}/commit`), {method: "POST", body: {}, idempotencyKey: preview!.id}),
    onSuccess: () => { client.invalidateQueries({queryKey: [workspace.id]}); toast.success(`Imported ${plural(preview!.rows.length, "row")}.`); onClose(); },
  });
  return (
    <Modal open onOpenChange={(o) => !o && onClose()} title={`Import ${kind}`} description="Check the preview first. Nothing is saved until you confirm, and either every row is saved or none." wide>
      <form className="grid gap-3" onChange={() => setPreview(null)} onSubmit={(e) => { e.preventDefault(); const f = new FormData(e.currentTarget); f.set("kind", kind); run.mutate(f); }}>
        <a className="text-sm font-medium text-accent" href={`/api/v1/${ws(`${kind}/template.csv`)}`}>Download a template to fill in</a>
        <Field label="Excel or CSV file"><input name="file" type="file" accept=".csv,.xlsx" required className="field" /></Field>
        <div className="grid gap-3 sm:grid-cols-3">
          <Field label="If a record already exists"><select name="duplicates" className="field"><option value="create">Show it as a problem</option><option value="skip">Skip it</option><option value="update">Update it</option></select></Field>
          <Field label="Separator (CSV only)"><select name="delimiter" className="field"><option value=",">Comma</option><option value=";">Semicolon</option><option value={"\t"}>Tab</option></select></Field>
          <Field label="Sheet name (Excel only)"><input name="sheet" className="field" placeholder="First sheet" /></Field>
        </div>
        <p className="rounded-lg bg-surface-2 px-3 py-2 text-xs text-muted">Columns are matched by name. {kind === "assets" ? "In the Site column, enter the site name (e.g. Tower A)." : kind === "contacts" ? "In the Vendor column, enter the vendor name." : ""}</p>
        <InlineError error={run.error} />
        <Button busy={run.isPending} icon={<FileSpreadsheet className="size-4" aria-hidden />} className="justify-self-start">Preview</Button>
      </form>
      {preview && (
        <div className="mt-4 space-y-3">
          <div className="flex gap-2"><Badge tone="success">{preview.rows.length} ready</Badge><Badge tone={preview.errors.length ? "danger" : "neutral"}>{preview.errors.length} to fix</Badge></div>
          {preview.errors.length > 0 && <ul className="max-h-40 overflow-y-auto rounded-lg bg-danger-soft p-3 text-sm text-danger">{preview.errors.map((e) => <li key={e.row}>Row {e.row}: {e.message}</li>)}</ul>}
          <ul className="max-h-48 overflow-y-auto rounded-lg border border-line text-sm">{preview.rows.map((r) => <li key={r.row} className="flex justify-between border-b border-line px-3 py-1.5 last:border-0"><span>Row {r.row} · {String(r.values.name ?? r.values.external_id)}</span><Badge>{{create: "New", update: "Update", skip: "Skip"}[r.action] ?? r.action}</Badge></li>)}</ul>
          <InlineError error={commit.error} />
          <Button variant="primary" disabled={preview.errors.length > 0} busy={commit.isPending} onClick={() => commit.mutate()}>Save {plural(preview.rows.length, "row")}</Button>
        </div>
      )}
    </Modal>
  );
}

export default function DirectoryPage() {
  const params = useSearchParams();
  const router = useRouter();
  const pathname = usePathname();
  const {ws, workspace} = useWorkspace();
  const client = useQueryClient();
  const kind = (params.get("tab") as Kind) || "assets";
  const [query, setQuery] = useState(params.get("q") ?? "");
  const [editing, setEditing] = useState<RegistryItem | "new" | null>(null);
  const [importing, setImporting] = useState(false);
  const [archived, setArchived] = useState(false);
  const perms = useWsQuery<Perms>("permissions");
  const sites = useRegistry("sites");
  const vendors = useRegistry("vendors", perms.data?.all_sites);
  const list = useWsQuery<{items: RegistryItem[]; next_cursor: string | null}>(`${kind}?limit=100${archived ? "&archived=1" : ""}${query ? `&q=${encodeURIComponent(query)}` : ""}`);
  const archive = useMutation({
    mutationFn: (item: RegistryItem) => api(ws(`${kind}/${item.id}/archive`), {method: "POST", body: {version: item.version}}),
    onSuccess: () => { client.invalidateQueries({queryKey: [workspace.id]}); toast.success("Archived. History is retained."); },
    onError: (e) => toast.error((e as Error).message),
  });
  const verify = useMutation({
    mutationFn: (item: RegistryItem) => api(ws(`contacts/${item.id}/verify`), {method: "POST", body: {version: item.version, method: "phone_callback"}}),
    onSuccess: () => { client.invalidateQueries({queryKey: [workspace.id]}); toast.success("Contact verified by phone callback."); },
    onError: (e) => toast.error((e as Error).message),
  });
  const name = (list: RegistryItem[] | undefined, id?: string) => list?.find((x) => x.id === id)?.name ?? "—";
  const Icon = ICON[kind];
  const canManage = perms.data?.manage;
  return (
    <div className="mx-auto max-w-[1440px]">
      <PageHeader title="Assets & vendors" description="Your sites, equipment and vendors. Archived records keep their history."
        actions={<>{perms.data?.export && <a href={`/api/v1/${ws(`${kind}/export.csv`)}`}><Button icon={<Download className="size-4" aria-hidden />}>Export</Button></a>}
          {canManage && <Button onClick={() => setImporting(true)} icon={<Upload className="size-4" aria-hidden />}>Import</Button>}
          {canManage && <Button variant="primary" onClick={() => setEditing("new")} icon={<Plus className="size-4" aria-hidden />}>Add {kind.slice(0, -1)}</Button>}</>} />
      <div className="mb-4 flex flex-wrap items-center gap-3">
        <Tabs label="Registry" value={kind} onChange={(v) => { const n = new URLSearchParams(params.toString()); n.set("tab", v); n.delete("q"); setQuery(""); router.replace(`${pathname}?${n}`); }}
          tabs={(["assets", "sites", "vendors", "contacts"] as Kind[]).filter((k) => perms.data?.all_sites || k === "assets" || k === "sites").map((k) => ({value: k, label: k[0].toUpperCase() + k.slice(1)}))} />
        <div className="flex h-9 min-w-[220px] flex-1 items-center gap-2 rounded-lg border border-line bg-surface px-3 sm:max-w-xs">
          <Search className="size-4 text-faint" aria-hidden /><input value={query} onChange={(e) => setQuery(e.target.value)} placeholder={`Search ${kind}`} aria-label={`Search ${kind}`} className="flex-1 bg-transparent text-sm outline-none placeholder:text-faint" />
        </div>
        <label className="flex items-center gap-2 text-sm text-muted"><input type="checkbox" checked={archived} onChange={(e) => setArchived(e.target.checked)} /> Include archived</label>
      </div>
      <Card className="overflow-hidden">
        {list.isLoading ? <LoadingRows /> : list.error ? <ErrorState error={list.error} retry={list.refetch} /> : !list.data?.items.length ? (
          <EmptyState icon={<Icon className="size-5" aria-hidden />} title={query ? "No matches" : `No ${kind} yet`} action={canManage && !query && <Button variant="primary" onClick={() => setEditing("new")}>Add {kind.slice(0, -1)}</Button>}>{!query && "Add records one by one or import a spreadsheet."}</EmptyState>
        ) : (
          <div className="overflow-x-auto" role="region" aria-label={`${kind} table`} tabIndex={0}>
            <table className="w-full min-w-[720px] text-sm">
              <thead className="text-left text-xs text-muted"><tr className="border-b border-line"><th className="px-4 py-2.5 font-medium">Name</th><th className="px-3 py-2.5 font-medium">Reference code</th>
                <th className="px-3 py-2.5 font-medium">{kind === "assets" ? "Site · type" : kind === "contacts" ? "Vendor · email" : kind === "sites" ? "Time zone" : "Aliases"}</th><th className="px-3 py-2.5 font-medium">Status</th><th className="px-4 py-2.5" /></tr></thead>
              <tbody className="divide-y divide-line">
                {list.data.items.map((r) => (
                  <tr key={r.id} className="hover:bg-surface-2/60">
                    <td className="px-4 py-2.5 font-medium text-ink">{r.name}{r.aliases.length > 0 && kind !== "vendors" && <span className="block text-xs font-normal text-muted">aka {r.aliases.join(", ")}</span>}</td>
                    <td className="px-3 py-2.5 font-mono text-xs">{r.external_id || <span className="text-faint">—</span>}</td>
                    <td className="px-3 py-2.5 text-muted">{kind === "assets" ? `${name(sites.data, r.site_id)} · ${r.equipment_type}` : kind === "contacts" ? `${name(vendors.data, r.vendor_id)} · ${r.email}` : kind === "sites" ? r.timezone : r.aliases.join(", ") || "—"}</td>
                    <td className="px-3 py-2.5">{r.archived_at ? <Badge>Archived</Badge> : kind === "contacts" ? (r.verified_at ? <Badge tone="success" icon={<ShieldCheck className="size-3" aria-hidden />}>Verified</Badge> : <Badge tone="warning">Unverified</Badge>) : <Badge tone="success">Active</Badge>}</td>
                    <td className="px-4 py-2.5 text-right">{canManage && !r.archived_at && <div className="flex justify-end gap-1">
                      {kind === "contacts" && !r.verified_at && <Button size="sm" variant="ghost" busy={verify.isPending} onClick={() => verify.mutate(r)}>Verify</Button>}
                      <Button size="sm" variant="ghost" aria-label={`Edit ${r.name}`} onClick={() => setEditing(r)}><Pencil className="size-3.5" aria-hidden /></Button>
                      <Button size="sm" variant="ghost" aria-label={`Archive ${r.name}`} onClick={() => confirm(`Archive ${r.name}? History is retained.`) && archive.mutate(r)}><Archive className="size-3.5" aria-hidden /></Button>
                    </div>}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>
      {editing && <Editor kind={kind} item={editing} onClose={() => setEditing(null)} />}
      {importing && <ImportDialog kind={kind} onClose={() => setImporting(false)} />}
    </div>
  );
}
