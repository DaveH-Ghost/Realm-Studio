"""Edge-triggered resource threshold emits via emit_area_event."""

from __future__ import annotations

from typing import Any


def threshold_border(threshold: dict[str, Any], max_value: int) -> float:
    """Absolute current value at which the threshold border sits."""
    at = float(threshold["at"])
    if threshold.get("unit") == "percent":
        return (at / 100.0) * float(max_value)
    return at


def side_of_border(current: float, *, when: str, border: float) -> str:
    """Return ``'inside'`` if the condition holds, else ``'outside'``."""
    if when == "below":
        return "inside" if current < border else "outside"
    return "inside" if current > border else "outside"


def crossed_thresholds(
    *,
    before: int,
    after: int,
    max_value: int,
    thresholds: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Return threshold defs whose border was crossed from outside → inside."""
    if before == after:
        return []
    fired: list[dict[str, Any]] = []
    for threshold in thresholds:
        when = str(threshold.get("when") or "")
        border = threshold_border(threshold, max_value)
        was = side_of_border(float(before), when=when, border=border)
        now = side_of_border(float(after), when=when, border=border)
        if was == "outside" and now == "inside":
            fired.append(threshold)
    return fired


def emit_threshold_event(session, agent, threshold: dict[str, Any]) -> None:
    """Emit threshold text; soft-fail (never raises / never fails the action)."""
    text = str(threshold.get("text") or "").strip()
    if not text:
        return
    targets = str(threshold.get("targets") or "self").strip().lower()
    try:
        if targets == "area":
            area_id = session.agent_area.get(agent.id)
            if not area_id or area_id not in session.areas:
                session.emit_area_event(text, agent_ids=[agent.id])
                return
            prev = session.active_area_id
            try:
                if prev != area_id:
                    session.set_active_area(area_id)
                session.emit_area_event(text)
            finally:
                if prev != area_id and prev in session.areas:
                    session.set_active_area(prev)
        else:
            session.emit_area_event(text, agent_ids=[agent.id])
    except Exception:
        # Threshold narration must not break resource adjusts.
        return


def apply_threshold_emits(
    session,
    agent,
    *,
    before: int,
    after: int,
    max_value: int,
    thresholds: list[dict[str, Any]] | None,
) -> list[str]:
    """Emit for crossed thresholds. Returns list of threshold ids that fired."""
    fired_ids: list[str] = []
    for threshold in crossed_thresholds(
        before=before,
        after=after,
        max_value=max_value,
        thresholds=list(thresholds or []),
    ):
        emit_threshold_event(session, agent, threshold)
        tid = str(threshold.get("id") or "").strip()
        if tid:
            fired_ids.append(tid)
    return fired_ids


def apply_after_adjust(session, agent, change: dict[str, Any]) -> list[str]:
    """Convenience: run threshold emits from an ``adjust_resource`` change dict."""
    resource = change.get("resource") or {}
    return apply_threshold_emits(
        session,
        agent,
        before=int(change["before"]),
        after=int(change["after"]),
        max_value=int(change["max"]),
        thresholds=list(resource.get("thresholds") or []),
    )