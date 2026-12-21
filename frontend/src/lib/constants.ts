export const MAX_UPLOAD_MB = 50;
export const MAX_UPLOAD_BYTES = MAX_UPLOAD_MB * 1024 * 1024; // 52,428,800 bytes (50 MiB)

export const ALLOWED_UPLOAD_EXTENSIONS = [
  ".pdf",
  ".docx",
  ".txt",
  ".md",
  ".csv",
  ".xlsx",
] as const;

export const ALLOWED_UPLOAD_ACCEPT = ALLOWED_UPLOAD_EXTENSIONS.join(",");

export function formatFileSize(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  const kb = bytes / 1024;
  if (kb < 1024) return `${kb.toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

export function validateClientUploadFile(
  file: File,
  maxBytes: number = MAX_UPLOAD_BYTES,
): string | null {
  if (!file || file.size === 0) {
    return `"${file?.name || "Selected file"}" is empty (0 bytes). Please choose a non-empty file.`;
  }
  const lower = file.name.toLowerCase();
  const hasAllowedExt = ALLOWED_UPLOAD_EXTENSIONS.some((ext) =>
    lower.endsWith(ext),
  );
  if (!hasAllowedExt) {
    return `"${file.name}" uses an unsupported format. Supported types: PDF, DOCX, TXT, MD, CSV, and XLSX.`;
  }
  if (file.size > maxBytes) {
    const capMb = Math.round(maxBytes / (1024 * 1024));
    return `"${file.name}" (${formatFileSize(file.size)}) exceeds the ${capMb} MB upload limit.`;
  }
  return null;
}
