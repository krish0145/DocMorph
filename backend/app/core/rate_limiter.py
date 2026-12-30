"""Lightweight thread-safe in-memory sliding-window rate limiter.

No Redis or external database required. Enforces bounded key tracking so
high-volume bot traffic cannot exhaust server memory.
"""

from __future__ import annotations

import ipaddress
import math
import threading
import time
from collections import deque

from fastapi import Request

from app.core.exceptions import RateLimitError

_MAX_TRACKED_KEYS = 4096


def _is_valid_ip(value: str) -> bool:
    try:
        ipaddress.ip_address(value)
        return True
    except ValueError:
        return False


def get_client_ip(
    request: Request,
    *,
    trust_proxy_headers: bool = False,
    trusted_proxy_hops: int = 0,
) -> str:
    """Resolve client IP conservatively without trusting client-controlled leftmost XFF.

    - Local mode (`trust_proxy_headers=False`): ignores all proxy headers and returns
      the direct socket peer address.
    - Render/Cloudflare (`trust_proxy_headers=True`, `trusted_proxy_hops=0`): accepts
      only edge-overwritten `True-Client-IP` / `CF-Connecting-IP`. Because Render/CF
      appends to client-supplied `X-Forwarded-For`, leftmost XFF is NEVER trusted; if
      edge headers are absent or malformed, falls back conservatively to socket peer.
    - Standard appending proxies (`trust_proxy_headers=True`, `trusted_proxy_hops>=1`):
      selects the Nth hop from the right (`parts[-trusted_proxy_hops]`) only when
      enough hops are present, falling back to valid `X-Real-IP` or socket peer.
    """
    if trust_proxy_headers:
        for hdr in ("true-client-ip", "cf-connecting-ip"):
            val = request.headers.get(hdr, "").strip()
            if val and _is_valid_ip(val):
                return val
        if trusted_proxy_hops > 0:
            forwarded = request.headers.get("x-forwarded-for", "")
            if forwarded:
                parts = [p.strip() for p in forwarded.split(",") if p.strip()]
                if len(parts) >= trusted_proxy_hops:
                    candidate = parts[-trusted_proxy_hops]
                    if _is_valid_ip(candidate):
                        return candidate
            real_ip = request.headers.get("x-real-ip", "").strip()
            if real_ip and _is_valid_ip(real_ip):
                return real_ip
    if request.client and request.client.host:
        return request.client.host
    return "unknown"


class SlidingWindowRateLimiter:
    """Per-bucket per-key sliding-window rate limiter (per 60-second window)."""

    def __init__(self, *, window_seconds: float = 60.0) -> None:
        self.window_seconds = window_seconds
        self._lock = threading.Lock()
        self._buckets: dict[tuple[str, str], deque[float]] = {}

    def check(self, bucket: str, key: str, limit: int) -> None:
        """Raise RateLimitError if (bucket, key) exceeds limit inside window_seconds."""
        if limit <= 0:
            return
        now = time.monotonic()
        cutoff = now - self.window_seconds
        bucket_key = (bucket, key)

        with self._lock:
            if len(self._buckets) >= _MAX_TRACKED_KEYS and bucket_key not in self._buckets:
                self._prune_locked(cutoff)
            entries = self._buckets.setdefault(bucket_key, deque())
            while entries and entries[0] <= cutoff:
                entries.popleft()
            if len(entries) >= limit:
                retry_after = max(
                    1,
                    min(
                        int(math.ceil(self.window_seconds)),
                        int(math.ceil((entries[0] + self.window_seconds) - now)),
                    ),
                )
                raise RateLimitError(
                    f"Rate limit exceeded ({limit} requests per minute for {bucket}).",
                    retry_after_seconds=retry_after,
                    recovery_hint=f"Please wait {retry_after} second(s) before trying again.",
                )
            entries.append(now)

    def _prune_locked(self, cutoff: float) -> None:
        stale_keys = []
        for bkey, entries in self._buckets.items():
            while entries and entries[0] <= cutoff:
                entries.popleft()
            if not entries:
                stale_keys.append(bkey)
        for bkey in stale_keys:
            self._buckets.pop(bkey, None)

    def prune(self) -> int:
        cutoff = time.monotonic() - self.window_seconds
        with self._lock:
            before = len(self._buckets)
            self._prune_locked(cutoff)
            return before - len(self._buckets)
