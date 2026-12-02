"use client";
import {useMutation, useQueryClient} from "@tanstack/react-query";
import {CheckCircle2, Clock, HelpCircle, TriangleAlert} from "lucide-react";
import {useState} from "react";
import {toast} from "sonner";
import {Badge, Button, Field, InlineError, Modal, Tip} from "@/components/ui";
import {api} from "@/lib/api";
import {toLocalInput, zonedIso} from "@/lib/format";
import {useRegistry} from "@/lib/registry";
import type {ResponseCheck, Ticket} from "@/lib/types";
import {useWorkspace} from "@/lib/workspace";

const EVENT_LABEL: Record<string, string> = {arrived: "arrival on site", acknowledged: "acknowledgement", restored: "restoration"};

export function duration(minutes: number) {
  const h = Math.floor(minutes / 60), m = minutes % 60;
  return [h ? `${h}h` : "", m ? `${m}m` : ""].filter(Boolean).join(" ") || "0m";
}

const STATUS_TONE = {open: "neutral", in_progress: "info", awaiting_verification: "warning", verified: "success", cancelled: "neutral"} as const;
export function WorkStatusBadge({ticket}: {ticket: Pick<Ticket, "status" | "status_label">}) {
  return <Badge tone={STATUS_TONE[ticket.status]}>{ticket.status_label}</Badge>;
}

const PRIORITY_TONE = {low: "neutral", normal: "neutral", high: "warning", critical: "danger"} as const;
/** Normal priority is the default, so it stays quiet in lists. */
export function PriorityBadge({ticket, always}: {ticket: Pick<Ticket, "priority" | "priority_label">; always?: boolean}) {
  if (ticket.priority === "normal" && !always) return null;
  return <Badge tone={PRIORITY_TONE[ticket.priority]}>{ticket.priority_label} priority</Badge>;
}

export function ActionDialog({ticket, action, onClose}: {ticket: Ticket; action: "verify" | "cancel"; onClose: () => void}) {
  const {ws, workspace} = useWorkspace();
  const client = useQueryClient();
  const [note, setNote] = useState("");
  const verify = action === "verify";
  const run = useMutation({
    mutationFn: () => api<Ticket>(ws(`work-orders/${ticket.id}/${action}`), {method: "POST", body: {revision: ticket.revision, note}}),
    onSuccess: () => { client.invalidateQueries({queryKey: [workspace.id]}); toast.success(verify ? "Work order verified." : "Work order cancelled."); onClose(); },
  });
  return (
    <Modal open onOpenChange={(o) => !o && onClose()} title={verify ? `Verify ${ticket.reference}` : `Cancel ${ticket.reference}`}
      description={verify ? "Confirm the work is complete. A late response stays on record." : "Use this for a work order that should not have been logged. Its automatic response issues close."}>
      <form className="grid gap-4" onSubmit={(e) => { e.preventDefault(); run.mutate(); }}>
        <Field label={verify ? "Note (optional)" : "Why is it cancelled?"}>
          <textarea className="field min-h-20" required={!verify} maxLength={300} value={note} onChange={(e) => setNote(e.target.value)}
            placeholder={verify ? "e.g. Site supervisor confirmed the unit is cooling" : "e.g. Logged twice"} />
        </Field>
        <InlineError error={run.error} />
        <div className="flex justify-end gap-2">
          <Button type="button" variant="ghost" onClick={onClose}>Back</Button>
          <Button variant="primary" busy={run.isPending}>{verify ? "Verify work" : "Cancel work order"}</Button>
        </div>
      </form>
    </Modal>
  );
}

export function ResponseBadge({check: s, match}: {check?: ResponseCheck; match: Ticket["contract_match"]}) {
  if (match === "ambiguous") return <Badge tone="warning">Review matching contracts</Badge>;
  if (!s) return <Tip label="Add a Breakdown response requirement to the contract: Contracts → Start amendment → Obligations."><span tabIndex={0}><Badge icon={<HelpCircle className="size-3" aria-hidden />}>No response-time term</Badge></span></Tip>;
  const goal = `${s.hours}h to ${EVENT_LABEL[s.end_event] ?? s.end_event}`;
  if (s.outcome === "pass") return <Badge tone="success" icon={<CheckCircle2 className="size-3" aria-hidden />}>Within {goal}</Badge>;
  if (s.outcome === "breach") return <Badge tone="danger" icon={<TriangleAlert className="size-3" aria-hidden />}>Late by {duration(s.late_minutes ?? 0)}</Badge>;
  if (s.outcome === "not_due") return <Badge tone="info" icon={<Clock className="size-3" aria-hidden />}>Within time so far ({goal})</Badge>;
  return <Badge tone="warning" icon={<HelpCircle className="size-3" aria-hidden />}>Time not recorded</Badge>;
}

type Form = {vendor_id: string; site_id: string; asset_id: string; reference: string; description: string; priority: string;
             reported_at: string; acknowledged_at: string; arrived_at: string; restored_at: string};
const blank: Form = {vendor_id: "", site_id: "", asset_id: "", reference: "", description: "", priority: "normal", reported_at: "", acknowledged_at: "", arrived_at: "", restored_at: ""};

