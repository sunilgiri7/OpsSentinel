"use client";
import {useMutation, useQuery, useQueryClient} from "@tanstack/react-query";
import {usePathname, useRouter} from "next/navigation";
import type {ReactNode} from "react";
import {createContext, useContext, useEffect, useRef} from "react";
import {api} from "./api";
import type {Capabilities, Page, Session, Workspace} from "./types";

type Ctx = {
  session: Session; workspace: Workspace; workspaces: Workspace[]; capabilities: Capabilities;
  ws: (path: string) => string; can: (capability: string) => boolean;
};
const WorkspaceContext = createContext<Ctx | null>(null);

export function useWorkspace() {
  const ctx = useContext(WorkspaceContext);
  if (!ctx) throw new Error("useWorkspace must be used inside the app shell");
  return ctx;
}

export function useSession() {
  return useQuery({queryKey: ["session"], queryFn: () => api<Session>("me"), staleTime: 30_000});
}

export function useWorkspaces(enabled: boolean) {
  return useQuery({queryKey: ["workspaces"], enabled, queryFn: () => api<Page<Workspace>>("workspaces?limit=100")});
}

export function useSwitchWorkspace() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (id: string) => api(`workspaces/${id}/switch`, {method: "POST", body: {}}),
    onSuccess: async () => {
      // Drop every cached record from the previous workspace before rendering the next one (spec §12.1).
      client.removeQueries({predicate: (q) => q.queryKey[0] !== "session" && q.queryKey[0] !== "workspaces"});
      await client.invalidateQueries({queryKey: ["session"]});
    },
  });
}

export function WorkspaceGate({children, fallback}: {children: ReactNode; fallback: ReactNode}) {
  const router = useRouter();
  const pathname = usePathname();
  const session = useSession();
  const authenticated = Boolean(session.data?.authenticated);
  const workspaces = useWorkspaces(authenticated);
  const selected = workspaces.data?.items.find((w) => w.id === session.data?.workspace);
  const capabilities = useQuery({
    queryKey: [selected?.id, "capabilities"], enabled: Boolean(selected),
    queryFn: () => api<{capabilities: Capabilities}>(`workspaces/${selected!.id}/capabilities`),
  });

  const switcher = useSwitchWorkspace();
  const autoSwitched = useRef(false);
  useEffect(() => {
    if (session.data && !authenticated) {
      router.replace(`/login?next=${encodeURIComponent(pathname)}`);
    } else if (session.data?.must_change_password) {
      router.replace("/account/password");
    } else if (workspaces.data && !selected && !autoSwitched.current) {
      const items = workspaces.data.items;
      if (!items.length) {
        router.replace("/setup");
        return;
      }
      autoSwitched.current = true;
      let last: string | null = null;
      try {
        last = localStorage.getItem("opssentinel-last-workspace");
      } catch { /* storage unavailable */ }
      // Reopen the last workspace (a per-browser convenience); the server still checks membership.
      switcher.mutate((items.find((w) => w.id === last) ?? items[0]).id, {onError: () => router.replace("/setup")});
    }
  }, [session.data, authenticated, workspaces.data, selected, router, pathname, switcher]);
  useEffect(() => {
    if (selected) {
      try {
        localStorage.setItem("opssentinel-last-workspace", selected.id);
      } catch { /* storage unavailable */ }
    }
  }, [selected]);

  if (!selected || !capabilities.data || !session.data) return <>{fallback}</>;
  const caps = capabilities.data.capabilities;
  const value: Ctx = {
    session: session.data, workspace: selected, workspaces: workspaces.data!.items, capabilities: caps,
    ws: (path) => `workspaces/${selected.id}/${path}`,
    can: (capability) => Boolean(caps[capability]),
  };
  return <WorkspaceContext.Provider value={value}>{children}</WorkspaceContext.Provider>;
}

/** Query helper whose cache key always includes the workspace (no cross-workspace cache reuse). */
export function useWsQuery<T>(path: string | null, opts: {refetchInterval?: number; enabled?: boolean} = {}) {
  const {workspace, ws} = useWorkspace();
  return useQuery({
    queryKey: [workspace.id, path], enabled: path !== null && opts.enabled !== false,
    queryFn: ({signal}) => api<T>(ws(path!), {signal}), refetchInterval: opts.refetchInterval,
  });
}
