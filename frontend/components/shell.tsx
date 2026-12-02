"use client";
import {useMutation, useQueryClient} from "@tanstack/react-query";
import {Command} from "cmdk";
import {
  Activity, BarChart3, Bot, Building2, CalendarClock, ChevronsUpDown, FileCheck2, FileText, Inbox, LayoutDashboard,
  LogOut, Menu, Siren, Users, Monitor, Moon, PanelLeftClose, PanelLeft, Plug, Receipt, Search, Send, Settings, Sparkles, Sun, X,
} from "lucide-react";
import {AnimatePresence, motion} from "motion/react";
import Link from "next/link";
import {usePathname, useRouter} from "next/navigation";
import type {ReactNode} from "react";
import {useEffect, useRef, useState} from "react";
import {Dialog, DropdownMenu} from "radix-ui";
import {api, errorMessage} from "@/lib/api";
import {plural, relative} from "@/lib/format";
import type {AIResult, AIStatus, Overview} from "@/lib/types";
import {useSwitchWorkspace, useWorkspace, useWsQuery} from "@/lib/workspace";
import {useTheme} from "./providers";
import {Badge, Button, cx, Drawer, IconButton, Tip} from "./ui";

const NAV = [
  {href: "/overview", label: "Overview", icon: LayoutDashboard},
  {href: "/issues", label: "Issues", icon: Inbox},
  {href: "/contracts", label: "Contracts", icon: FileText},
  {href: "/obligations", label: "Obligations", icon: CalendarClock},
  {href: "/evidence", label: "Evidence", icon: FileCheck2},
  {href: "/work-orders", label: "Work orders", icon: Siren},
  {href: "/invoices", label: "Invoices", icon: Receipt},
  {href: "/directory", label: "Assets & vendors", icon: Building2},
  {href: "/reports", label: "Reports", icon: BarChart3},
  {href: "/activity", label: "Agent activity", icon: Activity},
  {href: "/team", label: "Team", icon: Users, manage: true},
  {href: "/integrations", label: "Integrations", icon: Plug},
  {href: "/settings", label: "Settings", icon: Settings},
];

export function Brand({compact}: {compact?: boolean}) {
  return (
    <div className="flex items-center gap-2.5">
      <span className="relative flex size-7 items-center justify-center rounded-lg bg-[linear-gradient(140deg,#0b7a68,#14b8a6_55%,#6d4ed8)] shadow-[0_4px_14px_-4px_rgb(20_184_166/.6)]">
        <svg viewBox="0 0 24 24" className="size-4 text-white" fill="none" stroke="currentColor" strokeWidth="2.2" aria-hidden>
          <path d="M12 3l7 3v5c0 4.5-3 8.2-7 10-4-1.8-7-5.5-7-10V6z" strokeLinejoin="round" />
          <path d="M8.5 12.2l2.3 2.3 4.7-4.8" strokeLinecap="round" strokeLinejoin="round" />
        </svg>
      </span>
      {!compact && <span className="text-[15px] font-semibold tracking-tight text-ink">OpsSentinel</span>}
    </div>
  );
}

function NavLinks({collapsed, onNavigate}: {collapsed?: boolean; onNavigate?: () => void}) {
  const pathname = usePathname();
  const {data} = useWsQuery<Overview>("overview", {refetchInterval: 60_000});
  const {capabilities} = useWorkspace();
  const items = NAV.filter((n) => !("manage" in n) || capabilities["team.manage"] === "all");
  const counts: Record<string, number | undefined> = {"/issues": data?.kpis.open_cases.value};
  return (
    <nav aria-label="Primary" className="space-y-0.5">
      {items.map(({href, label, icon: Icon}) => {
        const active = pathname === href || pathname.startsWith(href + "/");
        const link = (
          <Link key={href} href={href} onClick={onNavigate} aria-current={active ? "page" : undefined}
            className={cx("group relative flex h-9 items-center gap-3 rounded-lg px-2.5 text-[13.5px] font-medium transition-colors",
              active ? "bg-surface-2 text-ink" : "text-muted hover:bg-surface-2/70 hover:text-ink", collapsed && "justify-center px-0")}>
            {active && <motion.span layoutId="nav-active" className="absolute inset-y-1.5 left-0 w-[3px] rounded-full bg-accent" transition={{duration: 0.18}} />}
            <Icon className={cx("size-[18px] shrink-0", active ? "text-accent" : "")} aria-hidden />
            {!collapsed && <span className="flex-1 truncate">{label}</span>}
            {!collapsed && counts[href] ? <span className="num rounded-md bg-warning-soft px-1.5 text-[11px] font-semibold text-warning">{counts[href]}</span> : null}
          </Link>
        );
        return collapsed ? <Tip key={href} label={label}>{link}</Tip> : link;
      })}
    </nav>
  );
}

