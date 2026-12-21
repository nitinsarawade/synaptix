"use client";

import { useRef, useState } from "react";
import { RefreshCw, UploadCloud } from "lucide-react";

import { AlertBanner } from "@/components/AlertBanner";
import {
  type UploadDocumentResult,
  uploadDocumentWithProgress,
} from "@/lib/api";
import {
  ALLOWED_UPLOAD_ACCEPT,
  MAX_UPLOAD_MB,
  formatFileSize,
  validateClientUploadFile,
} from "@/lib/constants";

interface UploadDropzoneProps {
  workspaceId: string;
  maxUploadBytes?: number;
  compact?: boolean;
  onSuccess: (result: UploadDocumentResult) => void | Promise<void>;
}

export function UploadDropzone({
  workspaceId,
  maxUploadBytes,
  compact = false,
  onSuccess,
}: UploadDropzoneProps) {
  const inputRef = useRef<HTMLInputElement | null>(null);
  const [dragging, setDragging] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [progress, setProgress] = useState(0);
  const [stageText, setStageText] = useState<string>("");
  const [error, setError] = useState<string | null>(null);
  const [failedFile, setFailedFile] = useState<{
    file: File;
    idempotencyKey: string;
  } | null>(null);

  const effectiveCapMb = maxUploadBytes
    ? Math.round(maxUploadBytes / (1024 * 1024))
    : MAX_UPLOAD_MB;

  const startUpload = async (file: File, existingKey?: string) => {
    const clientErr = validateClientUploadFile(file, maxUploadBytes);
    if (clientErr) {
      setError(clientErr);
      setFailedFile(null);
      return;
    }

    const idempotencyKey =
      existingKey ??
      (typeof crypto !== "undefined" && "randomUUID" in crypto
        ? crypto.randomUUID()
        : `${Date.now()}-${Math.random().toString(16).slice(2)}`);

    setUploading(true);
    setProgress(5);
    setStageText(`Uploading "${file.name}" (${formatFileSize(file.size)})...`);
    setError(null);
    setFailedFile(null);

    try {
      const res = await uploadDocumentWithProgress(workspaceId, file, {
        idempotencyKey,
        onProgress: (pct) => {
          setProgress(pct);
          if (pct >= 95) {
            setStageText("Reading structure & preparing summary...");
          }
        },
      });
      setProgress(100);
      setStageText(
        `"${res.document.title}" is ready (${res.version.page_count} page${res.version.page_count === 1 ? "" : "s"}).`,
      );
      await onSuccess(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Upload could not finish.");
      setFailedFile({ file, idempotencyKey });
    } finally {
      setUploading(false);
      if (inputRef.current) inputRef.current.value = "";
    }
  };

  const handleDrop = (e: React.DragEvent<HTMLDivElement>) => {
    e.preventDefault();
    setDragging(false);
    if (uploading) return;
    const dropped = e.dataTransfer.files?.[0];
    if (dropped) void startUpload(dropped);
  };

  return (
    <div className="space-y-2.5">
      {error && (
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="min-w-0 flex-1">
            <AlertBanner tone="error" message={error} />
          </div>
          {failedFile && (
            <button
              type="button"
              onClick={() =>
                void startUpload(failedFile.file, failedFile.idempotencyKey)
              }
              className="inline-flex items-center gap-1.5 rounded-[10px] border border-border-strong bg-surface px-3 py-2 text-xs font-semibold text-ink hover:bg-surface-elevated"
            >
              <RefreshCw className="h-3.5 w-3.5" />
              <span>Retry</span>
            </button>
          )}
        </div>
      )}

      <div
        onDragOver={(e) => {
          e.preventDefault();
          if (!uploading) setDragging(true);
        }}
        onDragLeave={() => setDragging(false)}
        onDrop={handleDrop}
        className={`rounded-2xl border-2 border-dashed transition ${
          dragging
            ? "border-accent bg-accent/5"
            : "border-border-strong bg-canvas/50 hover:border-accent/60"
        } ${compact ? "p-4" : "p-6"}`}
      >
        <div className="flex flex-col items-start justify-between gap-4 sm:flex-row sm:items-center">
          <div className="flex items-start gap-3">
            <div className="rounded-xl bg-surface p-2.5 text-accent shadow-card">
              <UploadCloud className="h-5 w-5" />
            </div>
            <div>
              <p className="text-sm font-semibold text-ink">
                {uploading
                  ? stageText
                  : "Drop a document here or choose a file"}
              </p>
              <p className="mt-0.5 text-xs text-ink-muted">
                PDF, DOCX, TXT, MD, CSV, or XLSX up to {effectiveCapMb} MB per
                file.
              </p>
            </div>
          </div>

          <label className="inline-flex shrink-0 cursor-pointer items-center gap-2 rounded-[10px] bg-accent px-4 py-2 text-xs font-semibold text-accent-ink shadow-card transition hover:opacity-95">
            <span>{uploading ? "Uploading..." : "Select File"}</span>
            <input
              ref={inputRef}
              type="file"
              className="sr-only"
              accept={ALLOWED_UPLOAD_ACCEPT}
              disabled={uploading}
              onChange={(e) => {
                const chosen = e.target.files?.[0];
                if (chosen) void startUpload(chosen);
              }}
            />
          </label>
        </div>

        {(uploading || progress === 100) && (
          <div className="mt-3 space-y-1">
            <div className="flex items-center justify-between text-[11px] font-medium text-ink-secondary">
              <span>{stageText}</span>
              <span>{progress}%</span>
            </div>
            <div className="h-2 w-full overflow-hidden rounded-full bg-surface-elevated">
              <div
                className="h-full rounded-full bg-accent transition-all duration-200"
                style={{ width: `${progress}%` }}
              />
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
