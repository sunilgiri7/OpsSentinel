"use client";
import type {ReactNode} from "react";
import {Suspense} from "react";
import {AppShell, ShellSkeleton} from "@/components/shell";
import {WorkspaceGate} from "@/lib/workspace";

export default function AppLayout({children}: {children: ReactNode}) {
  return (
    <WorkspaceGate fallback={<ShellSkeleton />}>
      <AppShell><Suspense fallback={null}>{children}</Suspense></AppShell>
    </WorkspaceGate>
  );
}