function SentinelStatus({collapsed}: {collapsed?: boolean}) {
  const {data} = useWsQuery<Overview>("overview", {refetchInterval: 60_000});
  const agent = data?.agent;
  const paused = agent?.monitoring_paused;
  const failed = agent?.last_run_status === "failed";
  const tone = paused || failed ? "text-warning" : "text-accent";
  const label = !agent ? "Connecting…" : paused ? "Monitoring paused" : failed ? "Last check failed" : agent.last_run_at ? "Monitoring live" : "Not yet checked";
  const detail = agent?.last_run_at ? `Last check ${relative(agent.last_run_at)} · ${plural(agent.contracts_monitored, "contract")}` : "Waiting for the first sweep";
  return (
    <Link href="/activity" className={cx("block rounded-xl border border-line bg-surface-2/60 p-3 transition-colors hover:border-line-strong", collapsed && "p-2")}>
      <div className="flex items-center gap-2.5">
        <span className={cx("relative inline-flex size-2.5 rounded-full bg-current", tone, !paused && !failed && "pulse-dot")} aria-hidden />
        {!collapsed && <div className="min-w-0">
          <div className="text-[12.5px] font-semibold text-ink">{label}</div>
          <div className="truncate text-[11px] text-muted">{detail}</div>
        </div>}
      </div>
      {!collapsed && !paused && <div className="scan-line mt-2.5 h-px w-full opacity-60" aria-hidden />}
    </Link>
  );
}

function WorkspaceMenu() {
  const {workspace, workspaces, session} = useWorkspace();
  const switcher = useSwitchWorkspace();
  const router = useRouter();
  const client = useQueryClient();
  const logout = useMutation({
    mutationFn: () => api("logout", {method: "POST", body: {}}),
    onSuccess: () => {
      client.clear();
      router.replace("/login");
    },
  });
  return (
    <DropdownMenu.Root>
      <DropdownMenu.Trigger asChild>
        <button className="flex h-9 min-w-0 items-center gap-2 rounded-lg border border-line bg-surface px-2.5 text-left text-[13px] hover:bg-surface-2" aria-label="Workspace and account">
          <span className="flex size-5 shrink-0 items-center justify-center rounded-md bg-accent-soft text-[11px] font-bold text-accent">{workspace.name[0]}</span>
          <span className="hidden min-w-0 truncate font-medium text-ink sm:block sm:max-w-[220px]">{workspace.name}</span>
          <ChevronsUpDown className="size-3.5 shrink-0 text-faint" aria-hidden />
        </button>
      </DropdownMenu.Trigger>
      <DropdownMenu.Portal>
        <DropdownMenu.Content align="start" sideOffset={6} className="surface-entrance z-50 w-72 rounded-xl border border-line bg-surface p-1.5 shadow-pop">
          <DropdownMenu.Label className="px-2 py-1.5 text-[11px] font-medium uppercase tracking-wide text-faint">Workspaces</DropdownMenu.Label>
          {workspaces.map((w) => (
            <DropdownMenu.Item key={w.id} onSelect={() => w.id !== workspace.id && switcher.mutate(w.id)}
              className={cx("flex cursor-pointer items-center gap-2 rounded-lg px-2 py-2 text-sm outline-none data-[highlighted]:bg-surface-2", w.id === workspace.id && "font-semibold")}>
              <span className="flex size-5 items-center justify-center rounded-md bg-surface-3 text-[11px] font-bold">{w.name[0]}</span>
              <span className="truncate">{w.name}</span>
            </DropdownMenu.Item>
          ))}
          <DropdownMenu.Item onSelect={() => router.push("/setup?new=1")} className="cursor-pointer rounded-lg px-2 py-2 text-sm text-accent outline-none data-[highlighted]:bg-surface-2">+ Create workspace</DropdownMenu.Item>
          <DropdownMenu.Separator className="my-1 h-px bg-line" />
          <div className="px-2 py-1.5 text-xs text-muted">Signed in as <span className="font-medium text-ink">{session.name ?? session.username}</span></div>
          <DropdownMenu.Item onSelect={() => router.push("/account/password")} className="cursor-pointer rounded-lg px-2 py-2 text-sm outline-none data-[highlighted]:bg-surface-2">Change password</DropdownMenu.Item>
          <DropdownMenu.Item onSelect={() => logout.mutate()} className="flex cursor-pointer items-center gap-2 rounded-lg px-2 py-2 text-sm outline-none data-[highlighted]:bg-surface-2">
            <LogOut className="size-4" aria-hidden /> Sign out
          </DropdownMenu.Item>
        </DropdownMenu.Content>
      </DropdownMenu.Portal>
    </DropdownMenu.Root>
  );
}

