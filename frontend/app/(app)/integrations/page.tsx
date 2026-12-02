"use client";
import {Cloud, FileSpreadsheet, FileUp, Inbox, Mail, MessageSquare, Plug, Send, Server, Sparkles, Wrench} from "lucide-react";
import Link from "next/link";
import {Badge, Card, PageHeader, cx} from "@/components/ui";
import type {AIStatus} from "@/lib/types";
import {useWsQuery} from "@/lib/workspace";

type Status = "available" | "sandbox" | "configured" | "not_configured" | "planned";
const STATUS: Record<Status, [string, "success" | "info" | "violet" | "warning" | "neutral"]> = {
  available: ["Ready to use", "success"], sandbox: ["Test mode", "info"], configured: ["Connected", "violet"],
  not_configured: ["Turned off", "neutral"], planned: ["Coming soon", "neutral"],
};

export default function IntegrationsPage() {
  const ai = useWsQuery<AIStatus>("ai");
  const connectors: {name: string; icon: typeof Plug; data: string; status: Status; note: string; href?: string}[] = [
    {name: "File upload", icon: FileUp, data: "Contracts, service reports and invoices", status: "available", note: "Drag in PDFs, Word files, images or text.", href: "/evidence"},
    {name: "Spreadsheet import", icon: FileSpreadsheet, data: "Sites, vendors, assets and contacts", status: "available", note: "Excel or CSV, with a preview before anything is saved.", href: "/directory"},
    {name: "AI assistant", icon: Sparkles, data: "Reads documents, explains issues, drafts emails", status: ai.data?.ready === false ? "planned" : "available",
      note: ai.data?.ready === false ? "Temporarily unavailable — everything else keeps working." : "Included with your plan."},
    {name: "Vendor email", icon: Send, data: "Sends approved follow-ups to vendors", status: "sandbox", note: "Test mode: messages are recorded, not delivered."},
    {name: "Email forwarding address", icon: Inbox, data: "Forward vendor reports straight in", status: "planned", note: "A private address for each workspace."},
    {name: "Gmail", icon: Mail, data: "Read reports from a chosen label", status: "planned", note: "Read-only access to the folders you pick."},
    {name: "Microsoft Outlook", icon: Mail, data: "Read reports from a chosen folder", status: "planned", note: "Read-only access to the folders you pick."},
    {name: "Google Drive & SharePoint", icon: Cloud, data: "Pick up documents from shared folders", status: "planned", note: "Read-only."},
    {name: "Maintenance systems (CMMS)", icon: Wrench, data: "Work orders and visit check-ins", status: "planned", note: "ServiceChannel, MaintainX and similar."},
    {name: "Accounting", icon: Server, data: "Bills, credit notes and payment status", status: "planned", note: "Zoho Books, QuickBooks, Tally. Spreadsheet export works today."},
    {name: "Slack & Teams", icon: MessageSquare, data: "Team notifications", status: "planned", note: "Links to issues, never confidential files."},
  ];
  return (
    <div className="mx-auto max-w-[1440px]">
      <PageHeader title="Integrations" description="Connect the tools you already use. You can start today with file upload and spreadsheets — no integration required." />
      <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
        {connectors.map((c) => {
          const [label, tone] = STATUS[c.status];
          const body = (
            <Card className={cx("h-full p-4 transition-colors", c.href && "hover:border-line-strong", c.status === "planned" && "opacity-80")}>
              <div className="flex items-start justify-between gap-2">
                <span className="flex size-9 items-center justify-center rounded-lg bg-surface-2 text-muted"><c.icon className="size-4" aria-hidden /></span>
                <Badge tone={tone}>{label}</Badge>
              </div>
              <h2 className="mt-3 text-sm font-semibold text-ink">{c.name}</h2>
              <p className="text-xs text-muted">{c.data}</p>
            </Card>
          );
          return c.href ? <Link key={c.name} href={c.href}>{body}</Link> : <div key={c.name}>{body}</div>;
        })}
      </div>
    </div>
  );
}
