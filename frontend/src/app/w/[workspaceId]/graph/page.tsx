"use client";

import { useParams } from "next/navigation";
import { Clock, Network } from "lucide-react";

import { WorkspaceShell } from "@/components/WorkspaceShell";

export default function GraphPage() {
  const params = useParams<{ workspaceId: string }>();
  const workspaceId = params.workspaceId;

  return (
    <WorkspaceShell
      workspaceId={workspaceId}
      title="Knowledge Graph"
      subtitle="Visual relationship mapping across your documents"
    >
      <div className="mx-auto max-w-xl rounded-xl border border-border-subtle bg-surface p-8 text-center shadow-card">
        <div className="mx-auto mb-4 flex h-12 w-12 items-center justify-center rounded-full bg-surface-elevated text-accent">
          <Network className="h-6 w-6" />
        </div>
        <h2 className="text-lg font-semibold text-navy dark:text-ink">
          Knowledge Graph is Coming Soon
        </h2>
        <p className="mt-2 text-sm leading-relaxed text-ink-secondary">
          Visual entity relationship mapping is currently paused while the
          entity schema specification is finalized. In the meantime, you can use{" "}
          <strong>Insights</strong> and <strong>Compare Documents</strong> to
          explore connections across your library.
        </p>
        <div className="mt-6 inline-flex items-center gap-2 rounded-full border border-border-subtle bg-canvas px-4 py-1.5 text-xs font-medium text-ink-muted">
          <Clock className="h-3.5 w-3.5 text-accent" />
          <span>Scheduled after final schema sign-off</span>
        </div>
      </div>
    </WorkspaceShell>
  );
}
