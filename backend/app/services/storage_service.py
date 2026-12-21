"""Private object storage adapter (MinIO/S3 + local fallback) and zero-trust upload validation."""

from __future__ import annotations

import asyncio
import contextlib
import hashlib
import io
import os
import re
import shutil
import uuid
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import boto3
import pymupdf
import structlog
from botocore.config import Config
from botocore.exceptions import ClientError
from fastapi import HTTPException, status
from minio import Minio

from app.core.config import Settings

_logger = structlog.get_logger(__name__)
_BACKEND_DIR = Path(__file__).resolve().parents[2]

MAX_UPLOAD_BYTES_DEFAULT = 50 * 1024 * 1024  # 50 MiB = 52,428,800 bytes

ALLOWED_EXTENSIONS = {".pdf", ".docx", ".txt", ".md", ".csv", ".xlsx"}
EXTENSION_MIME_MAP = {
    ".pdf": "application/pdf",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ".txt": "text/plain",
    ".md": "text/markdown",
    ".csv": "text/csv",
    ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
}
COMPATIBLE_DECLARED_MIMES: dict[str, set[str]] = {
    ".pdf": {"application/pdf", "application/x-pdf", "application/octet-stream"},
    ".docx": {
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        "application/zip",
        "application/octet-stream",
    },
    ".xlsx": {
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        "application/vnd.ms-excel",
        "application/zip",
        "application/octet-stream",
    },
    ".txt": {"text/plain", "application/octet-stream"},
    ".md": {"text/markdown", "text/x-markdown", "text/plain", "application/octet-stream"},
    ".csv": {
        "text/csv",
        "application/csv",
        "application/vnd.ms-excel",
        "text/plain",
        "application/octet-stream",
    },
}

_FILENAME_SAFE_RE = re.compile(r"[^A-Za-z0-9._-]+")
_PDF_ACTIVE_ACTION_RE = re.compile(r"/S\s*/(?:JavaScript|Launch)\b|/JS\s*\(")


class _S3Body:
    """File-like response wrapper compatible with the MinIO response methods used here."""

    def __init__(self, body: Any) -> None:
        self._body = body

    def read(self) -> bytes:
        data: bytes = self._body.read()
        return data

    def close(self) -> None:
        self._body.close()

    def release_conn(self) -> None:
        self._body.close()


class _BotoS3Client:
    """MinIO-compatible adapter over boto3 for S3 endpoints that include a path.

    Supabase Storage exposes S3 at ``https://<ref>.storage.supabase.co/storage/v1/s3``.
    The MinIO client rejects endpoint URLs with a path, so those endpoints use boto3.
    """

    def __init__(self, settings: Settings) -> None:
        self._client: Any = boto3.client(
            "s3",
            endpoint_url=settings.s3_endpoint_url,
            aws_access_key_id=settings.s3_access_key_id,
            aws_secret_access_key=settings.s3_secret_access_key,
            region_name=settings.s3_region,
            config=Config(signature_version="s3v4", s3={"addressing_style": "path"}),
        )

    def bucket_exists(self, bucket: str) -> bool:
        try:
            self._client.head_bucket(Bucket=bucket)
            return True
        except ClientError as exc:
            code = str(exc.response.get("Error", {}).get("Code", ""))
            status_code = exc.response.get("ResponseMetadata", {}).get("HTTPStatusCode")
            if code in {"404", "NoSuchBucket", "NotFound"} or status_code == 404:
                return False
            raise

    def make_bucket(self, bucket: str) -> None:
        self._client.create_bucket(Bucket=bucket)

    def put_object(
        self,
        bucket: str,
        key: str,
        data: Any,
        length: int | None = None,
        content_type: str | None = None,
    ) -> None:
        self._client.put_object(
            Bucket=bucket,
            Key=key,
            Body=data,
            ContentType=content_type or "application/octet-stream",
        )

    def fput_object(
        self,
        bucket: str,
        key: str,
        file_path: str,
        content_type: str | None = None,
    ) -> None:
        self._client.upload_file(
            file_path,
            bucket,
            key,
            ExtraArgs={"ContentType": content_type or "application/octet-stream"},
        )

    def get_object(self, bucket: str, key: str) -> _S3Body:
        response = self._client.get_object(Bucket=bucket, Key=key)
        return _S3Body(response["Body"])

    def remove_object(self, bucket: str, key: str) -> None:
        self._client.delete_object(Bucket=bucket, Key=key)


