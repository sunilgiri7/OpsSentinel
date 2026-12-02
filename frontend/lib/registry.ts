import {useQuery} from "@tanstack/react-query";
import {api} from "./api";
import type {Page, RegistryItem} from "./types";
import {useWorkspace} from "./workspace";

export async function fetchAll<T>(path: string): Promise<T[]> {
  const items: T[] = [];
  let cursor: string | null = null;
  const sep = path.includes("?") ? "&" : "?";
  do {
    const page: Page<T> = await api<Page<T>>(`${path}${sep}limit=100${cursor ? `&cursor=${cursor}` : ""}`);
    items.push(...page.items);
    cursor = page.next_cursor;
  } while (cursor && items.length < 5000);
  return items;
}

export function useRegistry(kind: "sites" | "vendors" | "assets" | "contacts", enabled = true) {
  const {workspace, ws} = useWorkspace();
  return useQuery({
    queryKey: [workspace.id, "registry", kind], enabled,
    queryFn: () => fetchAll<RegistryItem>(ws(kind)),
  });
}

/** Workspace defaults (currency, time zone). Shares its cache entry with the Settings page. */
export function useWorkspaceDefaults() {
  const {workspace, ws} = useWorkspace();
  return useQuery({queryKey: [workspace.id, "settings"], queryFn: () => api<{currency: string; timezone: string}>(ws("settings")), staleTime: 60_000});
}

export async function uploadDocument(ws: (p: string) => string, file: File, kind: string) {
  const form = new FormData();
  form.set("file", file);
  form.set("kind", kind);
  return api<{id: string; title: string; status: string; error: string; duplicate: boolean; page_count: number}>(ws("documents"), {method: "POST", body: form});
}