export function TicketDialog({ticket, onClose}: {ticket: Ticket | null; onClose: () => void}) {
  const {ws, workspace} = useWorkspace();
  const client = useQueryClient();
  const vendors = useRegistry("vendors");
  const sites = useRegistry("sites");
  const assets = useRegistry("assets");
  const [form, setForm] = useState<Form>(() => ticket ? {
    vendor_id: ticket.vendor_id, site_id: ticket.site_id, asset_id: ticket.asset_id ?? "", reference: ticket.reference, description: ticket.description, priority: ticket.priority,
    reported_at: toLocalInput(ticket.reported_at, ticket.timezone), acknowledged_at: toLocalInput(ticket.acknowledged_at, ticket.timezone),
    arrived_at: toLocalInput(ticket.arrived_at, ticket.timezone), restored_at: toLocalInput(ticket.restored_at, ticket.timezone)} : blank);
  const zone = ticket?.timezone ?? sites.data?.find((s) => s.id === form.site_id)?.timezone ?? "UTC";
  const save = useMutation({
    mutationFn: () => {
      const values = {
        asset_id: form.asset_id || null,
        description: form.description, priority: form.priority,
        ...Object.fromEntries((["reported_at", "acknowledged_at", "arrived_at", "restored_at"] as const)
          .filter((key) => !ticket || form[key] !== toLocalInput(ticket[key], ticket.timezone))
          .map((key) => [key, form[key] ? zonedIso(form[key], zone) : null])),
      };
      if (ticket) {
        return api<Ticket>(ws(`work-orders/${ticket.id}`), {method: "PATCH", body: {...values, revision: ticket.revision}});
      }
      return api<Ticket>(ws("work-orders"), {method: "POST", body: {
        ...values, site_id: form.site_id, vendor_id: form.vendor_id, reference: form.reference,
      }});
    },
    onSuccess: () => { client.invalidateQueries({queryKey: [workspace.id]}); toast.success("Work order saved. Response times are checked against the contract."); onClose(); },
  });
  const siteAssets = assets.data?.filter((a) => a.site_id === form.site_id) ?? [];
  const time = (key: keyof Form, label: string, hint?: string) => (
    <Field label={label} hint={hint}><input type="datetime-local" className="field" value={form[key]} onChange={(e) => setForm({...form, [key]: e.target.value})} /></Field>
  );
  return (
    <Modal open onOpenChange={(o) => !o && onClose()} title={ticket ? `Update work order ${ticket.reference}` : "Log a breakdown"} wide
      description="Leave any time empty if it has not been recorded.">
      <form className="grid gap-4" onSubmit={(e) => { e.preventDefault(); save.mutate(); }}>
        <div className="grid gap-3 sm:grid-cols-3">
          <Field label="Vendor"><select className="field" required disabled={Boolean(ticket)} value={form.vendor_id} onChange={(e) => setForm({...form, vendor_id: e.target.value})}><option value="">Select…</option>{vendors.data?.map((v) => <option key={v.id} value={v.id}>{v.name}</option>)}</select></Field>
          <Field label="Site"><select className="field" required disabled={Boolean(ticket)} value={form.site_id} onChange={(e) => setForm({...form, site_id: e.target.value, asset_id: ""})}><option value="">Select…</option>{sites.data?.map((v) => <option key={v.id} value={v.id}>{v.name}</option>)}</select></Field>
          <Field label="Equipment (optional)"><select className="field" value={form.asset_id} disabled={!form.site_id} onChange={(e) => setForm({...form, asset_id: e.target.value})}><option value="">Not specific</option>{siteAssets.map((a) => <option key={a.id} value={a.id}>{a.external_id || a.name}</option>)}</select></Field>
        </div>
        <div className="grid gap-3 sm:grid-cols-[1fr_2fr_1fr]">
          <Field label="Work-order reference" ><input className="field" required disabled={Boolean(ticket)} maxLength={80} value={form.reference} onChange={(e) => setForm({...form, reference: e.target.value})} placeholder="e.g. WO-1042" /></Field>
          <Field label="What happened"><input className="field" maxLength={300} value={form.description} onChange={(e) => setForm({...form, description: e.target.value})} placeholder="e.g. Unit not cooling" /></Field>
          <Field label="Priority"><select className="field" value={form.priority} onChange={(e) => setForm({...form, priority: e.target.value})}><option value="low">Low</option><option value="normal">Normal</option><option value="high">High</option><option value="critical">Critical</option></select></Field>
        </div>
        <div className="grid gap-3 sm:grid-cols-2">
          {time("reported_at", "Reported at", `Times are in the site's time zone (${zone.replace(/_/g, " ")})`)}
          {time("acknowledged_at", "Vendor acknowledged")}
          {time("arrived_at", "Vendor arrived on site")}
          {time("restored_at", "Service restored")}
        </div>
        <InlineError error={save.error} />
        <div className="flex justify-end gap-2"><Button type="button" variant="ghost" onClick={onClose}>Cancel</Button><Button variant="primary" busy={save.isPending}>Save work order</Button></div>
      </form>
    </Modal>
  );
}