def build_s3_client(settings: Settings) -> Any:
    """Create a MinIO client, or a boto3 adapter when the S3 endpoint has a path prefix."""
    endpoint = urlsplit(settings.s3_endpoint_url)
    netloc = endpoint.netloc or endpoint.path
    if not netloc:
        raise ValueError("S3_ENDPOINT_URL must include a host")
    if endpoint.path.strip("/"):
        return _BotoS3Client(settings)
    return Minio(
        netloc,
        access_key=settings.s3_access_key_id,
        secret_key=settings.s3_secret_access_key,
        secure=settings.s3_use_ssl or endpoint.scheme == "https",
        region=settings.s3_region,
    )


@dataclass(frozen=True)
class ValidatedUpload:
    """Zero-trust byte-validated upload payload."""

    safe_filename: str
    extension: str
    mime_type: str
    byte_size: int
    sha256_hash: str


@dataclass(frozen=True)
class MalwareScanResult:
    """Placeholder scan result for future AV integration (ClamAV/cloud scanner)."""

    clean: bool
    engine: str
    detail: str


def sanitize_filename(raw_name: str) -> str:
    """Strip directory components and unsafe characters (path-traversal guard)."""
    normalized = (raw_name or "upload.bin").replace("\\", "/")
    base = Path(normalized).name
    cleaned = _FILENAME_SAFE_RE.sub("_", base).strip("._")
    if ".." in cleaned:
        cleaned = cleaned.replace("..", "_")
    return cleaned or "document.bin"


def scan_uploaded_file(file_path: Path, extension: str) -> MalwareScanResult:
    """Integration point for external AV scanning plus deterministic structural safety checks."""
    if not file_path.exists():
        return MalwareScanResult(clean=False, engine="structural_guard", detail="File missing.")
    # External AV daemon (e.g. ClamAV) is not configured in this environment.
    return MalwareScanResult(
        clean=True,
        engine="structural_guard_only",
        detail=f"Validated structure for {extension}; no external AV daemon configured.",
    )


def _compute_file_sha256(file_path: Path) -> str:
    digest = hashlib.sha256()
    with file_path.open("rb") as handle:
        for block in iter(lambda: handle.read(65536), b""):
            digest.update(block)
    return digest.hexdigest()


def _validate_pdf_file(file_path: Path) -> None:
    """Validate PDF signature, encryption status, and PDF dictionary actions without loading
    entire large files or misclassifying compressed streams/prose containing `/javascript`."""
    with file_path.open("rb") as handle:
        head = handle.read(1024)
    if b"%PDF-" not in head:
        raise HTTPException(
            status_code=400,
            detail="Invalid PDF file: missing %PDF- header signature.",
        )

    try:
        doc: Any = pymupdf.open(str(file_path))  # type: ignore[no-untyped-call]
    except Exception as exc:
        raise HTTPException(
            status_code=422,
            detail="The uploaded PDF is corrupted or cannot be opened.",
        ) from exc

    try:
        if doc.needs_pass:
            raise HTTPException(
                status_code=422,
                detail="Password-protected PDFs are not supported yet. Please unlock it first.",
            )
        if len(doc) <= 0:
            raise HTTPException(status_code=422, detail="The uploaded PDF contains zero pages.")

        # Inspect PDF object dictionaries for explicit /S /JavaScript or /S /Launch actions
        # rather than naive raw-byte substring scans that false-positive on normal URLs/streams.
        xref_cap = min(doc.xref_length(), 5000)
        for xref in range(1, xref_cap):
            try:
                obj_str = doc.xref_object(xref, compressed=True)
            except Exception:
                continue
            if obj_str and _PDF_ACTIVE_ACTION_RE.search(obj_str):
                raise HTTPException(
                    status_code=422,
                    detail="PDF rejected: embedded JavaScript or Launch actions are prohibited.",
                )
    finally:
        doc.close()


