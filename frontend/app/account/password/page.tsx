"use client";
import {useMutation, useQueryClient} from "@tanstack/react-query";
import {ArrowRight, KeyRound} from "lucide-react";
import Link from "next/link";
import {useRouter} from "next/navigation";
import {useEffect, useState} from "react";
import {toast} from "sonner";
import {Brand} from "@/components/shell";
import {Button, Field, InlineError} from "@/components/ui";
import {api} from "@/lib/api";
import {useSession} from "@/lib/workspace";

export default function PasswordPage() {
  const router = useRouter();
  const client = useQueryClient();
  const session = useSession();
  const [form, setForm] = useState({current_password: "", new_password: "", confirm: ""});
  const [mismatch, setMismatch] = useState(false);
  useEffect(() => {
    if (session.data && !session.data.authenticated) router.replace("/login?next=/account/password");
  }, [session.data, router]);
  const change = useMutation({
    mutationFn: () => api("me/password", {method: "POST", body: {current_password: form.current_password, new_password: form.new_password}}),
    onSuccess: async () => { await client.invalidateQueries({queryKey: ["session"]}); toast.success("Password updated."); router.replace("/overview"); },
  });
  const firstTime = session.data?.must_change_password;
  return (
    <main className="ambient flex min-h-dvh items-center justify-center p-6">
      <div className="w-full max-w-sm">
        <div className="mb-8"><Brand /></div>
        <h1 className="flex items-center gap-2 text-xl font-semibold text-ink"><KeyRound className="size-5 text-accent" aria-hidden /> {firstTime ? "Choose your password" : "Change password"}</h1>
        <p className="mb-5 mt-1 text-sm text-muted">{firstTime ? `Welcome${session.data?.name ? `, ${session.data.name.split(" ")[0]}` : ""}. Replace your temporary password to continue.` : "Use at least 10 characters. Avoid common words and personal details."}</p>
        <form className="grid gap-4" onSubmit={(e) => {
          e.preventDefault();
          if (form.new_password !== form.confirm) { setMismatch(true); return; }
          setMismatch(false);
          change.mutate();
        }}>
          <Field label={firstTime ? "Temporary password" : "Current password"}><input type="password" className="field" required autoComplete="current-password" value={form.current_password} onChange={(e) => setForm({...form, current_password: e.target.value})} /></Field>
          <Field label="New password" hint="At least 10 characters"><input type="password" className="field" required minLength={10} autoComplete="new-password" value={form.new_password} onChange={(e) => setForm({...form, new_password: e.target.value})} /></Field>
          <Field label="Confirm new password"><input type="password" className="field" required autoComplete="new-password" value={form.confirm} onChange={(e) => setForm({...form, confirm: e.target.value})} /></Field>
          {mismatch && <InlineError error={new Error("The new passwords don't match.")} />}
          <InlineError error={change.error} />
          <Button variant="primary" busy={change.isPending} icon={<ArrowRight className="size-4" aria-hidden />}>Save password</Button>
          {!firstTime && <Link href="/overview" className="text-center text-sm text-muted hover:text-ink">Cancel</Link>}
        </form>
      </div>
    </main>
  );
}
