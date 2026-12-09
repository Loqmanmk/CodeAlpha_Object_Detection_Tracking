"""Secure video uploads.

Defences, in order:
1. Content-Type allow-list (mp4, mov, webm, avi) and a size limit checked
   both from ``Content-Length`` and while streaming (the body is never held
   in memory and the limit cannot be bypassed by lying about the length).
2. A random server-side file name in a directory outside any web root; the
   client's file name is never used.
3. File signature ("magic bytes") must match the declared type.
4. OpenCV must open the file and decode a frame.
5. Unused uploads expire; used ones are deleted when their session ends.

The raw request body is the file (no multipart), which lets us enforce the
limit while reading instead of after the framework has spooled everything.
"""

import asyncio
import json
import secrets
import threading
import time
from collections.abc import AsyncIterator
from dataclasses import dataclass
from pathlib import Path

import cv2

from tracker.logging_setup import get_logger
from tracker.web.cache import Cache
from tracker.web.errors import ApiError
from tracker.web.schemas import UploadInfo

logger = get_logger(__name__)

ALLOWED_TYPES: dict[str, str] = {
    "video/mp4": ".mp4",
    "video/quicktime": ".mov",
    "video/webm": ".webm",
    "video/x-msvideo": ".avi",
    "video/avi": ".avi",
    "video/msvideo": ".avi",
}
_WRITE_BUFFER = 1024 * 1024
_KEY_PREFIX = "upload:"


def _signature_matches(extension: str, head: bytes) -> bool:
    """Check the first bytes against the container format the client declared."""
    match extension:
        case ".mp4" | ".mov":
            return len(head) >= 12 and head[4:8] in {b"ftyp", b"moov", b"mdat", b"wide", b"free"}
        case ".webm":
            return head.startswith(b"\x1a\x45\xdf\xa3")
        case ".avi":
            return head.startswith(b"RIFF") and head[8:12] == b"AVI "
        case _:
            return False


@dataclass(frozen=True, slots=True)
class VideoProbe:
    """What OpenCV could read from the file."""

    width: int
    height: int
    duration_seconds: float | None


def probe_video(path: Path) -> VideoProbe | None:
    """Open the file with OpenCV and decode one frame; ``None`` if it is not a video."""
    capture = cv2.VideoCapture(str(path))
    try:
        if not capture.isOpened():
            return None
        ok, frame = capture.read()
        if not ok or frame is None:
            return None
        fps = capture.get(cv2.CAP_PROP_FPS)
        count = capture.get(cv2.CAP_PROP_FRAME_COUNT)
        duration = round(count / fps, 2) if fps > 0 and count > 0 else None
        return VideoProbe(int(frame.shape[1]), int(frame.shape[0]), duration)
    finally:
        capture.release()


class UploadStore:
    """Saves, validates, hands out and cleans up uploaded videos."""

    def __init__(
        self, directory: Path, *, max_bytes: int, ttl_seconds: float, cache: Cache
    ) -> None:
        self._dir = directory
        self._max_bytes = max_bytes
        self._ttl = ttl_seconds
        self._cache = cache
        self._in_use: set[Path] = set()
        self._lock = threading.Lock()
        self._dir.mkdir(parents=True, exist_ok=True)

    async def save(
        self,
        body: AsyncIterator[bytes],
        *,
        content_type: str | None,
        content_length: str | None,
        owner: str,
    ) -> UploadInfo:
        """Store the streamed body as a new upload owned by ``owner``."""
        media_type = (content_type or "").split(";", 1)[0].strip().lower()
        extension = ALLOWED_TYPES.get(media_type)
        if extension is None:
            raise ApiError(
                415, "unsupported_media_type", "Please upload an MP4, MOV, WebM or AVI video."
            )
        if content_length and content_length.isdigit() and int(content_length) > self._max_bytes:
            raise self._too_large()
        upload_id = secrets.token_hex(16)
        path = self._dir / f"{upload_id}{extension}"
        size = await self._write(body, path)
        try:
            if size == 0:
                raise ApiError(422, "empty_upload", "The file is empty.")
            head = await asyncio.to_thread(self._read_head, path)
            if not _signature_matches(extension, head):
                raise ApiError(422, "not_a_video", "This file doesn't look like a video.")
            probe = await asyncio.to_thread(probe_video, path)
            if probe is None:
                raise ApiError(422, "not_a_video", "We couldn't play this video. Try another file.")
        except ApiError:
            path.unlink(missing_ok=True)
            raise
        record = {"path": str(path), "owner": owner}
        await self._cache.set(_KEY_PREFIX + upload_id, json.dumps(record), self._ttl)
        logger.info("upload_saved", upload_id=upload_id, size_bytes=size, media_type=media_type)
        return UploadInfo(
            upload_id=upload_id,
            size_bytes=size,
            width=probe.width,
            height=probe.height,
            duration_seconds=probe.duration_seconds,
            expires_in_seconds=int(self._ttl),
        )

    def _too_large(self) -> ApiError:
        limit_mb = self._max_bytes // (1024 * 1024)
        return ApiError(413, "too_large", f"That file is too large. The limit is {limit_mb} MB.")

    @staticmethod
    def _read_head(path: Path) -> bytes:
        with path.open("rb") as file:
            return file.read(16)

    async def _write(self, body: AsyncIterator[bytes], path: Path) -> int:
        size = 0
        buffer = bytearray()
        file = await asyncio.to_thread(path.open, "xb")  # "x": never overwrite
        try:
            async for chunk in body:
                size += len(chunk)
                if size > self._max_bytes:
                    raise self._too_large()
                buffer.extend(chunk)
                if len(buffer) >= _WRITE_BUFFER:
                    await asyncio.to_thread(file.write, bytes(buffer))
                    buffer.clear()
            if buffer:
                await asyncio.to_thread(file.write, bytes(buffer))
        except BaseException:
            await asyncio.to_thread(file.close)
            path.unlink(missing_ok=True)
            raise
        await asyncio.to_thread(file.close)
        return size

    async def claim(self, upload_id: str, owner: str) -> Path:
        """Hand an upload to a session. It can be claimed once, by its owner only."""
        raw = await self._cache.get(_KEY_PREFIX + upload_id)
        record = json.loads(raw) if raw else None
        if record is None or record.get("owner") != owner:
            raise ApiError(
                404, "upload_not_found", "That upload has expired or doesn't exist. Upload again."
            )
        path = Path(record["path"])
        if not path.is_file():
            raise ApiError(404, "upload_not_found", "That upload is no longer available.")
        await self._cache.delete(_KEY_PREFIX + upload_id)
        with self._lock:
            self._in_use.add(path)
        return path

    def release(self, path: Path) -> None:
        """Delete a claimed upload once its session is over."""
        with self._lock:
            self._in_use.discard(path)
        path.unlink(missing_ok=True)
        logger.info("upload_deleted", file=path.name)

    def sweep(self) -> int:
        """Delete unclaimed uploads older than the TTL; return how many were removed."""
        cutoff = time.time() - self._ttl
        removed = 0
        with self._lock:
            in_use = set(self._in_use)
        for path in self._dir.iterdir():
            if path in in_use or not path.is_file():
                continue
            if path.stat().st_mtime < cutoff:
                path.unlink(missing_ok=True)
                removed += 1
        if removed:
            logger.info("uploads_expired", count=removed)
        return removed