def validate_upload_file(
    file_path: Path,
    original_filename: str,
    max_bytes: int,
    declared_content_type: str | None = None,
    precomputed_sha256: str | None = None,
) -> ValidatedUpload:
    """Validate file bytes on disk, extension/MIME compatibility, size ceiling, and macros."""
    safe_name = sanitize_filename(original_filename)
    ext = Path(safe_name).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail=(
                f"Unsupported file format '{ext or '(none)'}'. "
                "Supported formats: PDF, DOCX, TXT, MD, CSV, XLSX."
            ),
        )

    if declared_content_type:
        base_mime = declared_content_type.split(";", 1)[0].strip().lower()
        allowed_mimes = COMPATIBLE_DECLARED_MIMES.get(ext, set())
        if base_mime and base_mime not in allowed_mimes:
            raise HTTPException(
                status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
                detail=(
                    f"File type mismatch: '{safe_name}' declared MIME type '{base_mime}', "
                    f"which does not match '{ext}'."
                ),
            )

    size = file_path.stat().st_size
    if size <= 0:
        raise HTTPException(status_code=400, detail="Uploaded file is empty (0 bytes).")
    if size > max_bytes:
        max_mb = max_bytes // (1024 * 1024)
        raise HTTPException(
            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
            detail=f"File exceeds the maximum allowed size of {max_mb} MB ({max_bytes:,} bytes).",
        )

    sha256_hex = precomputed_sha256 or _compute_file_sha256(file_path)

    if ext == ".pdf":
        _validate_pdf_file(file_path)
    elif ext in {".docx", ".xlsx"}:
        if not zipfile.is_zipfile(file_path):
            raise HTTPException(status_code=400, detail=f"Invalid or corrupt {ext.upper()} file.")
        try:
            with zipfile.ZipFile(file_path) as zf:
                names = {n.lower() for n in zf.namelist()}
        except zipfile.BadZipFile as exc:
            raise HTTPException(
                status_code=400, detail=f"Corrupt {ext.upper()} archive."
            ) from exc
        if any("vbaproject.bin" in n for n in names):
            raise HTTPException(
                status_code=422,
                detail="Office document containing VBA macros is prohibited.",
            )
        if ext == ".docx" and not any(n.startswith("word/") for n in names):
            raise HTTPException(status_code=400, detail="Corrupt or malformed DOCX file.")
        if ext == ".xlsx" and not any(n.startswith("xl/") for n in names):
            raise HTTPException(status_code=400, detail="Corrupt or malformed XLSX file.")
    elif ext in {".txt", ".md", ".csv"}:
        with file_path.open("rb") as handle:
            sample = handle.read(65536)
        if b"\x00" in sample:
            raise HTTPException(
                status_code=400,
                detail=f"Binary content is not valid inside a {ext.upper()} document.",
            )
        try:
            sample.decode("utf-8")
        except UnicodeDecodeError:
            try:
                sample.decode("latin-1")
            except UnicodeDecodeError as exc:
                raise HTTPException(status_code=400, detail="Unreadable text encoding.") from exc

    scan = scan_uploaded_file(file_path, ext)
    if not scan.clean:
        raise HTTPException(status_code=422, detail=f"File rejected by safety scan: {scan.detail}")

    return ValidatedUpload(
        safe_filename=safe_name,
        extension=ext,
        mime_type=EXTENSION_MIME_MAP[ext],
        byte_size=size,
        sha256_hash=sha256_hex,
    )


@dataclass(frozen=True)
class StorageHealthStatus:
    """Safe storage diagnostic output without host paths or credentials."""

    backend: str
    initialized: bool
    accessible: bool
    rw_check: bool
    detail: str


def _resolve_storage_root(raw_dir: str) -> Path:
    candidate = Path(raw_dir)
    if not candidate.is_absolute():
        candidate = _BACKEND_DIR / candidate
    return candidate.resolve()


def _os_path(path: Path) -> str:
    """Convert Path to Windows extended-length path when approaching MAX_PATH."""
    resolved = str(path.resolve())
    if os.name == "nt" and not resolved.startswith("\\\\?\\") and len(resolved) >= 240:
        if resolved.startswith("\\\\"):
            return f"\\\\?\\UNC\\{resolved[2:]}"
        return f"\\\\?\\{resolved}"
    return resolved


