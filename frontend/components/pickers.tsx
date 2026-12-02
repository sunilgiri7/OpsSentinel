"use client";
import {Command} from "cmdk";
import {Check, ChevronsUpDown} from "lucide-react";
import {Popover} from "radix-ui";
import {useMemo, useState} from "react";
import {cx} from "./ui";

export type Option = {value: string; label: string; hint?: string; keywords?: string};

/** Searchable single-select. Type part of a code or name (e.g. "in" → INR — Indian Rupee). */
export function Combobox({value, onChange, options, placeholder = "Select…", label, disabled, id}: {
  value: string; onChange: (value: string) => void; options: Option[]; placeholder?: string; label: string; disabled?: boolean; id?: string;
}) {
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState("");
  const selected = options.find((o) => o.value === value);
  const q = query.trim().toLowerCase();
  const filtered = useMemo(() => {
    if (!q) return options.slice(0, 200);
    const score = (o: Option) => {
      const v = o.value.toLowerCase(), l = o.label.toLowerCase(), k = (o.keywords ?? "").toLowerCase();
      if (v === q) return 0;
      if (v.startsWith(q)) return 1;
      if (l.split(/[\s,()·—/-]+/).some((w) => w.startsWith(q))) return 2;
      if (l.includes(q) || k.includes(q) || v.includes(q)) return 3;
      return 9;
    };
    return options.map((o) => [score(o), o] as const).filter(([s]) => s < 9).sort((a, b) => a[0] - b[0]).map(([, o]) => o).slice(0, 200);
  }, [options, q]);
  return (
    <Popover.Root open={open} onOpenChange={(o) => { setOpen(o); if (!o) setQuery(""); }}>
      <Popover.Trigger asChild disabled={disabled}>
        <button type="button" id={id} aria-label={label} aria-haspopup="listbox"
          className="field flex items-center justify-between gap-2 text-left disabled:cursor-not-allowed disabled:opacity-60">
          <span className={cx("truncate", !selected && "text-faint")}>{selected ? selected.label : value || placeholder}</span>
          <ChevronsUpDown className="size-4 shrink-0 text-faint" aria-hidden />
        </button>
      </Popover.Trigger>
      <Popover.Portal>
        <Popover.Content align="start" sideOffset={4} className="surface-entrance z-[60] w-[var(--radix-popover-trigger-width)] min-w-64 overflow-hidden rounded-xl border border-line bg-surface shadow-pop">
          <Command shouldFilter={false} label={label}>
            <Command.Input autoFocus value={query} onValueChange={setQuery} placeholder="Type to search…"
              className="h-10 w-full border-b border-line bg-transparent px-3 text-sm text-ink outline-none placeholder:text-faint" />
            <Command.List className="max-h-64 overflow-y-auto p-1">
              <Command.Empty className="px-3 py-4 text-center text-sm text-muted">No match</Command.Empty>
              {filtered.map((o) => (
                <Command.Item key={o.value} value={o.value} onSelect={() => { onChange(o.value); setOpen(false); setQuery(""); }}
                  className="flex cursor-pointer items-center gap-2 rounded-lg px-2.5 py-2 text-sm text-ink aria-selected:bg-surface-2">
                  <Check className={cx("size-4 shrink-0 text-accent", o.value === value ? "opacity-100" : "opacity-0")} aria-hidden />
                  <span className="min-w-0 flex-1 truncate">{o.label}</span>
                  {o.hint && <span className="shrink-0 text-xs text-faint">{o.hint}</span>}
                </Command.Item>
              ))}
            </Command.List>
          </Command>
        </Popover.Content>
      </Popover.Portal>
    </Popover.Root>
  );
}

