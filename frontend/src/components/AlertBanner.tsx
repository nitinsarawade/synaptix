"use client";

import { AlertCircle, CheckCircle2, Info } from "lucide-react";

interface AlertBannerProps {
  tone: "error" | "success" | "info";
  message: string;
}

export function AlertBanner({ tone, message }: AlertBannerProps) {
  if (tone === "error") {
    return (
      <div
        role="alert"
        className="mb-6 flex items-start gap-2.5 rounded-lg border border-red-300 bg-red-50 px-4 py-3 text-sm text-red-900 dark:border-red-500/40 dark:bg-red-950/50 dark:text-red-200"
      >
        <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-red-700 dark:text-red-300" />
        <span>{message}</span>
      </div>
    );
  }

  if (tone === "success") {
    return (
      <div
        role="status"
        className="mb-6 flex items-start gap-2.5 rounded-lg border border-emerald-300 bg-emerald-50 px-4 py-3 text-sm text-emerald-900 dark:border-emerald-500/40 dark:bg-emerald-950/50 dark:text-emerald-200"
      >
        <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-emerald-700 dark:text-emerald-300" />
        <span>{message}</span>
      </div>
    );
  }

  return (
    <div className="mb-6 flex items-start gap-2.5 rounded-lg border border-border-subtle bg-surface-elevated px-4 py-3 text-sm text-ink-secondary">
      <Info className="mt-0.5 h-4 w-4 shrink-0 text-accent" />
      <span>{message}</span>
    </div>
  );
}
