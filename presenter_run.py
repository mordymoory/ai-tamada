"""Состояние прогона без зависимости от интерфейса."""

from dataclasses import dataclass, field

import event_reporting


@dataclass
class PresenterRun:
    run_id: str
    planned_minutes: int
    cards: tuple[dict, ...]
    index: int = -1
    _logged: set[int] = field(default_factory=set, init=False)
    _summary: str | None = field(default=None, init=False)

    @property
    def current(self):
        if 0 <= self.index < len(self.cards):
            return self.cards[self.index]
        return None

    @property
    def finished(self):
        return self.index == len(self.cards)

    def advance(self):
        if not self.finished:
            self.index += 1

    def record_visible(self):
        card = self.current
        if card is None or self.index in self._logged:
            return
        event_reporting.log_block_shown(
            card["card_id"], self.index + 1, source="base", run_id=self.run_id
        )
        self._logged.add(self.index)

    def summary(self, *, save=True):
        if not self.finished:
            raise ValueError("Presenter run is not finished")
        if self._summary is not None:
            return self._summary
        arguments = {
            "planned_minutes": self.planned_minutes,
            "actual_minutes": sum(card["duration_min"] for card in self.cards),
            "block_count": len(self.cards),
            "run_id": self.run_id,
        }
        if not save:
            return event_reporting.summarize(**arguments, token="")
        self._summary = event_reporting.summarize(
            **arguments, journal_path=event_reporting.LOG
        )
        return self._summary