function ThemeToggle() {
  const {theme, setTheme} = useTheme();
  const next = theme === "light" ? "dark" : theme === "dark" ? "system" : "light";
  const Icon = theme === "light" ? Sun : theme === "dark" ? Moon : Monitor;
  return <IconButton label={`Theme: ${theme} (switch to ${next})`} onClick={() => setTheme(next)}><Icon className="size-4" aria-hidden /></IconButton>;
}

type SearchResult = {type: string; id: string; title: string; subtitle: string; href: string};

function CommandPalette({open, setOpen, openAsk}: {open: boolean; setOpen: (v: boolean) => void; openAsk: (q?: string) => void}) {
  const router = useRouter();
  const {ws, workspace} = useWorkspace();
  const [query, setQuery] = useState("");
  const [results, setResults] = useState<SearchResult[]>([]);
  useEffect(() => {
    if (query.trim().length < 2) {
      setResults([]);
      return;
    }
    const controller = new AbortController();
    const timer = setTimeout(() => {
      api<{results: SearchResult[]}>(ws(`search?q=${encodeURIComponent(query)}`), {signal: controller.signal})
        .then((r) => setResults(r.results)).catch(() => {});
    }, 180);
    return () => {
      clearTimeout(timer);
      controller.abort();
    };
  }, [query, ws, workspace.id]);
  const go = (href: string) => {
    setOpen(false);
    setQuery("");
    router.push(href);
  };
  const item = "flex cursor-pointer items-center gap-3 rounded-lg px-3 py-2.5 text-sm text-ink aria-selected:bg-surface-2";
  return (
    <Dialog.Root open={open} onOpenChange={setOpen}>
      <Dialog.Portal>
        <Dialog.Overlay className="overlay-entrance fixed inset-0 z-40 bg-black/40 backdrop-blur-sm" />
        <Dialog.Content className="surface-entrance fixed left-1/2 top-[12vh] z-50 w-[calc(100vw-32px)] max-w-xl -translate-x-1/2 overflow-hidden rounded-2xl border border-line bg-surface shadow-pop">
          <Dialog.Title className="sr-only">Search and commands</Dialog.Title>
          <Dialog.Description className="sr-only">Search records you can access, or jump to a page.</Dialog.Description>
          <Command shouldFilter={false} label="Search and commands">
            <div className="flex items-center gap-2 border-b border-line px-4">
              <Search className="size-4 text-faint" aria-hidden />
              <Command.Input value={query} onValueChange={setQuery} placeholder="Search assets, contracts, issues, invoices…"
                className="h-12 flex-1 bg-transparent text-[15px] text-ink outline-none placeholder:text-faint" />
              <span className="kbd">Esc</span>
            </div>
            <Command.List className="max-h-[52vh] overflow-y-auto p-2">
              <Command.Empty className="px-3 py-6 text-center text-sm text-muted">No matching records you can access.</Command.Empty>
              {query.trim().length >= 3 && (
                <Command.Group heading="Ask" className="text-[11px] text-faint [&_[cmdk-group-heading]]:px-3 [&_[cmdk-group-heading]]:py-1.5">
                  <Command.Item value={`ask-${query}`} onSelect={() => {
                    setOpen(false);
                    openAsk(query);
                  }} className={item}>
                    <Sparkles className="size-4 text-violet" aria-hidden /> Ask OpsSentinel: “{query}”
                  </Command.Item>
                </Command.Group>
              )}
              {results.length > 0 && (
                <Command.Group heading="Records" className="text-[11px] text-faint [&_[cmdk-group-heading]]:px-3 [&_[cmdk-group-heading]]:py-1.5">
                  {results.map((r) => (
                    <Command.Item key={`${r.type}-${r.id}`} value={`${r.type}-${r.id}`} onSelect={() => go(r.href)} className={item}>
                      <Badge>{r.type}</Badge>
                      <span className="min-w-0 flex-1 truncate">{r.title}</span>
                      <span className="truncate text-xs text-muted">{r.subtitle}</span>
                    </Command.Item>
                  ))}
                </Command.Group>
              )}
              <Command.Group heading="Go to" className="text-[11px] text-faint [&_[cmdk-group-heading]]:px-3 [&_[cmdk-group-heading]]:py-1.5">
                {NAV.filter((n) => !query || n.label.toLowerCase().includes(query.toLowerCase())).map(({href, label, icon: Icon}) => (
                  <Command.Item key={href} value={`nav-${href}`} onSelect={() => go(href)} className={item}>
                    <Icon className="size-4 text-muted" aria-hidden /> {label}
                  </Command.Item>
                ))}
              </Command.Group>
            </Command.List>
          </Command>
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}

type Answer = {answer: string; citations: string[]; confidence: string; model: string};

export function AskPanel({open, setOpen, initial}: {open: boolean; setOpen: (v: boolean) => void; initial?: string}) {
  const {ws} = useWorkspace();
  const status = useWsQuery<AIStatus>(open ? "ai" : null);
  const [question, setQuestion] = useState("");
  const [thread, setThread] = useState<{q: string; a?: Answer; error?: string}[]>([]);
  const ask = useMutation({
    mutationFn: (q: string) => api<AIResult<Answer>>(ws("ask"), {method: "POST", body: {question: q}}),
    onMutate: (q) => setThread((t) => [...t, {q}]),
    onSuccess: (result) => setThread((t) => t.map((entry, i) => i === t.length - 1
      ? result.ok ? {...entry, a: result} : {...entry, error: result.message} : entry)),
    onError: (error) => setThread((t) => t.map((entry, i) => i === t.length - 1 ? {...entry, error: errorMessage(error)} : entry)),
  });
  const sent = useRef<string | undefined>(undefined);
  useEffect(() => {
    if (open && initial && sent.current !== initial && status.data?.ready) {
      sent.current = initial;
      ask.mutate(initial);
    }
  }, [open, initial, status.data?.ready, ask]);
  const suggestions = ["What needs my attention this week?", "Which vendor has the most evidence gaps?", "Summarise potential overbilling and its basis."];
  return (
    <Drawer open={open} onOpenChange={setOpen} width="max-w-[520px]" title={<><Sparkles className="size-4 text-violet" aria-hidden /> Ask OpsSentinel <Badge tone="violet">Read-only</Badge></>}>
      <div className="flex h-full flex-col">
        <div className="flex-1 space-y-5 overflow-y-auto p-4">
          {status.data && !status.data.ready && (
            <div className="rounded-xl border border-warning/30 bg-warning-soft p-3 text-sm text-ink">
              <div className="font-semibold">The AI assistant is unavailable</div>
              <p className="mt-1 text-muted">{status.data.message}</p>
            </div>
          )}
          {thread.length === 0 && (
            <div className="rounded-xl border border-line bg-surface-2/60 p-4">
              <div className="flex items-center gap-2 text-sm font-semibold text-ink"><Bot className="size-4 text-violet" aria-hidden /> Grounded answers from your workspace</div>
              <p className="mt-1 text-sm text-muted">Answers use only records you can access and cite case numbers. The assistant cannot send messages, approve anything or change data.</p>
              <div className="mt-3 flex flex-wrap gap-2">
                {suggestions.map((s) => <button key={s} disabled={!status.data?.ready} onClick={() => ask.mutate(s)} className="rounded-full border border-line bg-surface px-3 py-1.5 text-xs text-ink hover:border-accent disabled:opacity-50">{s}</button>)}
              </div>
            </div>
          )}
          {thread.map((entry, i) => (
            <div key={i} className="space-y-2">
              <div className="ml-auto w-fit max-w-[85%] rounded-2xl rounded-br-md bg-accent px-3.5 py-2 text-sm text-accent-fg">{entry.q}</div>
              {!entry.a && !entry.error && <div className="flex items-center gap-2 text-sm text-muted"><span className="pulse-dot inline-block size-2 rounded-full bg-violet text-violet" /> Reading your workspace…</div>}
              {entry.error && <div role="alert" className="rounded-xl bg-danger-soft px-3 py-2 text-sm text-danger">{entry.error}</div>}
              {entry.a && (
                <motion.div initial={{opacity: 0, y: 4}} animate={{opacity: 1, y: 0}} className="rounded-2xl rounded-bl-md border border-line bg-surface-2/60 p-3.5">
                  <p className="whitespace-pre-wrap text-sm leading-relaxed text-ink">{entry.a.answer}</p>
                  <div className="mt-3 flex flex-wrap items-center gap-1.5 text-xs text-muted">
                    <Badge tone={entry.a.confidence === "grounded" ? "success" : entry.a.confidence === "partial" ? "warning" : "neutral"}>{{grounded: "Based on your records", partial: "Partly answered", not_in_context: "Not in your records"}[entry.a.confidence] ?? "Answer"}</Badge>
                    {entry.a.citations.map((c) => <Badge key={c}>{c}</Badge>)}
                  </div>
                </motion.div>
              )}
            </div>
          ))}
        </div>
        <form className="border-t border-line p-3" onSubmit={(e) => {
          e.preventDefault();
          if (question.trim().length >= 3) {
            ask.mutate(question.trim());
            setQuestion("");
          }
        }}>
          <div className="flex items-center gap-2 rounded-xl border border-line-strong bg-surface px-2 focus-within:border-accent">
            <input value={question} onChange={(e) => setQuestion(e.target.value)} disabled={!status.data?.ready}
              placeholder={status.data?.ready ? "Ask about contracts, issues, vendors…" : "AI assistant unavailable"}
              aria-label="Question" className="h-11 flex-1 bg-transparent px-1 text-sm text-ink outline-none placeholder:text-faint" />
            <IconButton label="Ask" type="submit" disabled={ask.isPending || !status.data?.ready}><Send className="size-4" aria-hidden /></IconButton>
          </div>
        </form>
      </div>
    </Drawer>
  );
}

export function AppShell({children}: {children: ReactNode}) {
  const [collapsed, setCollapsed] = useState(false);
  const [animate, setAnimate] = useState(false);
  const [mobile, setMobile] = useState(false);
  const [palette, setPalette] = useState(false);
  const [askOpen, setAskOpen] = useState(false);
  const [askInitial, setAskInitial] = useState<string>();
  const pathname = usePathname();
  useEffect(() => setMobile(false), [pathname]);
  useEffect(() => {
    try {
      setCollapsed(localStorage.getItem("opssentinel-nav") === "collapsed");
    } catch { /* default expanded */ }
    requestAnimationFrame(() => setAnimate(true));
    const onKey = (e: KeyboardEvent) => {
      const target = e.target as HTMLElement;
      const typing = target?.tagName === "INPUT" || target?.tagName === "TEXTAREA" || target?.isContentEditable;
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        setPalette((v) => !v);
      } else if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "j") {
        e.preventDefault();
        setAskOpen((v) => !v);
      } else if (!typing && e.key === "/" ) {
        e.preventDefault();
        setPalette(true);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);
  const toggle = () => setCollapsed((v) => {
    try {
      localStorage.setItem("opssentinel-nav", v ? "expanded" : "collapsed");
    } catch { /* ignore */ }
    return !v;
  });
  const openAsk = (q?: string) => {
    setAskInitial(q);
    setAskOpen(true);
  };
  return (
    <div className="flex min-h-dvh">
      <a href="#main" className="sr-only z-50 rounded bg-accent px-3 py-2 text-accent-fg focus:not-sr-only focus:fixed focus:left-3 focus:top-3">Skip to content</a>
      <div className={cx("hidden shrink-0 lg:block", animate && "transition-[width] duration-200",
        collapsed ? "w-[68px]" : "w-[244px]")}>
        <aside className="fixed inset-y-0 left-0 z-30 flex w-[inherit] flex-col border-r border-line bg-surface">
          <div className={cx("flex h-14 items-center border-b border-line", collapsed ? "justify-center" : "justify-between px-4")}>
            <Link href="/overview" aria-label="OpsSentinel overview"><Brand compact={collapsed} /></Link>
            {!collapsed && <IconButton label="Collapse sidebar" onClick={toggle}><PanelLeftClose className="size-4" aria-hidden /></IconButton>}
          </div>
          <div className="min-h-0 flex-1 overflow-y-auto overscroll-contain px-3 py-3"><NavLinks collapsed={collapsed} /></div>
          <div className="space-y-2 p-3">
            <SentinelStatus collapsed={collapsed} />
            {collapsed && <IconButton label="Expand sidebar" onClick={toggle} className="mx-auto flex"><PanelLeft className="size-4" aria-hidden /></IconButton>}
          </div>
        </aside>
      </div>

      <AnimatePresence>
        {mobile && (
          <Dialog.Root open onOpenChange={setMobile}>
            <Dialog.Portal>
              <Dialog.Overlay className="fixed inset-0 z-40 bg-black/40 lg:hidden" />
              <Dialog.Content asChild>
                <motion.div initial={{x: -280}} animate={{x: 0}} exit={{x: -280}} transition={{duration: 0.18}}
                  className="fixed inset-y-0 left-0 z-50 flex w-[272px] flex-col border-r border-line bg-surface lg:hidden">
                  <Dialog.Title className="sr-only">Navigation</Dialog.Title>
                  <Dialog.Description className="sr-only">Main navigation</Dialog.Description>
                  <div className="flex h-14 items-center justify-between border-b border-line px-4">
                    <Brand />
                    <Dialog.Close asChild><IconButton label="Close navigation"><X className="size-4" aria-hidden /></IconButton></Dialog.Close>
                  </div>
                  <div className="flex-1 overflow-y-auto p-3"><NavLinks onNavigate={() => setMobile(false)} /></div>
                  <div className="p-3"><SentinelStatus /></div>
                </motion.div>
              </Dialog.Content>
            </Dialog.Portal>
          </Dialog.Root>
        )}
      </AnimatePresence>

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-30 flex h-14 items-center gap-2 border-b border-line bg-bg/80 px-3 backdrop-blur-md sm:px-5">
          <span className="lg:hidden"><IconButton label="Open navigation" onClick={() => setMobile(true)}><Menu className="size-5" aria-hidden /></IconButton></span>
          <WorkspaceMenu />
          <button onClick={() => setPalette(true)} className="ml-1 hidden h-9 min-w-0 max-w-md flex-1 items-center gap-2 rounded-lg border border-line bg-surface px-3 text-[13px] text-faint transition-colors hover:border-line-strong md:flex">
            <Search className="size-4" aria-hidden /> <span className="truncate">Search or jump to…</span>
            <span className="kbd ml-auto">⌘K</span>
          </button>
          <div className="ml-auto flex items-center gap-1">
            <span className="md:hidden"><IconButton label="Search" onClick={() => setPalette(true)}><Search className="size-4" aria-hidden /></IconButton></span>
            <span className="hidden sm:block"><Button variant="ai" size="sm" onClick={() => openAsk()} icon={<Sparkles className="size-4" aria-hidden />}>
              Ask <span className="rounded bg-white/20 px-1 text-[10px]">⌘J</span>
            </Button></span>
            <span className="sm:hidden"><IconButton label="Ask OpsSentinel" onClick={() => openAsk()}><Sparkles className="size-4 text-violet" aria-hidden /></IconButton></span>
            <ThemeToggle />
          </div>
        </header>
        <main id="main" className="ambient min-w-0 flex-1 px-4 pb-16 pt-6 sm:px-6 lg:px-8">{children}</main>
      </div>
      <CommandPalette open={palette} setOpen={setPalette} openAsk={openAsk} />
      <AskPanel open={askOpen} setOpen={setAskOpen} initial={askInitial} />
    </div>
  );
}

export function ShellSkeleton() {
  return (
    <div className="flex min-h-dvh items-center justify-center" role="status" aria-label="Loading workspace">
      <div className="flex flex-col items-center gap-4">
        <Brand />
        <div className="h-0.5 w-40 overflow-hidden rounded-full bg-surface-3"><div className="scan-line h-full w-full" /></div>
      </div>
    </div>
  );
}
