from dataclasses import dataclass
from datetime import date, datetime
from enum import Enum
from typing import Optional, Tuple


class Status(str, Enum):
    PENDING = 'Pendiente'
    IN_PROGRESS = 'En progreso'
    IN_REVIEW = 'En revisión'
    BLOCKED = 'Bloqueada'
    COMPLETED = 'Finalizada'


class Priority(str, Enum):
    LOW = 'Baja'
    MEDIUM = 'Media'
    HIGH = 'Alta'

def normalize_categories(values: tuple[str, ...]) -> tuple[str, ...]:
    categories = {}
    for value in values:
        category = ' '.join(value.split())
        if category:
            categories.setdefault(category.casefold(), category)
    return tuple(categories.values())

@dataclass(frozen=True)
class InitiativeDetails:
    name: str
    description: str = ''
    status: Status = Status.PENDING
    priority: Priority = Priority.MEDIUM
    start_date: Optional[date] = None
    due_date: Optional[date] = None
    categories: Tuple[str, ...] = ()

    def __post_init__(self) -> None:
        name = self.name.strip()
        if not name:
            raise ValueError('Escribe un nombre para la iniciativa.')
        if self.start_date and self.due_date and self.due_date < self.start_date:
            raise ValueError('La fecha de entrega no puede ser anterior a la de inicio.')

        object.__setattr__(self, 'name', name)
        object.__setattr__(self, 'description', self.description.strip())
        object.__setattr__(self, 'categories', normalize_categories(self.categories))


@dataclass(frozen=True)
class Initiative:
    id: int
    details: InitiativeDetails
    archived: bool
    created_on: Optional[date] = None


@dataclass(frozen=True)
class BlockageDetails:
    reason: str
    dependency: str = ''

    def __post_init__(self) -> None:
        reason = self.reason.strip()
        if not reason:
            raise ValueError('Escribe el motivo del bloqueo.')
        object.__setattr__(self, 'reason', reason)
        object.__setattr__(self, 'dependency', self.dependency.strip())


@dataclass(frozen=True)
class Activity:
    id: int
    title: str
    completed: bool
    is_next: bool
    blockage: Optional[BlockageDetails] = None
    description: str = ''
    created_on: Optional[date] = None
    completed_on: Optional[date] = None


@dataclass(frozen=True)
class Tracking:
    activities: Tuple[Activity, ...] = ()
    blockage: Optional[BlockageDetails] = None

    @property
    def pending_count(self) -> int:
        return sum(not activity.completed for activity in self.activities)

    @property
    def progress(self) -> Optional[int]:
        if not self.activities:
            return None
        completed = len(self.activities) - self.pending_count
        return completed * 100 // len(self.activities)

    @property
    def next_activity(self) -> Optional[Activity]:
        return next((activity for activity in self.activities if activity.is_next), None)


@dataclass(frozen=True)
class TimelineEntry:
    day: date
    kind: str
    text: str
    activity: Optional[str]
    dependency: str
    id: Optional[int] = None
    activity_id: Optional[int] = None


@dataclass(frozen=True)
class WorkspaceUpdate:
    occurred_at: datetime
    title: str
    action: str
    initiative_id: Optional[int]
    initiative_name: str
    activity_id: Optional[int]
    advance_id: Optional[int]
    note_id: Optional[int]
