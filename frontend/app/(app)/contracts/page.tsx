"use client";
import {useMutation, useQueryClient} from "@tanstack/react-query";
import {FilePlus2, FileText, Search, Sparkles, Upload} from "lucide-react";
import Link from "next/link";
import {useRouter, useSearchParams} from "next/navigation";
import {useEffect, useState} from "react";
import {Badge, Button, Card, EmptyState, ErrorState, Field, InlineError, LoadingRows, Meter, Modal, PageHeader, StatusBadge} from "@/components/ui";
import {api} from "@/lib/api";
import {date, money, pct, plural} from "@/lib/format";
import {uploadDocument, useRegistry} from "@/lib/registry";
import type {AIStatus, Contract, Page} from "@/lib/types";
import {useWorkspace, useWsQuery} from "@/lib/workspace";

function NewContract({open, setOpen}: {open: boolean; setOpen: (v: boolean) => void}) {
  const {ws, workspace} = useWorkspace();
  const router = useRouter();
  const client = useQueryClient();
  const vendors = useRegistry("vendors", open);
  const ai = useWsQuery<AIStatus>(open ? "ai" : null);
  const [form, setForm] = useState({vendor_id: "", reference: "", title: ""});
  const [files, setFiles] = useState<File[]>([]);
  const [stage, setStage] = useState("");
  const create = useMutation({
    mutationFn: async () => {
      const ids: string[] = [];
      for (const [i, file] of files.entries()) {
        setStage(`Uploading and parsing ${i + 1} of ${files.length}…`);
        const doc = await uploadDocument(ws, file, i === 0 ? "contract" : "annexure");
        ids.push(doc.id);
      }
      setStage("Creating draft…");
      const contract = await api<Contract>(ws("contracts"), {method: "POST", body: {...form, document_ids: ids}});
      if (ids.length) {
        setStage("Reading the contract…");
        await api(ws(`contracts/${contract.id}/extract`), {method: "POST", body: {}});
      }
      return contract;
    },
    onSuccess: (c) => {
      client.invalidateQueries({queryKey: [workspace.id]});
      setOpen(false);
      router.push(`/contracts/${c.id}`);
    },
    onSettled: () => setStage(""),
  });
  return (
    <Modal open={open} onOpenChange={setOpen} title="Add a contract" description="Upload the signed agreement and annexures. Extracted terms stay as suggestions until you approve them.">
      <form className="grid gap-4" onSubmit={(e) => { e.preventDefault(); create.mutate(); }}>
        <Field label="Vendor">
          <select className="field" required value={form.vendor_id} onChange={(e) => setForm({...form, vendor_id: e.target.value})}>
            <option value="">Select vendor…</option>
            {vendors.data?.map((v) => <option key={v.id} value={v.id}>{v.name}</option>)}
          </select>
        </Field>
        <div className="grid gap-3 sm:grid-cols-[1fr_1.6fr]">
          <Field label="Reference"><input className="field" required value={form.reference} onChange={(e) => setForm({...form, reference: e.target.value})} placeholder="AMC-2027-01" /></Field>
          <Field label="Title"><input className="field" required value={form.title} onChange={(e) => setForm({...form, title: e.target.value})} placeholder="HVAC annual maintenance" /></Field>
        </div>
        <Field label="Contract package" hint="PDF, Word, Excel, image or text · up to 25 MB each · first file is treated as the signed contract">
          <label className="flex cursor-pointer flex-col items-center gap-2 rounded-xl border border-dashed border-line-strong bg-surface-2/50 px-4 py-6 text-center hover:border-accent">
            <Upload className="size-5 text-muted" aria-hidden />
            <span className="text-sm text-ink">{files.length ? files.map((f) => f.name).join(", ") : "Choose files"}</span>
            <input type="file" multiple className="sr-only" accept=".pdf,.docx,.xlsx,.csv,.png,.jpg,.jpeg,.txt" onChange={(e) => setFiles(Array.from(e.target.files ?? []))} />
          </label>
        </Field>
        <div className="flex items-center gap-2 rounded-lg bg-surface-2 px-3 py-2 text-xs text-muted">
          <Sparkles className="size-3.5 text-violet" aria-hidden />
          {ai.data?.ready ? <>AI will read the contract and link every term to the page it came from.</> : <>Key terms will be suggested automatically for you to review.</>}
        </div>
        {stage && <p role="status" className="text-sm text-accent">{stage}</p>}
        <InlineError error={create.error} />
        <div className="flex justify-end gap-2"><Button type="button" variant="ghost" onClick={() => setOpen(false)}>Cancel</Button><Button variant="primary" busy={create.isPending}>Create draft</Button></div>
      </form>
    </Modal>
  );
}

