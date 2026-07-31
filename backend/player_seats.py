"""Short-lived player seat tokens for /play clients (Studio 1.7.0).

In-memory only — fine for the singleton GM host process. Tokens bind to a
player ``agent_id`` and expire after a TTL (or never, when TTL is 0).
"""

from __future__ import annotations

import secrets
import time
from dataclasses import dataclass

# Default seat lifetime when Settings / env do not override (3 hours).
DEFAULT_SEAT_TTL_SECONDS = 3 * 3600
_MIN_FINITE_TTL_SECONDS = 60
_MAX_TTL_SECONDS = 24 * 3600

# Process default used when create_seat(ttl_seconds=None). 0 = never expires.
_configured_ttl_seconds: int = DEFAULT_SEAT_TTL_SECONDS


@dataclass
class SeatRecord:
    agent_id: str
    expires_at: float | None  # None = never expires


_seats: dict[str, SeatRecord] = {}


def reset_seats_for_tests() -> None:
    """Clear all seats and restore default TTL (tests / session reset)."""
    global _configured_ttl_seconds
    _seats.clear()
    _configured_ttl_seconds = DEFAULT_SEAT_TTL_SECONDS


def get_configured_ttl_seconds() -> int:
    """Current default seat TTL in seconds (0 = infinite)."""
    return _configured_ttl_seconds


def set_configured_ttl_seconds(ttl_seconds: int) -> int:
    """
    Set the default seat TTL used when minting seats without an explicit TTL.

    ``0`` means seats do not expire. Finite values are clamped to 60s…24h.
    """
    global _configured_ttl_seconds
    ttl = int(ttl_seconds)
    if ttl < 0:
        raise ValueError("Seat TTL cannot be negative.")
    if ttl == 0:
        _configured_ttl_seconds = 0
        return 0
    _configured_ttl_seconds = max(_MIN_FINITE_TTL_SECONDS, min(_MAX_TTL_SECONDS, ttl))
    return _configured_ttl_seconds


def create_seat(agent_id: str, *, ttl_seconds: int | None = None) -> tuple[str, float | None]:
    """Mint a new seat token. Returns ``(token, expires_at_unix_or_None)``."""
    if ttl_seconds is None:
        ttl = _configured_ttl_seconds
    else:
        ttl = int(ttl_seconds)
        if ttl < 0:
            raise ValueError("Seat TTL cannot be negative.")
        if ttl != 0:
            ttl = max(_MIN_FINITE_TTL_SECONDS, min(_MAX_TTL_SECONDS, ttl))

    token = secrets.token_urlsafe(24)
    expires_at: float | None = None if ttl == 0 else time.time() + ttl
    _seats[token] = SeatRecord(agent_id=agent_id, expires_at=expires_at)
    return token, expires_at


def resolve_seat(token: str | None) -> SeatRecord | None:
    """Return a live seat record, or None if missing/expired."""
    if not token:
        return None
    record = _seats.get(token)
    if record is None:
        return None
    if record.expires_at is not None and time.time() >= record.expires_at:
        _seats.pop(token, None)
        return None
    return record


def revoke_seat(token: str) -> bool:
    """Remove a seat. Returns True if it existed."""
    return _seats.pop(token, None) is not None
