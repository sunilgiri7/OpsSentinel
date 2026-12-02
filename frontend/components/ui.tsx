"use client";
import {clsx} from "clsx";
import {
  AlertTriangle, CircleCheck, CircleDashed, CircleDot, CircleHelp, CircleX, Clock, FileText, Loader2, Lock, Quote,
  RefreshCw, X,
} from "lucide-react";
import {Dialog as D, Tooltip as T} from "radix-ui";
import type {ButtonHTMLAttributes, ReactNode} from "react";
import {forwardRef} from "react";
import {errorMessage} from "@/lib/api";
import type {Severity, SourceRef} from "@/lib/types";

export const cx = clsx;

type Variant = "primary" | "secondary" | "ghost" | "danger" | "ai";
const variants: Record<Variant, string> = {
  primary: "bg-accent text-accent-fg hover:bg-accent-strong border-transparent shadow-[0_1px_0_rgb(255_255_255/0.15)_inset]",
  secondary: "bg-surface text-ink border-line-strong hover:bg-surface-2",
  ghost: "bg-transparent text-muted border-transparent hover:bg-surface-2 hover:text-ink",
  danger: "bg-danger-soft text-danger border-transparent hover:brightness-95",
  ai: "text-white border-transparent bg-[linear-gradient(135deg,#0b7a68,#5b3fd1)] hover:brightness-110 shadow-[0_6px_20px_-8px_rgb(91_63_209/.6)]",
};

export const Button = forwardRef<HTMLButtonElement, ButtonHTMLAttributes<HTMLButtonElement> & {
  variant?: Variant; size?: "sm" | "md"; busy?: boolean; icon?: ReactNode;
}>(function Button({variant = "secondary", size = "md", busy, icon, className, children, disabled, ...rest}, ref) {
  return (
    <button ref={ref} disabled={disabled || busy} aria-busy={busy || undefined}
      className={cx("inline-flex select-none items-center justify-center gap-2 whitespace-nowrap rounded-lg border font-medium transition-colors",
        "disabled:cursor-not-allowed disabled:opacity-55", size === "sm" ? "h-8 px-2.5 text-[13px]" : "h-9 px-3.5 text-sm",
        variants[variant], className)} {...rest}>
      {busy ? <Loader2 className="size-4 animate-spin" aria-hidden /> : icon}
      {children}
    </button>
  );
});

export function IconButton({label, children, className, ...rest}: ButtonHTMLAttributes<HTMLButtonElement> & {label: string}) {
  return (
    <Tip label={label}>
      <button aria-label={label} className={cx("inline-flex size-8 items-center justify-center rounded-lg text-muted transition-colors hover:bg-surface-2 hover:text-ink", className)} {...rest}>
        {children}
      </button>
    </Tip>
  );
}

export function Tip({label, children}: {label: ReactNode; children: ReactNode}) {
  return (
    <T.Root delayDuration={250}>
      <T.Trigger asChild>{children}</T.Trigger>
      <T.Portal>
        <T.Content sideOffset={6} className="z-50 max-w-xs rounded-md border border-line bg-surface px-2.5 py-1.5 text-xs text-ink shadow-pop">
          {label}
        </T.Content>
      </T.Portal>
    </T.Root>
  );
}

type Tone = "neutral" | "accent" | "info" | "success" | "warning" | "danger" | "violet";
const tones: Record<Tone, string> = {
  neutral: "bg-surface-2 text-muted border-line", accent: "bg-accent-soft text-accent border-transparent",
  info: "bg-info-soft text-info border-transparent", success: "bg-success-soft text-success border-transparent",
  warning: "bg-warning-soft text-warning border-transparent", danger: "bg-danger-soft text-danger border-transparent",
  violet: "bg-violet-soft text-violet border-transparent",
};

export function Badge({tone = "neutral", icon, children, className}: {tone?: Tone; icon?: ReactNode; children: ReactNode; className?: string}) {
  return (
    <span className={cx("inline-flex h-6 items-center gap-1.5 whitespace-nowrap rounded-full border px-2 text-xs font-medium", tones[tone], className)}>
      {icon}{children}
    </span>
  );
}

