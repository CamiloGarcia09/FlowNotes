import re
from dataclasses import dataclass
from datetime import date, datetime
from typing import Optional

from .initiatives import normalize_categories

NOTE_IMAGE_PATH = r'/notas/imagenes/([0-9a-f]{32})'
NOTE_IMAGE_REFERENCE = re.compile(NOTE_IMAGE_PATH + r'(?![0-9a-zA-Z])')
NOTE_IMAGE_MARKUP = re.compile(r'!\[[^\]\n]*\]\(' + NOTE_IMAGE_PATH + r'\)')


@dataclass(frozen=True)
class NoteImage:
    media_type: str
    content: bytes


@dataclass(frozen=True)
class NoteDetails:
    title: str
    content: str = ''
    initiative_ids: tuple[int, ...] = ()
    categories: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        title = self.title.strip()
        if not title:
            raise ValueError('Escribe un título para la nota.')
        object.__setattr__(self, 'title', title)
        object.__setattr__(self, 'initiative_ids', tuple(dict.fromkeys(self.initiative_ids)))
        object.__setattr__(self, 'categories', normalize_categories(self.categories))


@dataclass(frozen=True)
class Note:
    id: int
    details: NoteDetails
    updated_at: datetime
    created_on: date


@dataclass(frozen=True)
class SearchResult:
    id: int
    title: str
    text: str
    initiative_id: Optional[int]
    initiative_name: str
    archived: bool
