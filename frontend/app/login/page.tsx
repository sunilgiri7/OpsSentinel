"use client";
import {useMutation, useQueryClient} from "@tanstack/react-query";
import {ArrowRight, Bot, CalendarCheck2, FileSearch, ShieldCheck} from "lucide-react";
import {motion} from "motion/react";
import {useRouter, useSearchParams} from "next/navigation";
import {Suspense, useEffect, useState} from "react";
import {Brand} from "@/components/shell";
import {Button, Field, InlineError} from "@/components/ui";
import {api} from "@/lib/api";
import {useSession} from "@/lib/workspace";

const POINTS = [
  {icon: FileSearch, title: "Contracts become obligations", text: "Every visit, SLA and included part cited to its clause."},
  {icon: CalendarCheck2, title: "Evidence reconciled continuously", text: "Missing reports surface before you approve the bill."},
  {icon: ShieldCheck, title: "Invoices checked against terms", text: "Potential, confirmed and realized value kept separate."},
  {icon: Bot, title: "AI that proposes — people decide", text: "Every vendor message needs exact-content approval."},
];

function LoginForm() {
  const router = useRouter();
  const params = useSearchParams();
  const client = useQueryClient();
  const session = useSession();
  const [form, setForm] = useState({username: "", password: ""});
  const next = params.get("next");
  const target = next && next.startsWith("/") && !next.startsWith("//") ? next : "/overview";
  useEffect(() => {
    if (session.data?.authenticated) router.replace(target);
  }, [session.data, router, target]);
  const login = useMutation({
    mutationFn: async () => {
      await api("me");
      return api("login", {method: "POST", body: form});
    },
    onSuccess: async () => {
      await client.invalidateQueries();
      router.replace(target);
    },
  });
  return (
    <form className="grid gap-4" onSubmit={(e) => {
      e.preventDefault();
      login.mutate();
    }}>
      <Field label="Username">
        <input className="field" autoComplete="username" required value={form.username} onChange={(e) => setForm({...form, username: e.target.value})} />
      </Field>
      <Field label="Password">
        <input className="field" type="password" autoComplete="current-password" required value={form.password} onChange={(e) => setForm({...form, password: e.target.value})} />
      </Field>
      {login.isError && <InlineError error={(login.error as Error & {status?: number}).message === "Insufficient access." ? new Error("Incorrect username or password.") : login.error} />}
      <Button variant="primary" busy={login.isPending} className="h-10 w-full" icon={<ArrowRight className="size-4" aria-hidden />}>Sign in</Button>
    </form>
  );
}

export default function LoginPage() {
  return (
    <main className="grid min-h-dvh lg:grid-cols-[1.05fr_1fr]">
      <section className="relative hidden overflow-hidden border-r border-line bg-[#071613] p-10 text-white lg:flex lg:flex-col">
        <div aria-hidden className="absolute inset-0 bg-[radial-gradient(800px_400px_at_10%_0%,rgba(52,211,176,.25),transparent_60%),radial-gradient(700px_500px_at_100%_100%,rgba(109,78,216,.28),transparent_60%)]" />
        <div aria-hidden className="absolute inset-0 opacity-[0.07] [background-image:linear-gradient(rgba(255,255,255,.6)_1px,transparent_1px),linear-gradient(90deg,rgba(255,255,255,.6)_1px,transparent_1px)] [background-size:44px_44px]" />
        <div className="relative [&_span.text-ink]:text-white"><Brand /></div>
        <div className="relative mt-auto max-w-lg">
          <motion.h1 initial={{opacity: 0, y: 8}} animate={{opacity: 1, y: 0}} transition={{duration: 0.4}} className="text-4xl font-semibold leading-[1.1] tracking-tight">
            Know you&apos;re getting the maintenance you pay for.
          </motion.h1>
          <p className="mt-4 text-[15px] text-white/70">An always-on assurance layer over your contracts, service evidence and vendor bills — explainable, source-cited and human-approved.</p>
          <ul className="mt-8 grid gap-4">
            {POINTS.map(({icon: Icon, title, text}, i) => (
              <motion.li key={title} initial={{opacity: 0, x: -8}} animate={{opacity: 1, x: 0}} transition={{delay: 0.1 + i * 0.07}} className="flex gap-3">
                <span className="flex size-9 shrink-0 items-center justify-center rounded-xl border border-white/10 bg-white/5"><Icon className="size-4 text-[#5ee3c6]" aria-hidden /></span>
                <span><span className="block text-sm font-medium">{title}</span><span className="text-sm text-white/60">{text}</span></span>
              </motion.li>
            ))}
          </ul>
        </div>
      </section>
      <section className="flex items-center justify-center p-6">
        <div className="w-full max-w-sm">
          <div className="mb-8 lg:hidden"><Brand /></div>
          <h2 className="text-2xl font-semibold text-ink">Sign in</h2>
          <p className="mb-6 mt-1 text-sm text-muted">Open your facilities assurance workspace.</p>
          <Suspense fallback={null}><LoginForm /></Suspense>
        </div>
      </section>
    </main>
  );
}
