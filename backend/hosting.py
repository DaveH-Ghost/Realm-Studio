"""Listen bind + public base URL for remote player join links (Studio 1.7.7)."""

from __future__ import annotations

import os
from typing import Any
from urllib.parse import urlparse

from backend.player_seats import (
    DEFAULT_SEAT_TTL_SECONDS,
    get_configured_ttl_seconds,
    set_configured_ttl_seconds,
)

_DEFAULT_HOST = "127.0.0.1"
_DEFAULT_PORT = 8765
_DEFAULT_SEAT_TTL_HOURS = DEFAULT_SEAT_TTL_SECONDS // 3600  # 3
_MAX_SEAT_TTL_HOURS = 24

# In-memory override (Settings). None = fall through to env / request.
_public_base_url_override: str | None = None

_UNUSABLE_JOIN_HOSTS = frozenset({"0.0.0.0", "::", "[::]"})


def listen_host() -> str:
    raw = (os.environ.get("CAMPAIGN_STUDIO_HOST") or "").strip()
    return raw or _DEFAULT_HOST


def listen_port() -> int:
    raw = (os.environ.get("CAMPAIGN_STUDIO_PORT") or "").strip()
    if not raw:
        return _DEFAULT_PORT
    try:
        port = int(raw)
    except ValueError:
        return _DEFAULT_PORT
    if port < 1 or port > 65535:
        return _DEFAULT_PORT
    return port


def _normalize_public_base(url: str) -> str:
    return url.strip().rstrip("/")


def _env_public_base_url() -> str:
    return _normalize_public_base(os.environ.get("CAMPAIGN_STUDIO_PUBLIC_URL") or "")


def get_public_base_url() -> str:
    """Configured public base (Settings override, else env). Empty if unset."""
    if _public_base_url_override is not None:
        return _normalize_public_base(_public_base_url_override)
    return _env_public_base_url()


def seat_ttl_hours() -> int:
    """Configured seat lifetime in whole hours (0 = never expires)."""
    seconds = get_configured_ttl_seconds()
    if seconds == 0:
        return 0
    return max(1, (seconds + 3599) // 3600)


def _apply_seat_ttl_hours(hours: int) -> int | dict[str, Any]:
    """Set seat TTL from whole hours. Returns hours applied, or an error dict."""
    try:
        value = int(hours)
    except (TypeError, ValueError):
        return {
            "ok": False,
            "message": "Player seat lifetime must be a whole number of hours "
            f"(0–{_MAX_SEAT_TTL_HOURS}; 0 = never expires).",
        }
    if value < 0 or value > _MAX_SEAT_TTL_HOURS:
        return {
            "ok": False,
            "message": "Player seat lifetime must be between 0 and "
            f"{_MAX_SEAT_TTL_HOURS} hours (0 = never expires).",
        }
    set_configured_ttl_seconds(0 if value == 0 else value * 3600)
    return seat_ttl_hours()


def set_public_base_url(url: str | None) -> dict[str, Any]:
    """
    Set in-memory public base URL for this process.

    Pass ``None`` or ``\"\"`` to clear the override (env still applies if set).
    """
    global _public_base_url_override
    if url is None or not str(url).strip():
        _public_base_url_override = None
        return get_hosting_settings()
    cleaned = _normalize_public_base(str(url))
    parsed = urlparse(cleaned)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        return {
            "ok": False,
            "message": "Public base URL must be an absolute http(s) URL "
            "(e.g. http://YOUR_SERVER_IP:8765).",
        }
    if (parsed.hostname or "").lower() in _UNUSABLE_JOIN_HOSTS:
        return {
            "ok": False,
            "message": "Public base URL cannot use 0.0.0.0 or :: — use a reachable host or domain.",
        }
    _public_base_url_override = cleaned
    return get_hosting_settings()


def set_hosting_settings(
    *,
    public_base_url: str | None = None,
    seat_ttl_hours: int | None = None,
) -> dict[str, Any]:
    """Apply hosting Settings fields for this process (in-memory)."""
    if seat_ttl_hours is not None:
        applied = _apply_seat_ttl_hours(seat_ttl_hours)
        if isinstance(applied, dict):
            return applied

    if public_base_url is not None:
        result = set_public_base_url(public_base_url)
        if result.get("ok") is False:
            return result
        return result

    return get_hosting_settings()


def reset_hosting_for_tests() -> None:
    """Clear in-memory hosting overrides (tests)."""
    global _public_base_url_override
    _public_base_url_override = None
    set_configured_ttl_seconds(DEFAULT_SEAT_TTL_SECONDS)


def get_hosting_settings() -> dict[str, Any]:
    public = get_public_base_url()
    hours = seat_ttl_hours()
    if hours == 0:
        seat_hint = "Player seats never expire (until Studio restarts)."
    else:
        seat_hint = (
            f"New player seats expire after {hours} hour"
            f"{'' if hours == 1 else 's'} (in-memory; restart clears them)."
        )
    return {
        "ok": True,
        "listen_host": listen_host(),
        "listen_port": listen_port(),
        "public_base_url": public,
        "public_base_url_from_env": _env_public_base_url(),
        "seat_ttl_hours": hours,
        "seat_ttl_hours_default": _DEFAULT_SEAT_TTL_HOURS,
        "seat_ttl_hint": seat_hint,
        "join_link_hint": (
            f"{public}/play/generic/?seat=…"
            if public
            else "Uses the address in your browser when you copy a join link "
            "(or set Public base URL / CAMPAIGN_STUDIO_PUBLIC_URL)."
        ),
        "remote_hint": (
            "To accept remote players, start Studio with --host 0.0.0.0 "
            "(or CAMPAIGN_STUDIO_HOST=0.0.0.0). Requires a restart."
        ),
    }


def resolve_join_base(request_base_url: str) -> tuple[str | None, str | None]:
    """
    Return ``(base, error)`` for player join links.

    Prefers configured public base URL; otherwise the request base URL.
    Rejects unusable hosts like ``0.0.0.0``.
    """
    configured = get_public_base_url()
    if configured:
        return configured, None

    base = str(request_base_url or "").rstrip("/")
    if not base:
        return None, "Could not determine join link host. Set Public base URL in Settings."
    parsed = urlparse(base if "://" in base else f"http://{base}")
    host = (parsed.hostname or "").lower()
    if host in _UNUSABLE_JOIN_HOSTS:
        return (
            None,
            "Server is listening on all interfaces; set Public base URL in Settings "
            "(or CAMPAIGN_STUDIO_PUBLIC_URL) to a reachable host so player links work.",
        )
    return base, None
