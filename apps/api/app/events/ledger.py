from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.orm import EventORM, utc_now

SENSITIVE_KEYS = {"api_key", "gemini_api_key", "secret", "password", "token", "raw_restricted_body"}


def sanitize_payload(data: Any) -> Any:
    """Redact sensitive keys so credentials and raw restricted bodies never enter telemetry."""
    if isinstance(data, dict):
        return {
            k: ("[REDACTED]" if k.lower() in SENSITIVE_KEYS else sanitize_payload(v))
            for k, v in data.items()
        }
    if isinstance(data, list):
        return [sanitize_payload(item) for item in data]
    return data


def _iso_utc(dt: datetime) -> str:
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc).isoformat()


def _compute_entry_hash(
    *,
    event_id: str,
    run_id: str,
    event_type: str,
    agent_id: str | None,
    action_id: str | None,
    parent_event_ids: list[str],
    state_version: int,
    payload_json: str,
    prev_hash: str,
    created_at_iso: str,
) -> str:
    canonical = json.dumps(
        {
            "id": event_id,
            "run_id": run_id,
            "event_type": event_type,
            "agent_id": agent_id,
            "action_id": action_id,
            "parent_event_ids": parent_event_ids,
            "state_version": state_version,
            "payload_json": payload_json,
            "prev_hash": prev_hash,
            "created_at": created_at_iso,
        },
        sort_keys=True,
        separators=(",", ":"),
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


class ChainVerificationResult(BaseModel):
    run_id: str
    valid: bool
    event_count: int
    head_hash: str
    broken_at_seq: int | None = None
    reason: str | None = None


class EventLedger:
    """Append-only SHA-256 hash-chained audit ledger scoped per run."""

    GENESIS_HASH = "0" * 64

    @classmethod
    def append_event(
        cls,
        db: Session,
        *,
        run_id: str,
        event_type: str,
        state_version: int,
        payload: dict[str, Any] | None = None,
        agent_id: str | None = None,
        action_id: str | None = None,
        parent_event_ids: list[str] | None = None,
    ) -> EventORM:
        last_event = db.execute(
            select(EventORM)
            .where(EventORM.run_id == run_id)
            .order_by(EventORM.seq.desc())
            .limit(1)
        ).scalar_one_or_none()
        prev_hash = last_event.entry_hash if last_event is not None else cls.GENESIS_HASH

        event_id = f"evt_{uuid4().hex[:14]}"
        parents = list(parent_event_ids or [])
        safe_payload = sanitize_payload(payload or {})
        payload_json = json.dumps(safe_payload, sort_keys=True, separators=(",", ":"))
        created_at = utc_now()
        created_at_iso = _iso_utc(created_at)

        entry_hash = _compute_entry_hash(
            event_id=event_id,
            run_id=run_id,
            event_type=event_type,
            agent_id=agent_id,
            action_id=action_id,
            parent_event_ids=parents,
            state_version=state_version,
            payload_json=payload_json,
            prev_hash=prev_hash,
            created_at_iso=created_at_iso,
        )

        row = EventORM(
            id=event_id,
            run_id=run_id,
            event_type=event_type,
            agent_id=agent_id,
            action_id=action_id,
            parent_event_ids_json=json.dumps(parents),
            state_version=state_version,
            payload_json=payload_json,
            prev_hash=prev_hash,
            entry_hash=entry_hash,
            created_at=created_at,
        )
        db.add(row)
        db.flush()
        return row

    @classmethod
    def verify_chain(cls, db: Session, run_id: str) -> ChainVerificationResult:
        rows = db.execute(
            select(EventORM).where(EventORM.run_id == run_id).order_by(EventORM.seq.asc())
        ).scalars().all()

        expected_prev = cls.GENESIS_HASH
        for row in rows:
            if row.prev_hash != expected_prev:
                return ChainVerificationResult(
                    run_id=run_id,
                    valid=False,
                    event_count=len(rows),
                    head_hash=expected_prev,
                    broken_at_seq=row.seq,
                    reason="prev_hash mismatch",
                )
            recomputed = _compute_entry_hash(
                event_id=row.id,
                run_id=row.run_id,
                event_type=row.event_type,
                agent_id=row.agent_id,
                action_id=row.action_id,
                parent_event_ids=json.loads(row.parent_event_ids_json),
                state_version=row.state_version,
                payload_json=row.payload_json,
                prev_hash=row.prev_hash,
                created_at_iso=_iso_utc(row.created_at),
            )
            if recomputed != row.entry_hash:
                return ChainVerificationResult(
                    run_id=run_id,
                    valid=False,
                    event_count=len(rows),
                    head_hash=expected_prev,
                    broken_at_seq=row.seq,
                    reason="entry_hash mismatch (row modified)",
                )
            expected_prev = row.entry_hash

        return ChainVerificationResult(
            run_id=run_id,
            valid=True,
            event_count=len(rows),
            head_hash=expected_prev,
        )
