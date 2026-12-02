"use client";
import {Download} from "lucide-react";
import {Badge, Button, Card, ErrorState, LoadingRows, Meter, PageHeader, SectionTitle} from "@/components/ui";
import {money, pct, plural} from "@/lib/format";
import {ruleLabel} from "@/lib/labels";
import type {CaseRow, Overview, Page} from "@/lib/types";
import {useWorkspace, useWsQuery} from "@/lib/workspace";

function csvCell(value: unknown) {
  const text = String(value ?? "");
  const safe = /^[=+\-@\t\r]/.test(text) ? `'${text}` : text; // spreadsheet formula-injection guard
  return /[",\n]/.test(safe) ? `"${safe.replace(/"/g, '""')}"` : safe;
}

function download(name: string, rows: unknown[][]) {
  const blob = new Blob([rows.map((r) => r.map(csvCell).join(",")).join("\n")], {type: "text/csv;charset=utf-8"});
  const url = URL.createObjectURL(blob);
  const a = Object.assign(document.createElement("a"), {href: url, download: name});
  a.click();
  URL.revokeObjectURL(url);
}

export default function ReportsPage() {
  const {workspace} = useWorkspace();
  const overview = useWsQuery<Overview>("overview");
  const closed = useWsQuery<Page<CaseRow>>("cases?tab=closed&limit=100");
  const open = useWsQuery<Page<CaseRow>>("cases?tab=open&limit=100");
  if (overview.isLoading) return <LoadingRows rows={8} />;
  if (overview.error || !overview.data) return <ErrorState error={overview.error} retry={overview.refetch} />;
  const o = overview.data;
  const all = [...(open.data?.items ?? []), ...(closed.data?.items ?? [])];
  const byRule = new Map<string, {open: number; resolved: number; waived: number; false_positive: number}>();
  all.forEach((c) => {
    const r = byRule.get(c.rule_id) ?? {open: 0, resolved: 0, waived: 0, false_positive: 0};
    if (c.state === "resolved_verified") r.resolved += 1; else if (c.state === "waived") r.waived += 1; else if (c.state === "false_positive") r.false_positive += 1; else r.open += 1;
    byRule.set(c.rule_id, r);
  });
  const stamp = o.as_of.slice(0, 10);
  return (
    <div className="mx-auto max-w-[1440px]">
      <PageHeader title="Reports" description={`Snapshot as of ${new Date(o.as_of).toLocaleString()} · ${workspace.name}. Every metric shows its denominator; currencies are never mixed.`}
        actions={<Button icon={<Download className="size-4" aria-hidden />} onClick={() => download(`vendor-performance-${stamp}.csv`, [
          ["Vendor", "Visits due", "Proof received", "Confirmed on site", "Late responses", "Response tickets", "Open issues", "As of"],
          ...o.vendors.map((v) => [v.vendor, v.eligible, v.documented, v.confirmed, v.sla_breaches, v.sla_events, v.open_cases, o.as_of])])}>Export vendor CSV</Button>} />
      <div className="grid gap-6 lg:grid-cols-2">
        <Card className="p-5">
          <SectionTitle title="Financial outcomes" hint="Possible: overcharges under review. Confirmed: agreed by finance. Recovered: credited or not paid, with proof." />
          {Object.entries(o.kpis.exposure).filter(([c]) => c !== "?").map(([currency, l]) => (
            <div key={currency} className="grid grid-cols-3 gap-3">
              {[["Potential", l.potential, "text-warning"], ["Confirmed", l.confirmed, "text-ink"], ["Realized", l.realized, "text-success"]].map(([k, v, c]) => (
                <div key={k} className="rounded-xl border border-line p-3"><div className="text-xs text-muted">{k} ({currency})</div><div className={`num text-lg font-semibold ${c}`}>{money(v, currency)}</div></div>
              ))}
              {l.unknown > 0 && <p className="col-span-3 text-xs text-muted">{plural(l.unknown, "charge")} with an unknown amount {l.unknown === 1 ? "is" : "are"} counted separately, not as zero.</p>}
            </div>
          ))}
          {!Object.keys(o.kpis.exposure).length && <p className="text-sm text-muted">No financial findings yet.</p>}
        </Card>
        <Card className="p-5">
          <SectionTitle title="Service proof received" />
          <div className="num text-3xl font-semibold text-ink">{pct(o.kpis.evidence_coverage.numerator, o.kpis.evidence_coverage.denominator) ?? "—"}%</div>
          <div className="mt-2"><Meter value={o.kpis.evidence_coverage.numerator} max={o.kpis.evidence_coverage.denominator} label="Documented coverage" /></div>
          <p className="num mt-2 text-sm text-muted">{o.kpis.evidence_coverage.numerator} documented of {o.kpis.evidence_coverage.denominator} eligible · {o.kpis.evidence_coverage.confirmed} site-confirmed</p>
          {o.kpis.evidence_coverage.denominator < 30 && <Badge tone="warning" className="mt-3">Small sample — interpret with care</Badge>}
        </Card>
        <Card className="overflow-hidden lg:col-span-2">
          <div className="border-b border-line px-5 py-3.5"><h2 className="text-[15px] font-semibold text-ink">Exceptions by type</h2><p className="text-xs text-muted">Dismissed findings never count toward savings.</p></div>
          <div className="overflow-x-auto" role="region" aria-label="Findings by rule" tabIndex={0}>
            <table className="w-full min-w-[560px] text-sm">
              <thead className="text-left text-xs text-muted"><tr className="border-b border-line"><th className="px-5 py-2.5 font-medium">Type</th><th className="px-3 py-2.5 text-right font-medium">Open</th><th className="px-3 py-2.5 text-right font-medium">Resolved (verified)</th><th className="px-3 py-2.5 text-right font-medium">Waived</th><th className="px-5 py-2.5 text-right font-medium">Dismissed</th></tr></thead>
              <tbody className="divide-y divide-line">{[...byRule.entries()].sort().map(([rule, r]) => (
                <tr key={rule}><td className="px-5 py-2.5 font-medium">{ruleLabel(rule)}</td><td className="num px-3 py-2.5 text-right">{r.open}</td><td className="num px-3 py-2.5 text-right text-success">{r.resolved}</td><td className="num px-3 py-2.5 text-right">{r.waived}</td><td className="num px-5 py-2.5 text-right">{r.false_positive}</td></tr>
              ))}</tbody>
            </table>
          </div>
        </Card>
      </div>
    </div>
  );
}
