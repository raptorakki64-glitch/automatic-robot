from collections import defaultdict
from typing import Callable


class EventBus:
    """In-memory pub/sub. Production: swap for SQS or Kafka."""

    def __init__(self):
        self._subs: dict[str, list[Callable]] = defaultdict(list)
        self.log: list[tuple[str, dict]] = []

    def subscribe(self, event_type: str, handler: Callable):
        self._subs[event_type].append(handler)

    def publish(self, event_type: str, payload: dict):
        self.log.append((event_type, payload))
        for handler in self._subs[event_type]:
            handler(payload)
