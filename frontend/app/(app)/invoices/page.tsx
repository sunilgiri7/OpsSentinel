"use client";
import {useMutation, useQueryClient} from "@tanstack/react-query";
import {Plus, Receipt, Sparkles, Trash2, Upload} from "lucide-react";
import Link from "next/link";
import {useRouter} from "next/navigation";
import {useState} from "react";
import {toast} from "sonner";
import {CurrencyPicker} from "@/components/pickers";
import {Badge, Button, Card, EmptyState, ErrorState, Field, InlineError, LoadingRows, Modal, PageHeader, StatusBadge} from "@/components/ui";
import {api} from "@/lib/api";
import {date, money, plural} from "@/lib/format";
import {uploadDocument, useRegistry, useWorkspaceDefaults} from "@/lib/registry";
import type {AIResult, AIStatus, Contract, Extra, Invoice, Page} from "@/lib/types";
import {useWorkspace, useWsQuery} from "@/lib/workspace";

type Line = {description: string; category: string; item_code: string; quantity: string; unit_rate: string; amount: string; work_order_ref: string};
const blank: Line = {description: "", category: "base_fee", item_code: "", quantity: "", unit_rate: "", amount: "", work_order_ref: ""};

function ImportInvoice({open, setOpen}: {open: boolean; setOpen: (v: boolean) => void}) {
  const {ws, workspace} = useWorkspace();
  const client = useQueryClient();
  const router = useRouter();
  const vendors = useRegistry("vendors", open);
  const ai = useWsQuery<AIStatus>(open ? "ai" : null);
  const [doc, setDoc] = useState<string | null>(null);
  const defaults = useWorkspaceDefaults();
  const contractsList = useWsQuery<Page<Contract>>(open ? "contracts?limit=100" : null);
  const [head, setHead] = useState({vendor_id: "", contract_id: "", number: "", currency: "", issue_date: "", period_start: "", period_end: "", subtotal: "", tax: "", total: "", po_reference: ""});
  const currency = head.currency || defaults.data?.currency || "";
  const vendorContracts = contractsList.data?.items.filter((c) => c.vendor_id === head.vendor_id && c.current_version) ?? [];
  const [lines, setLines] = useState<Line[]>([{...blank}]);
  const [model, setModel] = useState<string | null>(null);
  const upload = useMutation({mutationFn: (f: File) => uploadDocument(ws, f, "invoice"), onSuccess: (d) => setDoc(d.id)});
  type Suggestion = {number: string; issue_date: string | null; period_start: string | null; period_end: string | null; currency: string | null; subtotal: string | null; tax: string | null; total: string | null; po_reference: string; lines: {description: string; work_order_ref?: string; item_code: string; category: string; quantity: string | null; unit_rate: string | null; amount: string | null}[]};
  const interpret = useMutation({
    mutationFn: () => api<AIResult<{model: string; suggestion: Suggestion}>>(ws(`documents/${doc}/interpret`), {method: "POST", body: {kind: "invoice"}}),
    onSuccess: (r) => {
      if (!r.ok) { toast.error(r.message); return; }
      const s = r.suggestion;
      setHead((h) => ({...h, number: s.number || h.number, currency: s.currency ?? h.currency, issue_date: s.issue_date ?? "", period_start: s.period_start ?? "",
        period_end: s.period_end ?? "", subtotal: s.subtotal ?? "", tax: s.tax ?? "", total: s.total ?? "", po_reference: s.po_reference}));
      if (s.lines.length) setLines(s.lines.map((l) => ({description: l.description, category: l.category, item_code: l.item_code, quantity: l.quantity ?? "", unit_rate: l.unit_rate ?? "", amount: l.amount ?? "", work_order_ref: l.work_order_ref ?? ""})));
      setModel(r.model);
    },
  });
  const save = useMutation({
    mutationFn: () => api<Invoice>(ws("invoices"), {method: "POST", body: {...head, currency, contract_id: head.contract_id || undefined, document_id: doc, lines}}),
    onSuccess: (inv) => {
      client.invalidateQueries({queryKey: [workspace.id]});
      setOpen(false);
      toast.success(inv.duplicate ? "Identical invoice already imported — no duplicate created." : `Imported. ${plural(inv.open_cases, "issue")} to review.`);
      router.push(`/invoices/${inv.id}`);
    },
  });
  const set = (i: number, k: keyof Line, v: string) => setLines((ls) => ls.map((l, j) => j === i ? {...l, [k]: v} : l));
  return (
    <Modal open={open} onOpenChange={setOpen} title="Import vendor invoice" description="Enter the bill as the vendor sent it. We check it against the contract — nothing here affects payments." wide>
      <form className="grid gap-4" onSubmit={(e) => { e.preventDefault(); save.mutate(); }}>
        <div className="flex flex-wrap items-center gap-3">
          <label className="flex flex-1 cursor-pointer items-center gap-2 rounded-xl border border-dashed border-line-strong px-4 py-3 text-sm hover:border-accent">
            <Upload className="size-4 text-muted" aria-hidden /> {upload.isPending ? "Uploading…" : doc ? "Invoice document attached" : "Attach invoice PDF (optional)"}
            <input type="file" className="sr-only" accept=".pdf,.docx,.xlsx,.csv,.png,.jpg,.jpeg,.txt" onChange={(e) => e.target.files?.[0] && upload.mutate(e.target.files[0])} />
          </label>
          {doc && ai.data?.ready && <Button type="button" variant="ai" busy={interpret.isPending} onClick={() => interpret.mutate()} icon={<Sparkles className="size-4" aria-hidden />}>Read invoice</Button>}
        </div>
        {model && <p className="text-xs text-violet">Filled in by AI. Please check every amount against the invoice before saving.</p>}
        <div className="grid gap-3 sm:grid-cols-4">
          <Field label="Vendor" className="sm:col-span-2"><select className="field" required value={head.vendor_id} onChange={(e) => setHead({...head, vendor_id: e.target.value, contract_id: ""})}><option value="">Select…</option>{vendors.data?.map((v) => <option key={v.id} value={v.id}>{v.name}</option>)}</select></Field>
          <Field label="Invoice number"><input className="field" required value={head.number} onChange={(e) => setHead({...head, number: e.target.value})} /></Field>
          <Field label="Currency"><CurrencyPicker value={currency} onChange={(c) => setHead({...head, currency: c})} /></Field>
          {vendorContracts.length > 1 && <Field label="Contract" className="sm:col-span-4" hint="This vendor has several contracts. Choose the one this invoice belongs to.">
            <select className="field" required value={head.contract_id} onChange={(e) => setHead({...head, contract_id: e.target.value})}><option value="">Select…</option>{vendorContracts.map((c) => <option key={c.id} value={c.id}>{c.reference} — {c.title}</option>)}</select></Field>}
          <Field label="Issue date"><input type="date" className="field" value={head.issue_date} onChange={(e) => setHead({...head, issue_date: e.target.value})} /></Field>
          <Field label="Period start"><input type="date" className="field" value={head.period_start} onChange={(e) => setHead({...head, period_start: e.target.value})} /></Field>
          <Field label="Period end"><input type="date" className="field" value={head.period_end} onChange={(e) => setHead({...head, period_end: e.target.value})} /></Field>
          <Field label="PO reference"><input className="field" value={head.po_reference} onChange={(e) => setHead({...head, po_reference: e.target.value})} /></Field>
        </div>
        <div>
          <div className="mb-2 text-[13px] font-medium text-ink">Lines (net amounts)</div>
          <div className="space-y-2">
            {lines.map((l, i) => (
              <div key={i} className="grid grid-cols-2 gap-2 rounded-lg border border-line p-2 sm:grid-cols-[2fr_1fr_1fr_1fr_1fr_auto]">
                <input aria-label={`Line ${i + 1} description`} className="field col-span-2 sm:col-span-1" placeholder="Description" value={l.description} onChange={(e) => set(i, "description", e.target.value)} />
                <select aria-label={`Line ${i + 1} category`} className="field" value={l.category} onChange={(e) => set(i, "category", e.target.value)}><option value="base_fee">Contract fee</option><option value="part">Spare part</option><option value="labour">Labour</option><option value="extra">Additional work</option><option value="other">Other</option></select>
                <input aria-label={`Line ${i + 1} item code`} className="field" placeholder="Part code (optional)" value={l.item_code} onChange={(e) => set(i, "item_code", e.target.value)} />
                <input aria-label={`Line ${i + 1} work order`} className="field" placeholder="Work order no. (optional)" value={l.work_order_ref} onChange={(e) => set(i, "work_order_ref", e.target.value)} />
                <input aria-label={`Line ${i + 1} amount`} className="field num" placeholder="Amount" inputMode="decimal" value={l.amount} onChange={(e) => set(i, "amount", e.target.value)} />
                <button type="button" aria-label={`Remove line ${i + 1}`} onClick={() => setLines((ls) => ls.filter((_, j) => j !== i))} className="flex items-center justify-center text-faint hover:text-danger"><Trash2 className="size-4" aria-hidden /></button>
              </div>
            ))}
          </div>
          <Button type="button" size="sm" variant="ghost" className="mt-2" onClick={() => setLines((ls) => [...ls, {...blank, category: "part"}])} icon={<Plus className="size-3.5" aria-hidden />}>Add line</Button>
        </div>
        <div className="grid grid-cols-3 gap-3">
          <Field label="Subtotal"><input className="field num" value={head.subtotal} onChange={(e) => setHead({...head, subtotal: e.target.value})} /></Field>
          <Field label="Tax"><input className="field num" value={head.tax} onChange={(e) => setHead({...head, tax: e.target.value})} /></Field>
          <Field label="Total"><input className="field num" value={head.total} onChange={(e) => setHead({...head, total: e.target.value})} /></Field>
        </div>
        <InlineError error={save.error || upload.error} />
        <div className="flex justify-end gap-2"><Button type="button" variant="ghost" onClick={() => setOpen(false)}>Cancel</Button><Button variant="primary" busy={save.isPending}>Import and check</Button></div>
      </form>
    </Modal>
  );
}