class StorageService:
    """Private S3/MinIO storage with atomic Windows-safe local filesystem adapter."""

    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self.backend_name = settings.resolved_storage_backend
        self._local_root = _resolve_storage_root(settings.local_storage_dir)

    def _safe_local_path(self, storage_key: str) -> Path:
        clean_key = storage_key.lstrip("/\\")
        if ".." in Path(clean_key).parts:
            raise ValueError("Unsafe storage key.")
        target = (self._local_root / clean_key).resolve()
        if not target.is_relative_to(self._local_root):
            raise ValueError("Unsafe storage key.")
        return target

    def _minio(self) -> Any:
        return build_s3_client(self._settings)

    async def ensure_initialized(self) -> StorageHealthStatus:
        """Initialize the configured storage backend and verify read/write access at startup."""
        status_res = await self.health_check()
        if not (status_res.initialized and status_res.accessible and status_res.rw_check):
            raise RuntimeError(f"Storage backend initialization failed: {status_res.detail}")
        return status_res

    async def health_check(self) -> StorageHealthStatus:
        """Run a safe write/read/delete probe against the active storage backend."""
        probe_key = f".health_probes/{uuid.uuid4().hex}.tmp"
        probe_payload = b"synaptix-storage-probe"

        if self.backend_name == "local_filesystem":

            def _probe_local() -> StorageHealthStatus:
                self._local_root.mkdir(parents=True, exist_ok=True)
                probe_path = self._safe_local_path(probe_key)
                os.makedirs(_os_path(probe_path.parent), exist_ok=True)
                try:
                    with open(_os_path(probe_path), "wb") as handle:
                        handle.write(probe_payload)
                    with open(_os_path(probe_path), "rb") as handle:
                        read_back = handle.read()
                    if read_back != probe_payload:
                        return StorageHealthStatus(
                            backend=self.backend_name,
                            initialized=True,
                            accessible=True,
                            rw_check=False,
                            detail="Storage read/write verification mismatch.",
                        )
                finally:
                    with contextlib.suppress(OSError):
                        if os.path.exists(_os_path(probe_path)):
                            os.unlink(_os_path(probe_path))
                    with contextlib.suppress(OSError):
                        os.rmdir(_os_path(probe_path.parent))
                return StorageHealthStatus(
                    backend=self.backend_name,
                    initialized=True,
                    accessible=True,
                    rw_check=True,
                    detail="Local filesystem storage ready.",
                )

            try:
                return await asyncio.to_thread(_probe_local)
            except Exception as exc:
                _logger.exception(
                    "storage.health_check.failed",
                    backend=self.backend_name,
                    error_type=type(exc).__name__,
                )
                return StorageHealthStatus(
                    backend=self.backend_name,
                    initialized=False,
                    accessible=False,
                    rw_check=False,
                    detail=f"Local storage probe failed ({type(exc).__name__}).",
                )

        def _probe_s3() -> StorageHealthStatus:
            client = self._minio()
            bucket = self._settings.s3_bucket_name
            if not client.bucket_exists(bucket):
                if self._settings.is_local:
                    client.make_bucket(bucket)
                else:
                    return StorageHealthStatus(
                        backend=self.backend_name,
                        initialized=False,
                        accessible=False,
                        rw_check=False,
                        detail="Configured S3 bucket does not exist.",
                    )
            client.put_object(
                bucket,
                probe_key,
                io.BytesIO(probe_payload),
                length=len(probe_payload),
                content_type="application/octet-stream",
            )
            resp = client.get_object(bucket, probe_key)
            try:
                read_back = bytes(resp.read())
            finally:
                resp.close()
                resp.release_conn()
                with contextlib.suppress(Exception):
                    client.remove_object(bucket, probe_key)
            return StorageHealthStatus(
                backend=self.backend_name,
                initialized=True,
                accessible=True,
                rw_check=read_back == probe_payload,
                detail="S3/MinIO object storage ready.",
            )

        try:
            return await asyncio.to_thread(_probe_s3)
        except Exception as exc:
            _logger.exception(
                "storage.health_check.failed",
                backend=self.backend_name,
                error_type=type(exc).__name__,
            )
            return StorageHealthStatus(
                backend=self.backend_name,
                initialized=False,
                accessible=False,
                rw_check=False,
                detail=f"S3/MinIO storage probe failed ({type(exc).__name__}).",
            )

    async def put_file(self, storage_key: str, source_path: Path, content_type: str) -> str:
        """Persist an uploaded file atomically from disk without double RAM buffering."""
        if self.backend_name == "local_filesystem":
            local_path = self._safe_local_path(storage_key)

            def _copy_sync() -> None:
                os.makedirs(_os_path(local_path.parent), exist_ok=True)
                tmp_target = local_path.with_name(f".{uuid.uuid4().hex}.tmp")
                try:
                    with open(_os_path(source_path), "rb") as src, open(
                        _os_path(tmp_target), "wb"
                    ) as dst:
                        shutil.copyfileobj(src, dst, length=1024 * 1024)
                    os.replace(_os_path(tmp_target), _os_path(local_path))
                except Exception:
                    with contextlib.suppress(OSError):
                        if os.path.exists(_os_path(tmp_target)):
                            os.unlink(_os_path(tmp_target))
                    raise

            await asyncio.to_thread(_copy_sync)
            return storage_key

        await self._fput_minio(storage_key, source_path, content_type)
        return storage_key

    async def put_bytes(self, storage_key: str, data: bytes, content_type: str) -> str:
        """Persist bytes (small generated exports/Parquet) to storage."""
        if self.backend_name == "local_filesystem":
            local_path = self._safe_local_path(storage_key)

            def _write_sync() -> None:
                os.makedirs(_os_path(local_path.parent), exist_ok=True)
                tmp_target = local_path.with_name(f".{uuid.uuid4().hex}.tmp")
                try:
                    with open(_os_path(tmp_target), "wb") as handle:
                        handle.write(data)
                    os.replace(_os_path(tmp_target), _os_path(local_path))
                except Exception:
                    with contextlib.suppress(OSError):
                        if os.path.exists(_os_path(tmp_target)):
                            os.unlink(_os_path(tmp_target))
                    raise

            await asyncio.to_thread(_write_sync)
            return storage_key

        await self._put_minio(storage_key, data, content_type)
        return storage_key

    async def _fput_minio(self, storage_key: str, file_path: Path, content_type: str) -> None:
        def _upload() -> None:
            client = self._minio()
            bucket = self._settings.s3_bucket_name
            if not client.bucket_exists(bucket):
                client.make_bucket(bucket)
            client.fput_object(bucket, storage_key, str(file_path), content_type=content_type)

        await asyncio.to_thread(_upload)

    async def _put_minio(self, storage_key: str, data: bytes, content_type: str) -> None:
        def _upload() -> None:
            client = self._minio()
            bucket = self._settings.s3_bucket_name
            if not client.bucket_exists(bucket):
                client.make_bucket(bucket)
            client.put_object(
                bucket,
                storage_key,
                io.BytesIO(data),
                length=len(data),
                content_type=content_type,
            )

        await asyncio.to_thread(_upload)

    async def get_bytes(self, storage_key: str) -> bytes:
        if self.backend_name == "local_filesystem":
            local_path = self._safe_local_path(storage_key)

            def _read_sync() -> bytes:
                target_os = _os_path(local_path)
                if not os.path.exists(target_os):
                    raise HTTPException(status_code=404, detail="Stored object not found.")
                with open(target_os, "rb") as handle:
                    return handle.read()

            return await asyncio.to_thread(_read_sync)

        def _fetch() -> bytes:
            resp = self._minio().get_object(self._settings.s3_bucket_name, storage_key)
            try:
                return bytes(resp.read())
            finally:
                resp.close()
                resp.release_conn()

        return await asyncio.to_thread(_fetch)

    async def delete_key(self, storage_key: str) -> None:
        """Delete stored object and clean empty parent directories locally."""
        if self.backend_name == "local_filesystem":
            local_path = self._safe_local_path(storage_key)

            def _unlink_sync() -> None:
                target_os = _os_path(local_path)
                if os.path.exists(target_os):
                    os.unlink(target_os)
                parent = local_path.parent
                while parent != self._local_root and parent.is_relative_to(self._local_root):
                    try:
                        os.rmdir(_os_path(parent))
                    except OSError:
                        break
                    parent = parent.parent

            await asyncio.to_thread(_unlink_sync)
            return

        def _rm() -> None:
            with contextlib.suppress(Exception):
                self._minio().remove_object(self._settings.s3_bucket_name, storage_key)

        await asyncio.to_thread(_rm)