const POPULAR_CURRENCIES = ["INR", "USD", "EUR", "GBP", "AED", "SGD", "AUD", "CAD", "SAR", "JPY"];
const FALLBACK_CURRENCIES = [...POPULAR_CURRENCIES, "CHF", "CNY", "HKD", "NZD", "QAR", "ZAR", "BDT", "LKR", "NPR", "MYR", "THB", "IDR", "PHP", "KWD", "OMR", "BHD"];

function supported(kind: "currency" | "timeZone"): string[] {
  try {
    return (Intl as unknown as {supportedValuesOf: (k: string) => string[]}).supportedValuesOf(kind);
  } catch {
    return kind === "currency" ? FALLBACK_CURRENCIES : ["Asia/Kolkata", "UTC", "Europe/London", "America/New_York", "Asia/Dubai", "Asia/Singapore"];
  }
}

export function useCurrencyOptions(): Option[] {
  return useMemo(() => {
    let names: Intl.DisplayNames | null = null;
    try { names = new Intl.DisplayNames(["en"], {type: "currency"}); } catch { /* old browser */ }
    const symbol = (code: string) => {
      try {
        return new Intl.NumberFormat("en", {style: "currency", currency: code, currencyDisplay: "narrowSymbol"}).formatToParts(0).find((p) => p.type === "currency")?.value;
      } catch { return undefined; }
    };
    const codes = [...new Set([...POPULAR_CURRENCIES, ...supported("currency")])];
    return codes.map((code) => {
      const name = names?.of(code) ?? code;
      const sym = symbol(code);
      return {value: code, label: `${code} — ${name}`, hint: sym && sym !== code ? sym : undefined, keywords: name};
    });
  }, []);
}

function offsetOf(zone: string) {
  try {
    return new Intl.DateTimeFormat("en", {timeZone: zone, timeZoneName: "shortOffset"}).formatToParts(new Date()).find((p) => p.type === "timeZoneName")?.value ?? "";
  } catch { return ""; }
}

export function useTimezoneOptions(): Option[] {
  return useMemo(() => {
    const zones = [...new Set(["Asia/Kolkata", ...supported("timeZone"), "UTC"])];
    return zones.map((zone) => {
      const parts = zone.split("/");
      const city = parts[parts.length - 1].replace(/_/g, " ");
      const region = parts.length > 1 ? parts[0] : "";
      const extra = zone === "Asia/Kolkata" ? "India" : "";
      return {value: zone, label: `${city}${region ? `, ${region}` : ""}${extra ? ` (${extra})` : ""}`, hint: offsetOf(zone), keywords: `${zone} ${extra} ${zone === "Asia/Kolkata" ? "IST Calcutta Mumbai Delhi Bengaluru Chennai" : ""}`};
    });
  }, []);
}

export const LANGUAGE_OPTIONS: Option[] = [
  {value: "en-IN", label: "English (India)", hint: "1,00,000 · 30/11/2026"},
  {value: "en-US", label: "English (United States)", hint: "100,000 · 11/30/2026"},
  {value: "en-GB", label: "English (United Kingdom)", hint: "100,000 · 30/11/2026"},
  {value: "en-AE", label: "English (UAE)"},
  {value: "en-SG", label: "English (Singapore)"},
  {value: "en", label: "English"},
  {value: "hi-IN", label: "Hindi (India)"},
];

export function CurrencyPicker(props: {value: string; onChange: (v: string) => void; disabled?: boolean}) {
  return <Combobox label="Currency" placeholder="Search currency" options={useCurrencyOptions()} {...props} />;
}

export function TimezonePicker(props: {value: string; onChange: (v: string) => void; disabled?: boolean}) {
  const value = props.value === "Asia/Calcutta" ? "Asia/Kolkata" : props.value;
  return <Combobox label="Time zone" placeholder="Search city" options={useTimezoneOptions()} {...props} value={value} />;
}

export function LanguagePicker(props: {value: string; onChange: (v: string) => void; disabled?: boolean}) {
  return <Combobox label="Language and number format" options={LANGUAGE_OPTIONS} {...props} />;
}
