"""Bounded FIFO admission control for expensive chat generations."""

from __future__ import annotations

import asyncio
import time
from collections import deque
from dataclasses import dataclass
from typing import Callable, Deque, Optional


class AdmissionFull(RuntimeError):
    """Raised when both execution slots and the waiting queue are full."""


class AdmissionTimeout(RuntimeError):
    """Raised when a queued request waits longer than the configured limit."""


@dataclass
class AdmissionTicket:
    controller: "ChatAdmissionController"
    ticket_id: int
    reserved_at: float
    acquired: bool
    released: bool = False

    async def wait(self, timeout: float) -> float:
        """Wait for an execution slot and return queue time in seconds."""
        if self.acquired:
            return 0.0
        await self.controller._wait(self, timeout)
        return max(0.0, time.perf_counter() - self.reserved_at)

    async def release(self) -> None:
        if self.released:
            return
        self.released = True
        await self.controller._release(self)


class ChatAdmissionController:
    """Process-local FIFO controller with finite execution and queue capacity."""

    def __init__(
        self,
        max_running: int,
        max_queued: int,
        *,
        on_state: Optional[Callable[[int, int], None]] = None,
        on_overload: Optional[Callable[[str], None]] = None,
    ) -> None:
        self.max_running = max(1, int(max_running))
        self.max_queued = max(0, int(max_queued))
        self._active = 0
        self._next_ticket_id = 0
        self._queue: Deque[int] = deque()
        self._condition = asyncio.Condition()
        self._on_state = on_state
        self._on_overload = on_overload

    @property
    def active(self) -> int:
        return self._active

    @property
    def queued(self) -> int:
        return len(self._queue)

    def _publish_state(self) -> None:
        if self._on_state is not None:
            self._on_state(self._active, len(self._queue))

    def _publish_overload(self, reason: str) -> None:
        if self._on_overload is not None:
            self._on_overload(reason)

    async def reserve(self) -> AdmissionTicket:
        async with self._condition:
            self._next_ticket_id += 1
            ticket_id = self._next_ticket_id
            now = time.perf_counter()
            if self._active < self.max_running and not self._queue:
                self._active += 1
                ticket = AdmissionTicket(self, ticket_id, now, acquired=True)
                self._publish_state()
                return ticket
            if len(self._queue) >= self.max_queued:
                self._publish_overload("queue_full")
                raise AdmissionFull("chat queue is full")
            self._queue.append(ticket_id)
            ticket = AdmissionTicket(self, ticket_id, now, acquired=False)
            self._publish_state()
            return ticket

    async def _wait(self, ticket: AdmissionTicket, timeout: float) -> None:
        async def wait_for_turn() -> None:
            async with self._condition:
                await self._condition.wait_for(
                    lambda: (
                        bool(self._queue)
                        and self._queue[0] == ticket.ticket_id
                        and self._active < self.max_running
                    )
                )
                self._queue.popleft()
                self._active += 1
                ticket.acquired = True
                self._publish_state()

        try:
            await asyncio.wait_for(wait_for_turn(), timeout=max(0.01, timeout))
        except asyncio.TimeoutError as error:
            async with self._condition:
                try:
                    self._queue.remove(ticket.ticket_id)
                except ValueError:
                    pass
                self._publish_state()
                self._condition.notify_all()
            self._publish_overload("queue_timeout")
            raise AdmissionTimeout("chat queue wait timed out") from error

    async def _release(self, ticket: AdmissionTicket) -> None:
        async with self._condition:
            if ticket.acquired:
                self._active = max(0, self._active - 1)
                ticket.acquired = False
            else:
                try:
                    self._queue.remove(ticket.ticket_id)
                except ValueError:
                    pass
            self._publish_state()
            self._condition.notify_all()
