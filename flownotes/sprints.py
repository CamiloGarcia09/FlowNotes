from dataclasses import dataclass
from datetime import date
from typing import Optional

SPRINT_DAYS = 15


@dataclass(frozen=True)
class Sprint:
    number: int
    starts_on: date

    @property
    def ends_on(self) -> date:
        return date.fromordinal(min(self.starts_on.toordinal() + SPRINT_DAYS - 1, date.max.toordinal()))


@dataclass(frozen=True)
class SprintActivity:
    id: int
    title: str
    description: str
    initiative_id: int
    initiative_name: str
    archived: bool
    created_on: Optional[date]
    completed_on: Optional[date]
    completed: bool


def sprint_number(anchor: date, day: date) -> Optional[int]:
    elapsed = (day - anchor).days
    return elapsed // SPRINT_DAYS + 1 if elapsed >= 0 else None


def sprint_by_number(anchor: date, number: int) -> Optional[Sprint]:
    ordinal = anchor.toordinal() + (number - 1) * SPRINT_DAYS
    if number < 1 or ordinal > date.max.toordinal():
        return None
    return Sprint(number, date.fromordinal(ordinal))
