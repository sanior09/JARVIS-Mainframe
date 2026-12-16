"""
jarvis_core/event_bus.py
─────────────────────────────────────────────────────────────────────────────
Lightweight Event-Driven Bus & Dependency Injection Service Registry (Phase B — Section 4).

Purpose:
- Decouples core subsystems (`jarvis.py`, `ai_router`, `dynamic_island`,
  `security_approval_gate`, `agent_office`, `swarm`, `local_engine`) so they
  communicate via typed events or service lookup rather than circular imports.
- Thread-safe with a bounded ring buffer for observability without memory growth.
"""

from __future__ import annotations

import logging
import threading
import time
from collections import deque
from dataclasses import asdict, dataclass, field
from typing import Any, Callable, Deque, Dict, List, Optional

logger = logging.getLogger("JARVIS.EventBus")

EventHandler = Callable[["Event"], None]


@dataclass(frozen=True)
class Event:
    topic: str
    payload: Dict[str, Any] = field(default_factory=dict)
    source: str = "system"
    timestamp: float = field(default_factory=time.time)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


class EventBus:
    """Thread-safe pub/sub event bus with bounded history and isolated subscriber errors."""

    def __init__(self, max_history: int = 200) -> None:
        self._lock = threading.RLock()
        self._subscribers: Dict[str, List[EventHandler]] = {}
        self._history: Deque[Event] = deque(maxlen=max(10, int(max_history)))

    def subscribe(self, topic: str, handler: EventHandler) -> None:
        with self._lock:
            handlers = self._subscribers.setdefault(topic, [])
            if handler not in handlers:
                handlers.append(handler)

    def unsubscribe(self, topic: str, handler: EventHandler) -> None:
        with self._lock:
            handlers = self._subscribers.get(topic)
            if handlers and handler in handlers:
                handlers.remove(handler)

    def publish(self, topic: str, payload: Optional[Dict[str, Any]] = None, source: str = "system") -> Event:
        evt = Event(topic=topic, payload=dict(payload or {}), source=source)
        with self._lock:
            self._history.append(evt)
            targets = list(self._subscribers.get(topic, [])) + list(self._subscribers.get("*", []))

        for handler in targets:
            try:
                handler(evt)
            except Exception as exc:
                logger.warning(f"[EventBus] Subscriber error on topic '{topic}': {exc}")
        return evt

    def get_recent_events(self, topic: Optional[str] = None, limit: int = 50) -> List[Dict[str, Any]]:
        with self._lock:
            items = list(self._history)
        if topic:
            items = [e for e in items if e.topic == topic]
        return [e.to_dict() for e in items[-max(1, limit) :]]

    def clear_history(self) -> None:
        with self._lock:
            self._history.clear()

    def stats(self) -> Dict[str, Any]:
        with self._lock:
            return {
                "topics": {k: len(v) for k, v in self._subscribers.items()},
                "history_size": len(self._history),
                "history_capacity": self._history.maxlen,
            }


class ServiceRegistry:
    """
    Lightweight Dependency Injection container to break circular `import jarvis`
    dependencies across cognitive, learning, evolution, and UI modules.
    """

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._services: Dict[str, Any] = {}

    def register(self, name: str, service: Any) -> None:
        with self._lock:
            self._services[name] = service

    def get(self, name: str, default: Any = None) -> Any:
        with self._lock:
            return self._services.get(name, default)

    def has(self, name: str) -> bool:
        with self._lock:
            return name in self._services

    def unregister(self, name: str) -> None:
        with self._lock:
            self._services.pop(name, None)

    def list_services(self) -> List[str]:
        with self._lock:
            return sorted(self._services.keys())


_GLOBAL_EVENT_BUS = EventBus()
_GLOBAL_SERVICES = ServiceRegistry()


def get_event_bus() -> EventBus:
    return _GLOBAL_EVENT_BUS


def get_service_registry() -> ServiceRegistry:
    return _GLOBAL_SERVICES