function ExtrasDialog({onClose}: {onClose: () => void}) {
  const {ws, workspace, can} = useWorkspace();
  const client = useQueryClient();
  const vendors = useRegistry("vendors");
  const defaults = useWorkspaceDefaults();
  const list = useWsQuery<Page<Extra>>("authorizations?limit=100");
  const [form, setForm] = useState({vendor_id: "", reference: "", item_code: "", description: "", amount: "", currency: "", valid_from: new Date().toISOString().slice(0, 10), valid_to: ""});
  const save = useMutation({
    mutationFn: () => api(ws("authorizations"), {method: "POST", body: {...form, currency: form.currency || defaults.data?.currency, valid_to: form.valid_to || null}}),
    onSuccess: () => { client.invalidateQueries({queryKey: [workspace.id]}); setForm({...form, reference: "", item_code: "", description: "", amount: ""}); toast.success("Saved. Bills that include this item are re-checked now."); },
  });
  return (
    <Modal open onOpenChange={(o) => !o && onClose()} title="Approved extras" wide
      description="Items approved in writing (PO or change order) aren't flagged on bills.">
      {can("contract.edit") && (
        <form className="grid gap-3 rounded-xl border border-line p-4" onSubmit={(e) => { e.preventDefault(); save.mutate(); }}>
          <div className="grid gap-3 sm:grid-cols-3">
            <Field label="Vendor"><select className="field" required value={form.vendor_id} onChange={(e) => setForm({...form, vendor_id: e.target.value})}><option value="">Select…</option>{vendors.data?.map((v) => <option key={v.id} value={v.id}>{v.name}</option>)}</select></Field>
            <Field label="PO or change order no."><input className="field" required value={form.reference} onChange={(e) => setForm({...form, reference: e.target.value})} placeholder="e.g. PO-118" /></Field>
            <Field label="Part code" hint="As written on the invoice"><input className="field" required value={form.item_code} onChange={(e) => setForm({...form, item_code: e.target.value})} placeholder="e.g. PRT-VLV-09" /></Field>
          </div>
          <Field label="What was approved"><input className="field" required value={form.description} onChange={(e) => setForm({...form, description: e.target.value})} placeholder="e.g. Expansion valve replacement, Tower B" /></Field>
          <div className="grid gap-3 sm:grid-cols-4">
            <Field label="Approved amount"><input className="field num" inputMode="decimal" value={form.amount} onChange={(e) => setForm({...form, amount: e.target.value.replace(/[^0-9.]/g, "")})} /></Field>
            <Field label="Currency"><CurrencyPicker value={form.currency || defaults.data?.currency || ""} onChange={(c) => setForm({...form, currency: c})} /></Field>
            <Field label="Valid from"><input type="date" className="field" required value={form.valid_from} onChange={(e) => setForm({...form, valid_from: e.target.value})} /></Field>
            <Field label="Valid until" hint="Optional"><input type="date" className="field" value={form.valid_to} onChange={(e) => setForm({...form, valid_to: e.target.value})} /></Field>
          </div>
          <InlineError error={save.error} />
          <Button variant="primary" busy={save.isPending} className="justify-self-start">Record approved extra</Button>
        </form>
      )}
      <div className="mt-4">
        {list.isLoading ? <LoadingRows rows={2} /> : !list.data?.items.length ? <p className="py-6 text-center text-sm text-muted">No approved extras yet.</p> : (
          <ul className="divide-y divide-line rounded-xl border border-line">{list.data.items.map((x) => (
            <li key={x.id} className="flex items-center justify-between gap-3 px-4 py-2.5 text-sm">
              <span className="min-w-0"><span className="font-medium text-ink">{x.reference}</span> <span className="text-muted">· {x.vendor} · {x.item_code}</span><span className="block truncate text-xs text-muted">{x.description}</span></span>
              <span className="num shrink-0 text-right">{x.amount ? money(x.amount, x.currency) : "—"}<span className="block text-xs text-muted">from {date(x.valid_from)}{x.valid_to ? ` to ${date(x.valid_to)}` : ""}</span></span>
            </li>))}</ul>
        )}
      </div>
    </Modal>
  );
}