export default function ContractsPage() {
  const params = useSearchParams();
  const {can} = useWorkspace();
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState("");
  useEffect(() => setOpen(params.get("new") === "1"), [params]);
  const {data, error, isLoading, refetch} = useWsQuery<Page<Contract>>(`contracts?limit=100${query ? `&q=${encodeURIComponent(query)}` : ""}`);
  return (
    <div className="mx-auto max-w-[1440px]">
      <PageHeader title="Contracts" description="Your maintenance contracts and what each one requires. Every requirement links back to its clause."
        actions={can("contract.edit") && <Button variant="primary" onClick={() => setOpen(true)} icon={<FilePlus2 className="size-4" aria-hidden />}>Add contract</Button>} />
      <Card className="overflow-hidden">
        <div className="flex items-center gap-2 border-b border-line px-4 py-3">
          <Search className="size-4 text-faint" aria-hidden />
          <input value={query} onChange={(e) => setQuery(e.target.value)} aria-label="Search contracts" placeholder="Search reference, title or vendor" className="h-8 flex-1 bg-transparent text-sm outline-none placeholder:text-faint" />
        </div>
        {isLoading ? <LoadingRows /> : error ? <ErrorState error={error} retry={refetch} /> : !data?.items.length ? (
          <EmptyState icon={<FileText className="size-5" aria-hidden />} title={query ? "No contracts match" : "No contracts yet"}
            action={!query && can("contract.edit") && <Button variant="primary" onClick={() => setOpen(true)}>Upload your first contract</Button>}>
            {!query && "Upload a signed maintenance contract. We suggest its key terms for you to review and approve."}
          </EmptyState>
        ) : (
          <div className="overflow-x-auto" role="region" aria-label="Contracts table" tabIndex={0}>
            <table className="w-full min-w-[900px] text-sm">
              <thead className="text-left text-xs text-muted"><tr className="border-b border-line">
                <th className="px-4 py-2.5 font-medium">Contract</th><th className="px-3 py-2.5 font-medium">Status</th><th className="px-3 py-2.5 font-medium">Term</th>
                <th className="px-3 py-2.5 font-medium">Covers</th><th className="px-3 py-2.5 font-medium">Evidence coverage</th><th className="px-3 py-2.5 font-medium">Renewal notice</th>
                <th className="px-4 py-2.5 text-right font-medium">Open issues</th></tr></thead>
              <tbody className="divide-y divide-line">
                {data.items.map((c) => {
                  const cov = c.coverage_stats;
                  const p = cov ? pct(cov.documented, cov.eligible) : null;
                  const days = c.renewal?.days_left;
                  return (
                    <tr key={c.id} className="group hover:bg-surface-2/60">
                      <td className="px-4 py-3"><Link href={`/contracts/${c.id}`} className="block"><span className="font-medium text-ink group-hover:text-accent">{c.reference}</span>
                        {c.synthetic && <Badge className="ml-2" tone="violet">Synthetic</Badge>}<span className="block text-xs text-muted">{c.title} · {c.vendor}</span></Link></td>
                      <td className="px-3 py-3"><div className="flex flex-col items-start gap-1"><StatusBadge state={c.status} />{c.has_draft && c.status === "active" && <Badge tone="info">Amendment draft</Badge>}{c.current_version && <span className="text-[11px] text-faint">v{c.current_version}</span>}</div></td>
                      <td className="px-3 py-3 text-muted">{c.term ? <>{date(c.term.start)} – {date(c.term.end)}</> : "Not approved"}{c.annual_value && <span className="num block text-xs">{money(c.annual_value, c.currency)} / yr</span>}</td>
                      <td className="px-3 py-3 text-muted">{c.sites.join(", ") || "—"}<span className="block text-xs">{plural(c.assets, "item")} covered</span></td>
                      <td className="px-3 py-3">{cov && cov.eligible ? <div className="w-36"><Meter value={cov.documented} max={cov.eligible} label="Coverage" tone={p! < 90 ? "warning" : "accent"} /><span className="num mt-1 block text-xs text-muted">{cov.documented}/{cov.eligible} past-due documented</span></div> : <span className="text-xs text-faint">No due obligations yet</span>}</td>
                      <td className="px-3 py-3">{c.renewal?.notice_deadline ? <><span className={days! <= 30 ? "font-medium text-warning" : "text-ink"}>{date(c.renewal.notice_deadline)}</span><span className="block text-xs text-muted">{days! >= 0 ? `${days} days left` : "passed"}</span></> : c.status === "active" ? <Badge tone="warning">Notice term unknown</Badge> : "—"}</td>
                      <td className="num px-4 py-3 text-right">{c.open_cases ? <Link href={`/issues?q=${c.reference}`} className="font-semibold text-warning">{c.open_cases}</Link> : <span className="text-faint">0</span>}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </Card>
      <NewContract open={open} setOpen={setOpen} />
    </div>
  );
}