const severityTone: Record<Severity, Tone> = {critical: "danger", high: "danger", medium: "warning", low: "info"};
export function SeverityBadge({severity}: {severity: Severity}) {
  const Icon = severity === "low" ? CircleDot : AlertTriangle;
  return <Badge tone={severityTone[severity]} icon={<Icon className="size-3.5" aria-hidden />}>{severity[0].toUpperCase() + severity.slice(1)}</Badge>;
}

export function SeverityBar({severity}: {severity: Severity}) {
  const color = {critical: "bg-danger", high: "bg-danger", medium: "bg-warning", low: "bg-info"}[severity];
  return <span aria-hidden className={cx("w-[3px] shrink-0 self-stretch rounded-full", color)} />;
}

const stateMeta: Record<string, [Tone, typeof CircleDot]> = {
  open: ["warning", CircleDot], investigating: ["info", RefreshCw], awaiting_vendor: ["violet", Clock],
  awaiting_internal: ["violet", Clock], disputed: ["danger", AlertTriangle], resolved_verified: ["success", CircleCheck],
  waived: ["neutral", CircleDashed], false_positive: ["neutral", CircleX],
  scheduled: ["neutral", CircleDashed], due: ["info", Clock], fulfilled_documentary: ["accent", FileText],
  fulfilled_confirmed: ["success", CircleCheck], partial: ["warning", AlertTriangle], overdue_unverified: ["danger", AlertTriangle],
  cancelled: ["neutral", CircleX], missing: ["danger", CircleHelp], matched: ["accent", FileText], confirmed: ["success", CircleCheck],
  draft: ["neutral", CircleDashed], approved: ["success", CircleCheck], superseded: ["neutral", CircleX], active: ["success", CircleCheck],
  in_review: ["info", RefreshCw], expired: ["neutral", Clock], terminated: ["neutral", CircleX], suspended: ["warning", Clock],
  needs_review: ["warning", CircleHelp], partially: ["warning", CircleHelp], rejected: ["neutral", CircleX],
  imported: ["neutral", CircleDashed], review_required: ["warning", AlertTriangle], reviewed: ["success", CircleCheck],
  credit_pending: ["violet", Clock], closed: ["success", CircleCheck], sent: ["success", CircleCheck], blocked: ["danger", Lock],
  unknown: ["warning", CircleHelp], candidate: ["info", CircleHelp], accepted: ["accent", CircleCheck],
  known: ["info", CircleDot], ambiguous: ["danger", AlertTriangle], corrected: ["success", CircleCheck],
};

export function StatusBadge({state, label}: {state: string; label?: string}) {
  const [tone, Icon] = stateMeta[state] ?? ["neutral", CircleDot];
  return <Badge tone={tone} icon={<Icon className="size-3.5" aria-hidden />}>{label ?? state.replace(/_/g, " ").replace(/^./, (c) => c.toUpperCase())}</Badge>;
}

export function Card({children, className, ...rest}: {children: ReactNode; className?: string} & React.HTMLAttributes<HTMLDivElement>) {
  return <div className={cx("card", className)} {...rest}>{children}</div>;
}

export function SectionTitle({title, action, hint}: {title: ReactNode; action?: ReactNode; hint?: ReactNode}) {
  return (
    <div className="mb-3 flex items-end justify-between gap-3">
      <div>
        <h2 className="text-[15px] font-semibold text-ink">{title}</h2>
        {hint && <p className="mt-0.5 text-xs text-muted">{hint}</p>}
      </div>
      {action}
    </div>
  );
}