export default function InvoicesPage() {
  const {can} = useWorkspace();
  const [open, setOpen] = useState(false);
  const [extras, setExtras] = useState(false);
  const {data, error, isLoading, refetch} = useWsQuery<Page<Invoice>>("invoices?limit=100");
  return (
    <div className="mx-auto max-w-[1440px]">
      <PageHeader title="Invoices" description="Every bill is checked against the contract for its period. These are recommendations — payments are never changed."
        actions={<><Button onClick={() => setExtras(true)}>Approved extras</Button>{can("invoice.add") && <Button variant="primary" onClick={() => setOpen(true)} icon={<Receipt className="size-4" aria-hidden />}>Import invoice</Button>}</>} />
      <Card className="overflow-hidden">
        {isLoading ? <LoadingRows /> : error ? <ErrorState error={error} retry={refetch} /> : !data?.items.length ? (
          <EmptyState icon={<Receipt className="size-5" aria-hidden />} title="No invoices yet" action={can("invoice.add") && <Button variant="primary" onClick={() => setOpen(true)}>Import an invoice</Button>}>Import a vendor bill to check it against approved terms.</EmptyState>
        ) : (
          <div className="overflow-x-auto" role="region" aria-label="Invoices table" tabIndex={0}>
            <table className="w-full min-w-[880px] text-sm">
              <thead className="text-left text-xs text-muted"><tr className="border-b border-line">
                <th className="px-4 py-2.5 font-medium">Invoice</th><th className="px-3 py-2.5 font-medium">Period</th><th className="px-3 py-2.5 font-medium">Status</th>
                <th className="px-3 py-2.5 text-right font-medium">Total</th><th className="px-3 py-2.5 text-right font-medium">Potential</th><th className="px-3 py-2.5 text-right font-medium">Confirmed</th><th className="px-4 py-2.5 text-right font-medium">Realized</th></tr></thead>
              <tbody className="divide-y divide-line">
                {data.items.map((inv) => (
                  <tr key={inv.id} className="group hover:bg-surface-2/60">
                    <td className="px-4 py-3"><Link href={`/invoices/${inv.id}`} className="block"><span className="font-medium text-ink group-hover:text-accent">{inv.number}</span>{inv.synthetic && <Badge className="ml-2" tone="violet">Synthetic</Badge>}<span className="block text-xs text-muted">{inv.vendor}{inv.contract ? ` · ${inv.contract}` : " · no contract linked"}</span></Link></td>
                    <td className="px-3 py-3 text-muted">{inv.period_start ? `${date(inv.period_start)} – ${date(inv.period_end)}` : "Unknown"}</td>
                    <td className="px-3 py-3"><StatusBadge state={inv.status} label={inv.status_label} />{inv.open_cases > 0 && <span className="ml-2 text-xs text-warning">{inv.open_cases} open</span>}</td>
                    <td className="num px-3 py-3 text-right font-medium">{money(inv.total, inv.currency)}</td>
                    <td className="num px-3 py-3 text-right text-warning">{inv.ledger && Number(inv.ledger.potential) ? money(inv.ledger.potential, inv.currency) : "—"}</td>
                    <td className="num px-3 py-3 text-right">{inv.ledger && Number(inv.ledger.confirmed) ? money(inv.ledger.confirmed, inv.currency) : "—"}</td>
                    <td className="num px-4 py-3 text-right text-success">{inv.ledger && Number(inv.ledger.realized) ? money(inv.ledger.realized, inv.currency) : "—"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>
      <ImportInvoice open={open} setOpen={setOpen} />
      {extras && <ExtrasDialog onClose={() => setExtras(false)} />}
    </div>
  );
}
