"use client";

import Link from "next/link";
import {usePathname, useRouter, useSearchParams} from "next/navigation";
import {CheckCircle2, Plus, Search, Siren} from "lucide-react";
import {useEffect, useState} from "react";
import {Button, Card, EmptyState, ErrorState, Field, LoadingRows, PageHeader, Tabs} from "@/components/ui";
import {inZone, plural} from "@/lib/format";
import {useRegistry} from "@/lib/registry";
import type {WorkOrderPage} from "@/lib/types";
import {useWorkspace, useWsQuery} from "@/lib/workspace";
import {PriorityBadge, ResponseBadge, TicketDialog, WorkStatusBadge} from "./ticket";

type Tab = "attention" | "open" | "all";
const PAGE = 25;
const STATUSES = [["open", "Open"], ["in_progress", "In progress"], ["awaiting_verification", "Awaiting verification"], ["verified", "Verified"], ["cancelled", "Cancelled"]];
const PRIORITIES = [["critical", "Critical"], ["high", "High"], ["normal", "Normal"], ["low", "Low"]];

export default function WorkOrdersPage() {
  const params = useSearchParams();
  const router = useRouter();
  const pathname = usePathname();
  const {can} = useWorkspace();
  const [creating, setCreating] = useState(false);
  const sites = useRegistry("sites");
  const vendors = useRegistry("vendors");
  const tab = (params.get("tab") as Tab) || "attention";
  const query = params.get("q") ?? "";
  const cursor = Number(params.get("cursor") ?? 0) || 0;
  const [search, setSearch] = useState(query);

  // Filters live in the address bar, so going back from a work order returns to the same view.
  const set = (changes: Record<string, string | null>) => {
    const next = new URLSearchParams(params.toString());
    for (const [key, value] of Object.entries(changes)) { if (value) next.set(key, value); else next.delete(key); }
    if (!("cursor" in changes)) next.delete("cursor");
    router.replace(`${pathname}?${next}`, {scroll: false});
  };
  useEffect(() => {
    if (search === query) return;
    const timer = setTimeout(() => set({q: search || null}), 250);
    return () => clearTimeout(timer);
  });

  const api = new URLSearchParams({limit: String(PAGE), cursor: String(cursor), tab});
  for (const key of ["q", "site_id", "vendor_id", "status", "priority"]) if (params.get(key)) api.set(key, params.get(key)!);
  const {data, error, isLoading, refetch} = useWsQuery<WorkOrderPage>(`work-orders?${api}`);
  const filtered = ["q", "site_id", "vendor_id", "status", "priority"].some((key) => params.get(key));

  const create = can("evidence.add") && <Button variant="primary" onClick={() => setCreating(true)}
    icon={<Plus className="size-4" aria-hidden />}>Log a breakdown</Button>;
  const select = (key: string, label: string, options: string[][], all: string) => (
    <Field label={label}>
      <select className="field" value={params.get(key) ?? ""} onChange={(e) => set({[key]: e.target.value || null})}>
        <option value="">{all}</option>
        {options.map(([value, text]) => <option key={value} value={value}>{text}</option>)}
      </select>
    </Field>
  );
  const tabs = [
    {value: "attention" as Tab, label: "Needs attention", count: data?.counts.attention},
    {value: "open" as Tab, label: "Open", count: data?.counts.open},
    {value: "all" as Tab, label: "All", count: data?.counts.all},
  ];

  return (
    <div className="mx-auto max-w-[1440px]">
      <PageHeader title="Work orders" description="Track breakdowns and check vendor response against your contract." actions={create} />
      <div className="mb-3"><Tabs label="Work order queues" tabs={tabs} value={tab} onChange={(value) => set({tab: value === "attention" ? null : value})} /></div>
      <div className="mb-4 grid grid-cols-2 gap-3 lg:grid-cols-[minmax(0,2fr)_repeat(4,minmax(0,1fr))]">
        <Field label="Search" className="col-span-2 lg:col-span-1">
          <div className="relative">
            <Search className="pointer-events-none absolute left-2.5 top-1/2 size-4 -translate-y-1/2 text-muted" aria-hidden />
            <input type="search" className="field pl-8" value={search} placeholder="Reference, description or equipment" onChange={(e) => setSearch(e.target.value)} />
          </div>
        </Field>
        {select("site_id", "Site", (sites.data ?? []).map((s) => [s.id, s.name]), "All sites")}
        {select("vendor_id", "Vendor", (vendors.data ?? []).map((v) => [v.id, v.name]), "All vendors")}
        {select("status", "Status", STATUSES, "Any status")}
        {select("priority", "Priority", PRIORITIES, "Any priority")}
      </div>
      <Card className="overflow-hidden">
        {isLoading ? <LoadingRows /> : error ? <ErrorState error={error} retry={refetch} /> : !data?.items.length ? (
          filtered ? (
            <EmptyState icon={<Search className="size-5" aria-hidden />} title="No matching work orders"
              action={<Button onClick={() => { setSearch(""); router.replace(pathname); }}>Clear filters</Button>}>Try a different search or filter.</EmptyState>
          ) : tab === "attention" && data && data.counts.all > 0 ? (
            <EmptyState icon={<CheckCircle2 className="size-5" aria-hidden />} title="Nothing needs attention"
              action={<Button onClick={() => set({tab: "open"})}>See open work orders</Button>}>
              No late responses and nothing waiting for verification.
            </EmptyState>
          ) : (
            <EmptyState icon={<Siren className="size-5" aria-hidden />} title="No work orders logged" action={create}>
              Log a breakdown to track how the vendor responds.
            </EmptyState>
          )
        ) : (
          <ul className="divide-y divide-line" aria-label="Work orders">
            {data.items.map((ticket) => (
              <li key={ticket.id}>
                <Link href={`/work-orders/${ticket.id}`} className="grid gap-2 px-4 py-3 hover:bg-surface-2 lg:grid-cols-[minmax(0,2fr)_minmax(0,1.3fr)_minmax(0,1fr)] lg:items-center">
                  <div className="min-w-0">
                    <div className="break-words text-sm font-semibold">{ticket.reference}{ticket.description && ` · ${ticket.description}`}</div>
                    <div className="break-words text-xs text-muted">{[ticket.site, ticket.asset, ticket.vendor].filter(Boolean).join(" · ")}</div>
                  </div>
                  <div className="flex flex-wrap items-center gap-1">
                    <WorkStatusBadge ticket={ticket} />
                    <PriorityBadge ticket={ticket} />
                    {ticket.response_checks.length
                      ? ticket.response_checks.map((check) => <ResponseBadge key={check.key} check={check} match={ticket.contract_match} />)
                      : <ResponseBadge match={ticket.contract_match} />}
                  </div>
                  <div className="min-w-0 text-xs lg:text-right">
                    <div className="break-words font-medium text-ink">{ticket.next_step}{ticket.open_issues > 1 && ` · ${plural(ticket.open_issues, "issue")}`}</div>
                    <div className="text-muted">Reported {inZone(ticket.reported_at, ticket.timezone)}</div>
                  </div>
                </Link>
              </li>
            ))}
          </ul>
        )}
      </Card>
      {(cursor > 0 || data?.next_cursor) && (
        <nav className="mt-4 flex justify-end gap-2" aria-label="Work order pages">
          <Button disabled={!cursor} onClick={() => set({cursor: String(Math.max(0, cursor - PAGE)) || null})}>Previous</Button>
          <Button disabled={!data?.next_cursor} onClick={() => set({cursor: String(data?.next_cursor)})}>Next</Button>
        </nav>
      )}
      {creating && <TicketDialog ticket={null} onClose={() => setCreating(false)} />}
    </div>
  );
}