export function PageHeader({title, description, actions, eyebrow}: {title: ReactNode; description?: ReactNode; actions?: ReactNode; eyebrow?: ReactNode}) {
  return (
    <header className="mb-6 flex flex-wrap items-end justify-between gap-4">
      <div className="min-w-0">
        {eyebrow && <div className="mb-1.5 text-xs font-medium text-muted">{eyebrow}</div>}
        <h1 className="text-[22px] font-semibold leading-tight text-ink sm:text-2xl">{title}</h1>
        {description && <p className="mt-1 max-w-2xl text-sm text-muted">{description}</p>}
      </div>
      {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
    </header>
  );
}

export function Skeleton({className}: {className?: string}) {
  return <div className={cx("skeleton", className)} aria-hidden />;
}

export function LoadingRows({rows = 5}: {rows?: number}) {
  return (
    <div className="space-y-2 p-4" role="status" aria-label="Loading">
      {Array.from({length: rows}, (_, i) => <Skeleton key={i} className="h-11 w-full" />)}
    </div>
  );
}

export function EmptyState({icon, title, children, action}: {icon?: ReactNode; title: string; children?: ReactNode; action?: ReactNode}) {
  return (
    <div className="flex flex-col items-center justify-center px-6 py-14 text-center">
      {icon && <div className="mb-3 flex size-11 items-center justify-center rounded-xl bg-surface-2 text-muted">{icon}</div>}
      <h3 className="text-sm font-semibold text-ink">{title}</h3>
      {children && <p className="mt-1 max-w-sm text-sm text-muted">{children}</p>}
      {action && <div className="mt-4">{action}</div>}
    </div>
  );
}

export function ErrorState({error, retry}: {error: unknown; retry?: () => void}) {
  return (
    <div role="alert" className="flex flex-col items-center px-6 py-12 text-center">
      <div className="mb-3 flex size-11 items-center justify-center rounded-xl bg-danger-soft text-danger"><AlertTriangle className="size-5" aria-hidden /></div>
      <h3 className="text-sm font-semibold text-ink">Couldn&apos;t load this view</h3>
      <p className="mt-1 max-w-sm text-sm text-muted">{errorMessage(error)}</p>
      {retry && <Button className="mt-4" size="sm" onClick={retry} icon={<RefreshCw className="size-4" aria-hidden />}>Retry</Button>}
    </div>
  );
}

export function InlineError({error}: {error: unknown}) {
  if (!error) return null;
  return <p role="alert" className="flex items-start gap-1.5 rounded-lg bg-danger-soft px-3 py-2 text-sm text-danger"><AlertTriangle className="mt-0.5 size-4 shrink-0" aria-hidden />{errorMessage(error)}</p>;
}

export function Field({label, hint, children, className}: {label: string; hint?: ReactNode; children: ReactNode; className?: string}) {
  return (
    <label className={cx("grid content-start gap-1.5 text-[13px] font-medium text-ink", className)}>
      {label}
      {children}
      {hint && <span className="text-xs font-normal text-muted">{hint}</span>}
    </label>
  );
}

export function Modal({open, onOpenChange, title, description, children, wide}: {
  open: boolean; onOpenChange: (open: boolean) => void; title: string; description?: ReactNode; children: ReactNode; wide?: boolean;
}) {
  return (
    <D.Root open={open} onOpenChange={onOpenChange}>
      <D.Portal>
        <D.Overlay className="overlay-entrance fixed inset-0 z-40 bg-black/40 backdrop-blur-[2px]" />
        <D.Content className={cx("surface-entrance fixed left-1/2 top-1/2 z-50 max-h-[90dvh] w-[calc(100vw-32px)] -translate-x-1/2 -translate-y-1/2 overflow-y-auto rounded-2xl border border-line bg-surface p-5 shadow-pop focus:outline-none",
          wide ? "max-w-3xl" : "max-w-lg")}>
          <div className="mb-4 flex items-start justify-between gap-4">
            <div>
              <D.Title className="text-base font-semibold text-ink">{title}</D.Title>
              {description ? <D.Description className="mt-1 text-sm text-muted">{description}</D.Description> : <D.Description className="sr-only">{title}</D.Description>}
            </div>
            <D.Close asChild><IconButton label="Close"><X className="size-4" aria-hidden /></IconButton></D.Close>
          </div>
          {children}
        </D.Content>
      </D.Portal>
    </D.Root>
  );
}

export function Drawer({open, onOpenChange, title, children, width = "max-w-[460px]"}: {
  open: boolean; onOpenChange: (open: boolean) => void; title: ReactNode; children: ReactNode; width?: string;
}) {
  return (
    <D.Root open={open} onOpenChange={onOpenChange}>
      <D.Portal>
        <D.Overlay className="overlay-entrance fixed inset-0 z-40 bg-black/30 backdrop-blur-[1px]" />
        <D.Content className={cx("drawer-entrance fixed inset-y-0 right-0 z-50 flex w-full flex-col border-l border-line bg-surface shadow-pop focus:outline-none", width)}>
          <div className="flex h-14 shrink-0 items-center justify-between border-b border-line px-4">
            <D.Title className="flex items-center gap-2 text-sm font-semibold text-ink">{title}</D.Title>
            <D.Description className="sr-only">Side panel</D.Description>
            <D.Close asChild><IconButton label="Close panel"><X className="size-4" aria-hidden /></IconButton></D.Close>
          </div>
          <div className="min-h-0 flex-1 overflow-y-auto">{children}</div>
        </D.Content>
      </D.Portal>
    </D.Root>
  );
}

export function SourceChip({source}: {source: SourceRef}) {
  return (
    <Tip label={<span className="block max-w-xs whitespace-pre-wrap">“{source.quote}”</span>}>
      <span tabIndex={0} className="inline-flex max-w-full cursor-help items-center gap-1 rounded-md border border-line bg-surface-2 px-1.5 py-0.5 text-[11.5px] text-muted hover:border-accent hover:text-accent">
        <Quote className="size-3 shrink-0" aria-hidden />
        <span className="truncate">{source.document ? `${source.document.replace(/\s*\(synthetic\)\.txt$/, "")} · ` : ""}p.{source.page}</span>
      </span>
    </Tip>
  );
}

export function Stat({label, value, sub}: {label: string; value: ReactNode; sub?: ReactNode}) {
  return (
    <div>
      <div className="text-xs text-muted">{label}</div>
      <div className="num mt-0.5 text-sm font-medium text-ink">{value}</div>
      {sub && <div className="text-xs text-faint">{sub}</div>}
    </div>
  );
}

export function Meter({value, max, tone = "accent", label}: {value: number; max: number; tone?: "accent" | "warning" | "danger" | "success"; label: string}) {
  const pct = max ? Math.min(100, Math.round((value / max) * 100)) : 0;
  const bar = {accent: "bg-accent", warning: "bg-warning", danger: "bg-danger", success: "bg-success"}[tone];
  return (
    <div role="meter" aria-label={label} aria-valuemin={0} aria-valuemax={max} aria-valuenow={value} className="h-1.5 w-full overflow-hidden rounded-full bg-surface-3">
      <div className={cx("h-full rounded-full transition-[width] duration-500", bar)} style={{width: `${pct}%`}} />
    </div>
  );
}

export function Tabs<T extends string>({tabs, value, onChange, label}: {tabs: {value: T; label: ReactNode; count?: number}[]; value: T; onChange: (v: T) => void; label: string}) {
  return (
    <div role="tablist" aria-label={label} className="flex gap-1 overflow-x-auto rounded-lg bg-surface-2 p-1 [scrollbar-width:none] [&::-webkit-scrollbar]:hidden">
      {tabs.map((tab) => (
        <button key={tab.value} role="tab" aria-selected={value === tab.value} onClick={() => onChange(tab.value)}
          className={cx("inline-flex h-7 shrink-0 items-center gap-1.5 rounded-md px-2.5 text-[13px] font-medium transition-colors",
            value === tab.value ? "bg-surface text-ink shadow-card" : "text-muted hover:text-ink")}>
          {tab.label}
          {tab.count !== undefined && <span className="num rounded bg-surface-3 px-1 text-[11px] text-muted">{tab.count}</span>}
        </button>
      ))}
    </div>
  );
}

export function ActorIcon({type}: {type: string}) {
  const styles: Record<string, string> = {human: "bg-info-soft text-info", rule: "bg-accent-soft text-accent", model: "bg-violet-soft text-violet", system: "bg-surface-3 text-muted"};
  const letter: Record<string, string> = {human: "P", rule: "R", model: "AI", system: "S"};
  return <span aria-label={type} className={cx("inline-flex size-6 shrink-0 items-center justify-center rounded-full text-[10px] font-semibold", styles[type] ?? styles.system)}>{letter[type] ?? "S"}</span>;
}
