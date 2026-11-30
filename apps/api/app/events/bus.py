from __future__ import annotations

import asyncio
import json
from collections import defaultdict
from typing import AsyncIterator

from sqlalchemy import select

from app.models.orm import EventORM
from app.models.schemas import EventOut


def orm_to_event_out(row: EventORM) -> EventOut:
    return EventOut(
        seq=row.seq,
        id=row.id,
        run_id=row.run_id,
        event_type=row.event_type,
        agent_id=row.agent_id,
        action_id=row.action_id,
        parent_event_ids=json.loads(row.parent_event_ids_json),
        state_version=row.state_version,
        payload=json.loads(row.payload_json),
        prev_hash=row.prev_hash,
        entry_hash=row.entry_hash,
        created_at=row.created_at,
    )


class EventBus:
    """In-process per-run event broadcaster with DB replay for SSE subscribers."""

    def __init__(self) -> None:
        self._subscribers: dict[str, set[asyncio.Queue[EventOut | None]]] = defaultdict(set)
        self._loop: asyncio.AbstractEventLoop | None = None

    def set_loop(self, loop: asyncio.AbstractEventLoop) -> None:
        self._loop = loop

    def publish_from_any_thread(self, event: EventOut) -> None:
        if self._loop and self._loop.is_running():
            self._loop.call_soon_threadsafe(self._dispatch, event)
        else:
            self._dispatch(event)

    def close_run_from_any_thread(self, run_id: str) -> None:
        if self._loop and self._loop.is_running():
            self._loop.call_soon_threadsafe(self._dispatch_close, run_id)
        else:
            self._dispatch_close(run_id)

    def _dispatch(self, event: EventOut) -> None:
        for queue in list(self._subscribers.get(event.run_id, ())):
            queue.put_nowait(event)

    def _dispatch_close(self, run_id: str) -> None:
        for queue in list(self._subscribers.get(run_id, ())):
            queue.put_nowait(None)

    async def subscribe_with_replay(
        self,
        db_factory,
        run_id: str,
        after_seq: int = 0,
        terminal_statuses: set[str] | None = None,
    ) -> AsyncIterator[EventOut]:
        queue: asyncio.Queue[EventOut | None] = asyncio.Queue()
        self._subscribers[run_id].add(queue)
        last_sent_seq = after_seq
        try:
            with db_factory() as db:
                rows = db.execute(
                    select(EventORM)
                    .where(EventORM.run_id == run_id, EventORM.seq > after_seq)
                    .order_by(EventORM.seq.asc())
                ).scalars().all()
                for row in rows:
                    ev = orm_to_event_out(row)
                    last_sent_seq = max(last_sent_seq, ev.seq)
                    yield ev

                from app.models.orm import RunORM

                run = db.get(RunORM, run_id)
                if run is not None and terminal_statuses and run.status in terminal_statuses:
                    return

            while True:
                try:
                    item = await asyncio.wait_for(queue.get(), timeout=15.0)
                except asyncio.TimeoutError:
                    # Check if run finished while idle
                    with db_factory() as db:
                        from app.models.orm import RunORM

                        run = db.get(RunORM, run_id)
                        if run is not None and terminal_statuses and run.status in terminal_statuses:
                            return
                    continue
                if item is None:
                    return
                if item.seq > last_sent_seq:
                    last_sent_seq = item.seq
                    yield item
        finally:
            self._subscribers[run_id].discard(queue)


_event_bus = EventBus()


def get_event_bus() -> EventBus:
    return _event_bus
