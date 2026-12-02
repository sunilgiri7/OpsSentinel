// Business-language labels. Internal codes (rule IDs, enums, schedule kinds) never reach the screen directly.

export const RULE_LABEL: Record<string, string> = {
  "R-PM-01": "Missing service reports",
  "R-PM-02": "Incomplete service reports",
  "R-PM-03": "Site confirmation pending",
  "R-SLA-01": "Response time",
  "R-REN-00": "Renewal terms unclear",
  "R-REN-01": "Renewal deadline",
  "R-SYNC-01": "Data source delayed",
  "R-BILL-00": "Invoice totals don't add up",
  "R-BILL-01": "Possible duplicate invoice",
  "R-BILL-02": "Contract fee check",
  "R-BILL-03": "Included part billed",
  "R-BILL-04": "Billed without service proof",
};
export const ruleLabel = (rule: string) => RULE_LABEL[rule] ?? "Exception";

export const CATEGORY_LABEL: Record<string, string> = {base_fee: "Contract fee", part: "Spare part", labour: "Labour", extra: "Additional work", other: "Other"};
export const categoryLabel = (c: string) => CATEGORY_LABEL[c] ?? c;

const SCHEDULE: Record<string, string> = {
  calendar_week: "Once every week", calendar_quarter: "Once every calendar quarter", calendar_month: "Once every month", annual: "Once a year",
  every_n_months: "Every few months", fixed_dates: "On fixed dates", needs_review: "Unclear — please confirm",
};
const EVENT: Record<string, string> = {arrived: "arrival on site", acknowledged: "acknowledgement", restored: "restoration"};

export function periodLabel(key: string) {
  if (/^\d{4}-Q\d$/.test(key)) return `Q${key.slice(-1)} ${key.slice(0, 4)}`;
  if (/^\d{4}-\d{2}$/.test(key)) return new Date(`${key}-01T00:00:00`).toLocaleString("en", {month: "short", year: "numeric"});
  if (key.startsWith("P") && key.includes(":")) return `From ${new Date(`${key.split(":")[1]}T00:00:00`).toLocaleDateString("en-IN", {day: "numeric", month: "short", year: "numeric"})}`;
  if (/^\d{4}-\d{2}-\d{2}$/.test(key)) return new Date(`${key}T00:00:00`).toLocaleDateString("en-IN", {day: "numeric", month: "short", year: "numeric"});
  return key;
}

export function describeSchedule(schedule: Record<string, unknown>) {
  const kind = String(schedule.kind ?? "");
  let text = SCHEDULE[kind] ?? "Schedule to confirm";
  if (kind === "every_n_months" && schedule.months) text = `Every ${schedule.months} months`;
  if (schedule.grace_days) text += ` · ${schedule.grace_days} days' grace`;
  return text;
}

export function describeSla(sla: Record<string, unknown>) {
  return `Within ${sla.hours} hours of a breakdown being reported (until ${EVENT[String(sla.end_event)] ?? "arrival on site"})`;
}

/** Human value for an extracted contract term. */
export function fieldValue(path: string, value: unknown): string | null {
  if (value === null || value === undefined || value === "") return null;
  if (path === "pm.frequency" && typeof value === "object") return describeSchedule(value as Record<string, unknown>);
  if (path === "sla.breakdown" && typeof value === "object") {
    const v = value as {hours?: number; clock?: string};
    return `Within ${v.hours} hours${v.clock === "business" ? " (business hours)" : ""}`;
  }
  if (path === "renewal.notice_days") return `${value} days before the term ends`;
  if (path === "proof.report_days") return `Within ${value} days of each visit`;
  if ((path === "term.start" || path === "term.end") && typeof value === "string") return new Date(`${value}T00:00:00`).toLocaleDateString("en-IN", {day: "numeric", month: "long", year: "numeric"});
  if (path.startsWith("price.")) return Number(value).toLocaleString("en-IN", {maximumFractionDigits: 2});
  if (Array.isArray(value)) return value.map((x) => typeof x === "object" && x ? `${(x as {code: string}).code} ${(x as {description?: string}).description ?? ""}`.trim() : String(x)).join(" · ");
  return String(value);
}

export const FEE_PERIOD: Record<string, string> = {calendar_month: "month", calendar_quarter: "quarter", annual: "year"};

export const MATCH_METHOD: Record<string, string> = {exact_id: "Matched by asset ID", alias: "Matched by another name", manual: "Linked by a reviewer"};
export const CHANNEL: Record<string, string> = {email: "Email", upload: "Upload", csv: "Spreadsheet", sample: "Sample"};
export const SCOPE: Record<string, string> = {asset: "for each covered asset", site: "for each covered site", contract: "for the whole contract"};
