import sqlite3
import unicodedata
from contextlib import closing, contextmanager
from datetime import date, datetime
from itertools import groupby
from pathlib import Path
from typing import Iterator, List, Optional, Tuple

from .initiatives import (
    Activity, BlockageDetails, Initiative, InitiativeDetails, Priority, Status, TimelineEntry, Tracking, WorkspaceUpdate,
)
from .notes import NOTE_IMAGE_REFERENCE, Note, NoteDetails, NoteImage, SearchResult
from .sprints import Sprint, SprintActivity

DATABASE_APPLICATION_ID = 0x464C4E4F
DATABASE_SCHEMA_VERSION = 9


def _search_text(value: str) -> str:
    return ''.join(char for char in unicodedata.normalize('NFKD', value.casefold()) if not unicodedata.combining(char))


class InitiativeRepository:
    def __init__(self, database_path: Path) -> None:
        self.database_path = database_path

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.database_path)
        connection.row_factory = sqlite3.Row
        connection.execute('PRAGMA foreign_keys = ON')
        return connection

    @contextmanager
    def _write(self) -> Iterator[sqlite3.Connection]:
        with closing(self._connect()) as connection, connection:
            connection.execute('BEGIN IMMEDIATE')
            yield connection

    def initialize(self) -> None:
        self.database_path.parent.mkdir(parents=True, exist_ok=True)
        with closing(self._connect()) as connection, connection:
            application_id = connection.execute('PRAGMA application_id').fetchone()[0]
            version = connection.execute('PRAGMA user_version').fetchone()[0]
            if application_id not in (0, DATABASE_APPLICATION_ID) or version > DATABASE_SCHEMA_VERSION:
                raise sqlite3.DatabaseError('La base de datos no es compatible con esta versión de FlowNotes.')
            connection.executescript("""
                BEGIN IMMEDIATE;
                CREATE TABLE IF NOT EXISTS initiatives (
                    id INTEGER PRIMARY KEY,
                    name TEXT NOT NULL,
                    description TEXT NOT NULL,
                    status TEXT NOT NULL,
                    priority TEXT NOT NULL,
                    start_date TEXT,
                    due_date TEXT,
                    created_on TEXT,
                    archived INTEGER NOT NULL DEFAULT 0
                );
                CREATE TABLE IF NOT EXISTS categories (
                    id INTEGER PRIMARY KEY,
                    name TEXT NOT NULL,
                    normalized_name TEXT NOT NULL UNIQUE
                );
                CREATE TABLE IF NOT EXISTS initiative_categories (
                    initiative_id INTEGER NOT NULL REFERENCES initiatives(id),
                    category_id INTEGER NOT NULL REFERENCES categories(id),
                    PRIMARY KEY (initiative_id, category_id)
                );
                CREATE TABLE IF NOT EXISTS activities (
                    id INTEGER PRIMARY KEY,
                    initiative_id INTEGER NOT NULL REFERENCES initiatives(id),
                    title TEXT NOT NULL,
                    description TEXT NOT NULL DEFAULT '',
                    created_on TEXT,
                    completed_on TEXT,
                    completed INTEGER NOT NULL DEFAULT 0 CHECK (completed IN (0, 1)),
                    is_next INTEGER NOT NULL DEFAULT 0 CHECK (is_next IN (0, 1)),
                    CHECK (completed = 0 OR is_next = 0),
                    UNIQUE (initiative_id, id)
                );
                CREATE UNIQUE INDEX IF NOT EXISTS one_next_activity
                    ON activities(initiative_id) WHERE is_next = 1;
                CREATE TABLE IF NOT EXISTS blockages (
                    id INTEGER PRIMARY KEY,
                    initiative_id INTEGER NOT NULL REFERENCES initiatives(id),
                    activity_id INTEGER,
                    reason TEXT NOT NULL,
                    dependency TEXT NOT NULL,
                    opened_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%d %H:%M:%f', 'now', 'localtime')),
                    resolved_at TEXT,
                    FOREIGN KEY (initiative_id, activity_id) REFERENCES activities(initiative_id, id)
                );
                CREATE UNIQUE INDEX IF NOT EXISTS one_open_initiative_blockage
                    ON blockages(initiative_id) WHERE activity_id IS NULL AND resolved_at IS NULL;
                CREATE UNIQUE INDEX IF NOT EXISTS one_open_activity_blockage
                    ON blockages(activity_id) WHERE resolved_at IS NULL;
                CREATE INDEX IF NOT EXISTS initiative_blockages ON blockages(initiative_id);
                CREATE TABLE IF NOT EXISTS advances (
                    id INTEGER PRIMARY KEY,
                    initiative_id INTEGER NOT NULL REFERENCES initiatives(id),
                    entry_date TEXT NOT NULL,
                    description TEXT NOT NULL,
                    recorded_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%d %H:%M:%f', 'now', 'localtime')),
                    activity_id INTEGER REFERENCES activities(id)
                );
                CREATE INDEX IF NOT EXISTS initiative_advances ON advances(initiative_id);
                CREATE TABLE IF NOT EXISTS notes (
                    id INTEGER PRIMARY KEY,
                    title TEXT NOT NULL,
                    content TEXT NOT NULL,
                    created_on TEXT NOT NULL DEFAULT (date('now', 'localtime')),
                    updated_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%d %H:%M:%f', 'now', 'localtime'))
                );
                CREATE TABLE IF NOT EXISTS note_initiatives (
                    note_id INTEGER NOT NULL REFERENCES notes(id),
                    initiative_id INTEGER NOT NULL REFERENCES initiatives(id),
                    PRIMARY KEY (note_id, initiative_id)
                );
                CREATE INDEX IF NOT EXISTS notes_by_initiative ON note_initiatives(initiative_id);
                CREATE TABLE IF NOT EXISTS note_activities (
                    note_id INTEGER NOT NULL REFERENCES notes(id) ON DELETE CASCADE,
                    activity_id INTEGER NOT NULL REFERENCES activities(id) ON DELETE CASCADE,
                    PRIMARY KEY (note_id, activity_id)
                );
                CREATE INDEX IF NOT EXISTS notes_by_activity ON note_activities(activity_id);
                CREATE TABLE IF NOT EXISTS note_categories (
                    note_id INTEGER NOT NULL REFERENCES notes(id) ON DELETE CASCADE,
                    category_id INTEGER NOT NULL REFERENCES categories(id),
                    PRIMARY KEY (note_id, category_id)
                );
                CREATE TABLE IF NOT EXISTS note_images (
                    id TEXT PRIMARY KEY,
                    note_id INTEGER NOT NULL REFERENCES notes(id) ON DELETE CASCADE,
                    media_type TEXT NOT NULL CHECK (media_type IN ('image/png', 'image/jpeg', 'image/webp')),
                    content BLOB NOT NULL
                );
                CREATE INDEX IF NOT EXISTS images_by_note ON note_images(note_id);
                CREATE TABLE IF NOT EXISTS recent_work (
                    initiative_id INTEGER PRIMARY KEY REFERENCES initiatives(id),
                    activity_id INTEGER NOT NULL,
                    action TEXT NOT NULL,
                    occurred_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%d %H:%M:%f', 'now', 'localtime')),
                    FOREIGN KEY (initiative_id, activity_id) REFERENCES activities(initiative_id, id)
                );
                CREATE TABLE IF NOT EXISTS sprint_settings (
                    id INTEGER PRIMARY KEY CHECK (id = 1),
                    starts_on TEXT NOT NULL
                );
            """)
            initiative_columns = {column['name'] for column in connection.execute('PRAGMA table_info(initiatives)')}
            if 'created_on' not in initiative_columns:
                connection.execute('ALTER TABLE initiatives ADD COLUMN created_on TEXT')
            advance_columns = {column['name'] for column in connection.execute('PRAGMA table_info(advances)')}
            if 'activity_id' not in advance_columns:
                connection.execute('ALTER TABLE advances ADD COLUMN activity_id INTEGER REFERENCES activities(id)')
            activity_columns = {column['name'] for column in connection.execute('PRAGMA table_info(activities)')}
            if 'description' not in activity_columns:
                connection.execute("ALTER TABLE activities ADD COLUMN description TEXT NOT NULL DEFAULT ''")
            if 'created_on' not in activity_columns:
                connection.execute('ALTER TABLE activities ADD COLUMN created_on TEXT')
                connection.execute("""
                    UPDATE activities SET created_on = (
                        SELECT substr(occurred_at, 1, 10) FROM recent_work
                        WHERE activity_id = activities.id AND action = 'Actividad añadida'
                    )
                """)
            if 'completed_on' not in activity_columns:
                connection.execute('ALTER TABLE activities ADD COLUMN completed_on TEXT')
                connection.execute("""
                    UPDATE activities SET completed_on = (
                        SELECT substr(occurred_at, 1, 10) FROM recent_work
                        WHERE activity_id = activities.id AND action = 'Actividad completada'
                    ) WHERE completed = 1
                """)
            note_columns = {column['name'] for column in connection.execute('PRAGMA table_info(notes)')}
            if 'created_on' not in note_columns:
                connection.execute('ALTER TABLE notes ADD COLUMN created_on TEXT')
                connection.execute('UPDATE notes SET created_on = substr(updated_at, 1, 10)')
            connection.execute('CREATE INDEX IF NOT EXISTS notes_created_on ON notes(created_on)')
            connection.execute("""
                CREATE INDEX IF NOT EXISTS activities_sprint_date ON activities(COALESCE(completed_on, created_on))
            """)
            connection.execute(f'PRAGMA application_id = {DATABASE_APPLICATION_ID}')
            if version < 6:
                connection.execute('UPDATE initiatives SET archived = 0 WHERE archived = 1')
            connection.execute(f'PRAGMA user_version = {DATABASE_SCHEMA_VERSION}')

    def create(self, details: InitiativeDetails) -> int:
        with closing(self._connect()) as connection, connection:
            cursor = connection.execute("""
                INSERT INTO initiatives (name, description, status, priority, start_date, due_date, created_on)
                VALUES (?, ?, ?, ?, ?, ?, date('now', 'localtime'))
            """, self._values(details))
            initiative_id = cursor.lastrowid
            self._set_categories(connection, initiative_id, details.categories)
        return initiative_id

    def update(
        self, initiative_id: int, details: InitiativeDetails, blockage: Optional[BlockageDetails] = None
    ) -> bool:
        if details.status == Status.BLOCKED and blockage is None:
            raise ValueError('Escribe el motivo del bloqueo.')
        with closing(self._connect()) as connection, connection:
            cursor = connection.execute("""
                UPDATE initiatives
                SET name = ?, description = ?, status = ?, priority = ?, start_date = ?, due_date = ?
                WHERE id = ?
            """, (*self._values(details), initiative_id))
            if not cursor.rowcount:
                return False
            connection.execute(
                'DELETE FROM initiative_categories WHERE initiative_id = ?', (initiative_id,)
            )
            self._set_categories(connection, initiative_id, details.categories)
            self._change_blockage(
                connection, initiative_id, None, blockage if details.status == Status.BLOCKED else None
            )
        return True

    @staticmethod
    def _values(details: InitiativeDetails) -> tuple:
        return (
            details.name,
            details.description,
            details.status.value,
            details.priority.value,
            details.start_date.isoformat() if details.start_date else None,
            details.due_date.isoformat() if details.due_date else None,
        )

    @staticmethod
    def _set_categories(
        connection: sqlite3.Connection, item_id: int, categories: Tuple[str, ...], *, note: bool = False,
    ) -> None:
        for category in categories:
            key = category.casefold()
            connection.execute("""
                INSERT INTO categories (name, normalized_name) VALUES (?, ?)
                ON CONFLICT(normalized_name) DO NOTHING
            """, (category, key))
            table, column = ('note_categories', 'note_id') if note else ('initiative_categories', 'initiative_id')
            connection.execute(f"""
                INSERT INTO {table} ({column}, category_id)
                SELECT ?, id FROM categories WHERE normalized_name = ?
            """, (item_id, key))

    def category_names(self) -> List[str]:
        with closing(self._connect()) as connection:
            return [
                row['name'] for row in connection.execute(
                    'SELECT name FROM categories ORDER BY normalized_name'
                )
            ]

    def initiative_names(self) -> dict[int, str]:
        with closing(self._connect()) as connection:
            return {
                row['id']: f"{row['name']} (archivada)" if row['archived'] else row['name']
                for row in connection.execute('SELECT id, name, archived FROM initiatives ORDER BY archived, name, id')
            }

    def note_category_names(self) -> List[str]:
        with closing(self._connect()) as connection:
            return [row['name'] for row in connection.execute("""
                SELECT c.name FROM categories AS c
                WHERE EXISTS (SELECT 1 FROM note_categories WHERE category_id = c.id)
                ORDER BY c.normalized_name
            """)]

    def delete_note_category(self, name: str) -> bool:
        with self._write() as connection:
            category = connection.execute(
                'SELECT id FROM categories WHERE normalized_name = ?', (name.casefold(),),
            ).fetchone()
            if category is None:
                return False
            category_id = category['id']
            removed = connection.execute('DELETE FROM note_categories WHERE category_id = ?', (category_id,))
            if removed.rowcount:
                connection.execute("""
                    DELETE FROM categories WHERE id = ?
                    AND NOT EXISTS (SELECT 1 FROM initiative_categories WHERE category_id = ?)
                """, (category_id, category_id))
            return bool(removed.rowcount)

    def note_activity_options(self) -> dict[int, tuple[int, str]]:
        with closing(self._connect()) as connection:
            return {
                row['id']: (row['initiative_id'], row['title'])
                for row in connection.execute("""
                    SELECT a.id, a.initiative_id, a.title
                    FROM activities AS a JOIN initiatives AS i ON i.id = a.initiative_id
                    ORDER BY i.name COLLATE NOCASE, i.id, a.title COLLATE NOCASE, a.id
                """)
            }

    def save_note(
        self, details: NoteDetails, note_id: Optional[int] = None, *, images: Optional[dict[str, NoteImage]] = None,
    ) -> int:
        with self._write() as connection:
            if note_id is None:
                cursor = connection.execute(
                    "INSERT INTO notes (title, content, created_on) VALUES (?, ?, date('now', 'localtime'))",
                    (details.title, details.content),
                )
                note_id = cursor.lastrowid
            else:
                cursor = connection.execute("""
                    UPDATE notes SET title = ?, content = ?,
                                     updated_at = strftime('%Y-%m-%d %H:%M:%f', 'now', 'localtime')
                    WHERE id = ?
                """, (details.title, details.content, note_id))
                if not cursor.rowcount:
                    raise ValueError('No se encontró la nota.')
                connection.execute('DELETE FROM note_initiatives WHERE note_id = ?', (note_id,))
                connection.execute('DELETE FROM note_categories WHERE note_id = ?', (note_id,))
                connection.execute('DELETE FROM note_activities WHERE note_id = ?', (note_id,))
            self._set_categories(connection, note_id, details.categories, note=True)
            connection.executemany(
                'INSERT INTO note_initiatives (note_id, initiative_id) VALUES (?, ?)',
                ((note_id, initiative_id) for initiative_id in details.initiative_ids),
            )
            connection.executemany(
                'INSERT INTO note_activities (note_id, activity_id) VALUES (?, ?)',
                ((note_id, activity_id) for activity_id in details.activity_ids),
            )
            image_ids = set(NOTE_IMAGE_REFERENCE.findall(details.content))
            stored = connection.execute('SELECT id FROM note_images WHERE note_id = ?', (note_id,)).fetchall()
            stored_ids = {row['id'] for row in stored}
            connection.executemany(
                'DELETE FROM note_images WHERE note_id = ? AND id = ?',
                ((note_id, image_id) for image_id in stored_ids - image_ids),
            )
            connection.executemany(
                'INSERT INTO note_images (id, note_id, media_type, content) VALUES (?, ?, ?, ?)',
                (
                    (image_id, note_id, image.media_type, image.content)
                    for image_id, image in (images or {}).items()
                    if image_id in image_ids and image_id not in stored_ids
                ),
            )
        return note_id

    def get_note_image(self, image_id: str) -> Optional[NoteImage]:
        with closing(self._connect()) as connection:
            row = connection.execute(
                'SELECT media_type, content FROM note_images WHERE id = ?', (image_id,)
            ).fetchone()
        return NoteImage(row['media_type'], row['content']) if row is not None else None

    def get_note(self, note_id: int) -> Optional[Note]:
        notes = self._select_notes('n.id = ?', (note_id,))
        return notes[0] if notes else None

    def delete_note(self, note_id: int) -> None:
        with self._write() as connection:
            connection.execute('DELETE FROM note_initiatives WHERE note_id = ?', (note_id,))
            result = connection.execute('DELETE FROM notes WHERE id = ?', (note_id,))
            if not result.rowcount:
                raise ValueError('No se encontró la nota.')

    def list_notes(self, initiative_id: Optional[int] = None) -> list[Note]:
        if initiative_id is None:
            return self._select_notes('1', ())
        return self._select_notes("""
            EXISTS (SELECT 1 FROM note_initiatives WHERE note_id = n.id AND initiative_id = ?)
            OR EXISTS (
                SELECT 1 FROM activities AS a JOIN note_activities AS na ON na.activity_id = a.id
                WHERE a.initiative_id = ? AND na.note_id = n.id
            )
        """, (initiative_id, initiative_id))

    def _select_notes(self, condition: str, parameters: tuple) -> list[Note]:
        with closing(self._connect()) as connection:
            rows = connection.execute(f"""
                SELECT n.id, n.title, n.content, n.updated_at, n.created_on, l.initiative_id, c.name AS category,
                       (SELECT group_concat(activity_id) FROM note_activities WHERE note_id = n.id) AS activity_ids
                FROM notes AS n LEFT JOIN note_initiatives AS l ON l.note_id = n.id
                LEFT JOIN note_categories AS nc ON nc.note_id = n.id
                LEFT JOIN categories AS c ON c.id = nc.category_id
                WHERE {condition}
                ORDER BY n.updated_at DESC, n.id DESC, l.initiative_id, c.normalized_name
            """, parameters)
            notes = []
            for note_id, group in groupby(rows, key=lambda row: row['id']):
                rows_for_note = list(group)
                first = rows_for_note[0]
                linked_ids = tuple(dict.fromkeys(row['initiative_id'] for row in rows_for_note if row['initiative_id'] is not None))
                categories = tuple(dict.fromkeys(row['category'] for row in rows_for_note if row['category'] is not None))
                notes.append(Note(
                    note_id,
                    NoteDetails(
                        first['title'], first['content'], linked_ids, categories,
                        activity_ids=tuple(map(int, first['activity_ids'].split(','))) if first['activity_ids'] else (),
                    ),
                    datetime.fromisoformat(first['updated_at']),
                    date.fromisoformat(first['created_on']),
                ))
        return notes

    def search(self, query: str) -> dict[str, list[SearchResult]]:
        terms = _search_text(query).split()
        if not terms:
            return {}

        def matches(value: str) -> bool:
            text = _search_text(value)
            return all(term in text for term in terms)

        with closing(self._connect()) as connection:
            connection.create_function('matches_query', 1, matches, deterministic=True)
            rows = connection.execute("""
                WITH entries(kind, id, title, text, initiative_id, initiative_name, archived) AS (
                    SELECT 'Iniciativas', id, name, description, id, '', archived FROM initiatives
                    UNION ALL
                    SELECT 'Actividades', a.id, a.title, a.description, i.id, i.name, i.archived
                    FROM activities AS a JOIN initiatives AS i ON i.id = a.initiative_id
                    UNION ALL
                    SELECT 'Avances', a.id, '', a.description, i.id, i.name, i.archived
                    FROM advances AS a JOIN initiatives AS i ON i.id = a.initiative_id
                    UNION ALL
                    SELECT 'Notas', id, title, content, NULL, '', 0 FROM notes
                ), ranked AS (
                    SELECT *, row_number() OVER (PARTITION BY kind ORDER BY archived, id DESC) AS position
                    FROM entries WHERE matches_query(title || ' ' || text)
                )
                SELECT * FROM ranked WHERE position <= 25 ORDER BY kind, position
            """)
            groups = {}
            for row in rows:
                groups.setdefault(row['kind'], []).append(SearchResult(
                    row['id'], row['title'], row['text'], row['initiative_id'],
                    row['initiative_name'], bool(row['archived']),
                ))
        return groups

    def get(self, initiative_id: int) -> Optional[Initiative]:
        initiatives = self._select('i.id = ?', (initiative_id,))
        return initiatives[0] if initiatives else None

    def list(self, archived: bool = False, category: Optional[str] = None) -> List[Initiative]:
        if category is None:
            return self._select('i.archived = ?', (archived,))
        return self._select("""
            i.archived = ? AND EXISTS (
                SELECT 1 FROM initiative_categories AS link
                JOIN categories AS filter_category ON filter_category.id = link.category_id
                WHERE link.initiative_id = i.id AND filter_category.normalized_name = ?
            )
        """, (archived, category.casefold()))

    @staticmethod
    def _activity_title(title: str) -> str:
        if not title.strip():
            raise ValueError('Escribe un nombre para la actividad.')
        return title.strip()

    def add_activity(self, initiative_id: int, title: str, description: str = '') -> None:
        with closing(self._connect()) as connection, connection:
            result = connection.execute(
                """INSERT INTO activities (initiative_id, title, description, created_on)
                   VALUES (?, ?, ?, date('now', 'localtime'))""",
                (initiative_id, self._activity_title(title), description.strip()),
            )
            self._remember_work(connection, initiative_id, result.lastrowid, 'Actividad añadida')

    def update_activity(self, initiative_id: int, activity_id: int, title: str, description: str) -> None:
        with closing(self._connect()) as connection, connection:
            result = connection.execute("""
                UPDATE activities SET title = ?, description = ? WHERE initiative_id = ? AND id = ?
            """, (self._activity_title(title), description.strip(), initiative_id, activity_id))
            if not result.rowcount:
                raise ValueError('No se encontró la actividad.')
            self._remember_work(connection, initiative_id, activity_id, 'Actividad editada')

    def set_activity_completed(self, initiative_id: int, activity_id: int, completed: bool) -> None:
        with self._write() as connection:
            activity = self._activity(connection, initiative_id, activity_id)
            if completed and activity['blocked']:
                raise ValueError('Desbloquea la actividad antes de completarla.')
            connection.execute("""
                UPDATE activities
                SET completed = :completed,
                    is_next = CASE WHEN :completed THEN 0 ELSE is_next END,
                    completed_on = CASE
                        WHEN NOT :completed THEN NULL
                        WHEN completed = 0 THEN date('now', 'localtime')
                        ELSE completed_on
                    END
                WHERE id = :activity_id
            """, {'completed': completed, 'activity_id': activity_id})
            if bool(activity['completed']) != completed:
                action = 'Actividad completada' if completed else 'Actividad reabierta'
                self._remember_work(connection, initiative_id, activity_id, action)

    def set_next_activity(self, initiative_id: int, activity_id: int, selected: bool) -> None:
        with self._write() as connection:
            activity = self._activity(connection, initiative_id, activity_id)
            if selected:
                if activity['completed'] or activity['blocked']:
                    raise ValueError('Elige una actividad pendiente y sin bloqueo.')
                connection.execute(
                    'UPDATE activities SET is_next = 0 WHERE initiative_id = ? AND is_next = 1', (initiative_id,)
                )
            connection.execute('UPDATE activities SET is_next = ? WHERE id = ?', (selected, activity_id))
            if selected:
                self._remember_work(connection, initiative_id, activity_id, 'Próximo paso elegido')

    @staticmethod
    def _remember_work(
        connection: sqlite3.Connection, initiative_id: int, activity_id: int, action: str,
    ) -> None:
        connection.execute("""
            INSERT INTO recent_work (initiative_id, activity_id, action) VALUES (?, ?, ?)
            ON CONFLICT(initiative_id) DO UPDATE SET
                activity_id = excluded.activity_id, action = excluded.action, occurred_at = excluded.occurred_at
        """, (initiative_id, activity_id, action))

    def workspace_updates(self) -> List[WorkspaceUpdate]:
        with closing(self._connect()) as connection:
            rows = connection.execute("""
                WITH events(occurred_at, title, action, initiative_id, activity_id, advance_id, note_id, priority) AS (
                    SELECT w.occurred_at, a.title, w.action, w.initiative_id, w.activity_id, NULL, NULL, 3
                    FROM recent_work AS w JOIN activities AS a ON a.id = w.activity_id
                    UNION ALL
                    SELECT recorded_at, description, 'Avance registrado', initiative_id, activity_id, id, NULL, 2
                    FROM advances
                    UNION ALL
                    SELECT updated_at, title, 'Nota guardada', NULL, NULL, NULL, id, 1 FROM notes
                ), ranked AS (
                    SELECT e.*, coalesce(i.name, '') AS initiative_name,
                           row_number() OVER (PARTITION BY e.initiative_id
                               ORDER BY e.occurred_at DESC, e.priority DESC, e.advance_id DESC, e.note_id DESC) AS position
                    FROM events AS e LEFT JOIN initiatives AS i ON i.id = e.initiative_id
                    WHERE e.initiative_id IS NULL OR i.archived = 0
                )
                SELECT * FROM ranked WHERE position = 1
                ORDER BY occurred_at DESC, priority DESC, initiative_id DESC
            """)
            return [
                WorkspaceUpdate(
                    datetime.fromisoformat(row['occurred_at']), row['title'], row['action'],
                    row['initiative_id'], row['initiative_name'], row['activity_id'], row['advance_id'], row['note_id'],
                )
                for row in rows
            ]

    def sprint_anchor(self) -> Optional[date]:
        with closing(self._connect()) as connection:
            row = connection.execute('SELECT starts_on FROM sprint_settings WHERE id = 1').fetchone()
        return date.fromisoformat(row['starts_on']) if row else None

    def set_sprint_anchor(self, day: date) -> bool:
        with closing(self._connect()) as connection, connection:
            cursor = connection.execute("""
                INSERT INTO sprint_settings (id, starts_on) VALUES (1, ?)
                ON CONFLICT(id) DO NOTHING
            """, (day.isoformat(),))
            return bool(cursor.rowcount)

    def sprint_activities(self, sprint: Sprint) -> List[SprintActivity]:
        with closing(self._connect()) as connection:
            rows = connection.execute("""
                SELECT a.id, a.title, a.description, a.initiative_id, i.name AS initiative_name,
                       i.archived, a.created_on, a.completed_on, a.completed
                FROM activities AS a JOIN initiatives AS i ON i.id = a.initiative_id
                WHERE COALESCE(a.completed_on, a.created_on) BETWEEN ? AND ?
                ORDER BY COALESCE(a.completed_on, a.created_on) DESC, a.id DESC
            """, (sprint.starts_on.isoformat(), sprint.ends_on.isoformat()))
            return [
                SprintActivity(
                    row['id'], row['title'], row['description'], row['initiative_id'], row['initiative_name'],
                    bool(row['archived']), date.fromisoformat(row['created_on']) if row['created_on'] else None,
                    date.fromisoformat(row['completed_on']) if row['completed_on'] else None, bool(row['completed']),
                )
                for row in rows
            ]

    def sprint_notes(self, sprint: Sprint) -> List[Note]:
        notes = self._select_notes(
            'n.created_on BETWEEN ? AND ?', (sprint.starts_on.isoformat(), sprint.ends_on.isoformat())
        )
        return sorted(notes, key=lambda note: (note.created_on, note.id), reverse=True)

    def set_activity_blockage(
        self, initiative_id: int, activity_id: int, blockage: Optional[BlockageDetails]
    ) -> None:
        with self._write() as connection:
            activity = self._activity(connection, initiative_id, activity_id)
            if blockage is not None:
                if activity['completed']:
                    raise ValueError('Reabre la actividad antes de marcarla como bloqueada.')
                connection.execute('UPDATE activities SET is_next = 0 WHERE id = ?', (activity_id,))
            self._change_blockage(connection, initiative_id, activity_id, blockage)

    @staticmethod
    def _activity(connection: sqlite3.Connection, initiative_id: int, activity_id: int) -> sqlite3.Row:
        activity = connection.execute("""
            SELECT a.completed, EXISTS (
                SELECT 1 FROM blockages WHERE activity_id = a.id AND resolved_at IS NULL
            ) AS blocked
            FROM activities AS a WHERE a.initiative_id = ? AND a.id = ?
        """, (initiative_id, activity_id)).fetchone()
        if activity is None:
            raise ValueError('No se encontró la actividad.')
        return activity

    @staticmethod
    def _change_blockage(
        connection: sqlite3.Connection, initiative_id: int, activity_id: Optional[int],
        blockage: Optional[BlockageDetails],
    ) -> None:
        current = connection.execute("""
            SELECT id FROM blockages
            WHERE initiative_id = ? AND activity_id IS ? AND resolved_at IS NULL
        """, (initiative_id, activity_id)).fetchone()
        if blockage is None:
            if current is not None:
                connection.execute("""
                    UPDATE blockages SET resolved_at = strftime('%Y-%m-%d %H:%M:%f', 'now', 'localtime')
                    WHERE id = ?
                """, (current['id'],))
        elif current is None:
            connection.execute("""
                INSERT INTO blockages (initiative_id, activity_id, reason, dependency) VALUES (?, ?, ?, ?)
            """, (initiative_id, activity_id, blockage.reason, blockage.dependency))
        else:
            connection.execute(
                'UPDATE blockages SET reason = ?, dependency = ? WHERE id = ?',
                (blockage.reason, blockage.dependency, current['id']),
            )

    def tracking(self, initiative_id: Optional[int] = None) -> dict[int, Tracking]:
        if initiative_id is None:
            condition, parameters = 'i.archived = 0 AND i.status != ?', (Status.COMPLETED.value,)
        else:
            condition, parameters = 'i.id = ?', (initiative_id,)

        with closing(self._connect()) as connection:
            rows = connection.execute(f"""
                SELECT i.id AS initiative_id, a.id AS activity_id, a.title, a.description, a.completed, a.is_next,
                       a.created_on, a.completed_on,
                       ib.reason AS initiative_reason, ib.dependency AS initiative_dependency,
                       ab.reason AS activity_reason, ab.dependency AS activity_dependency
                FROM initiatives AS i
                LEFT JOIN activities AS a ON a.initiative_id = i.id
                LEFT JOIN blockages AS ib
                    ON ib.initiative_id = i.id AND ib.activity_id IS NULL AND ib.resolved_at IS NULL
                LEFT JOIN blockages AS ab ON ab.activity_id = a.id AND ab.resolved_at IS NULL
                WHERE {condition}
                ORDER BY i.id, a.id
            """, parameters)
            tracking = {}
            for current_id, group in groupby(rows, key=lambda row: row['initiative_id']):
                group_rows = list(group)
                first = group_rows[0]
                tracking[current_id] = Tracking(
                    blockage=self._read_blockage(first, 'initiative'),
                    activities=tuple(
                        Activity(
                            id=row['activity_id'],
                            title=row['title'],
                            completed=bool(row['completed']),
                            is_next=bool(row['is_next']),
                            blockage=self._read_blockage(row, 'activity'),
                            description=row['description'],
                            created_on=date.fromisoformat(row['created_on']) if row['created_on'] else None,
                            completed_on=date.fromisoformat(row['completed_on']) if row['completed_on'] else None,
                        )
                        for row in group_rows if row['activity_id'] is not None
                    ),
                )
        return tracking

    @staticmethod
    def _read_blockage(row: sqlite3.Row, column_prefix: str) -> Optional[BlockageDetails]:
        reason = row[f'{column_prefix}_reason']
        return BlockageDetails(reason, row[f'{column_prefix}_dependency']) if reason is not None else None

    def record_advance(
        self, initiative_id: int, day: date, description: str, activity_id: Optional[int] = None,
    ) -> None:
        description = description.strip()
        if not description:
            raise ValueError('Describe el avance antes de registrarlo.')
        with self._write() as connection:
            if activity_id is not None:
                activity = self._activity(connection, initiative_id, activity_id)
                if activity['completed']:
                    raise ValueError('La actividad ya está completada. Elige otra o guarda el avance sin vincular.')
            connection.execute("""
                INSERT INTO advances (initiative_id, entry_date, description, activity_id) VALUES (?, ?, ?, ?)
            """, (initiative_id, day.isoformat(), description, activity_id))

    def update_advance(
        self, initiative_id: int, advance_id: int, day: date, description: str, activity_id: Optional[int] = None,
    ) -> None:
        description = description.strip()
        if not description:
            raise ValueError('Describe el avance antes de guardarlo.')
        with self._write() as connection:
            current = connection.execute(
                'SELECT activity_id FROM advances WHERE initiative_id = ? AND id = ?',
                (initiative_id, advance_id),
            ).fetchone()
            if current is None:
                raise ValueError('El avance ya no está disponible.')
            if activity_id is not None and activity_id != current['activity_id']:
                activity = self._activity(connection, initiative_id, activity_id)
                if activity['completed']:
                    raise ValueError('La actividad ya está completada. Elige otra o guarda el avance sin vincular.')
            connection.execute("""
                UPDATE advances SET entry_date = ?, description = ?, activity_id = ?
                WHERE initiative_id = ? AND id = ?
            """, (day.isoformat(), description, activity_id, initiative_id, advance_id))

    def timeline(self, initiative_id: int) -> List[TimelineEntry]:
        with closing(self._connect()) as connection:
            rows = connection.execute("""
                SELECT adv.entry_date AS day, adv.recorded_at, adv.id AS entry_id, 0 AS event_order, 'Avance' AS kind,
                       adv.description AS text, a.title AS activity, '' AS dependency, adv.activity_id
                FROM advances AS adv LEFT JOIN activities AS a ON a.id = adv.activity_id
                WHERE adv.initiative_id = :initiative_id
                UNION ALL
                SELECT substr(b.opened_at, 1, 10), b.opened_at, b.id, 1, 'Bloqueo', b.reason, a.title, b.dependency, b.activity_id
                FROM blockages AS b LEFT JOIN activities AS a ON a.id = b.activity_id
                WHERE b.initiative_id = :initiative_id
                UNION ALL
                SELECT substr(b.resolved_at, 1, 10), b.resolved_at, b.id, 2, 'Desbloqueo', b.reason, a.title, b.dependency,
                       b.activity_id
                FROM blockages AS b LEFT JOIN activities AS a ON a.id = b.activity_id
                WHERE b.initiative_id = :initiative_id AND b.resolved_at IS NOT NULL
                ORDER BY day DESC, recorded_at DESC, entry_id DESC, event_order DESC
            """, {'initiative_id': initiative_id})
            return [
                TimelineEntry(
                    date.fromisoformat(row['day']), row['kind'], row['text'],
                     row['activity'], row['dependency'], row['entry_id'], row['activity_id'],
                )
                for row in rows
            ]

    def _select(self, condition: str, parameters: tuple) -> List[Initiative]:
        # The condition comes from the fixed queries above; user input is bound separately.
        with closing(self._connect()) as connection:
            rows = connection.execute(f"""
                SELECT i.*, c.name AS category_name
                FROM initiatives AS i
                LEFT JOIN initiative_categories AS ic ON ic.initiative_id = i.id
                LEFT JOIN categories AS c ON c.id = ic.category_id
                WHERE {condition}
                ORDER BY CASE i.priority WHEN ? THEN 0 WHEN ? THEN 1 ELSE 2 END,
                         i.due_date IS NULL, i.due_date, i.id DESC, c.normalized_name
            """, (*parameters, Priority.HIGH.value, Priority.MEDIUM.value))
            initiatives = []
            for initiative_id, group in groupby(rows, key=lambda row: row['id']):
                first = next(group)
                categories = ()
                if first['category_name'] is not None:
                    categories = (first['category_name'], *(row['category_name'] for row in group))
                initiatives.append(Initiative(
                    id=initiative_id,
                    archived=bool(first['archived']),
                    created_on=date.fromisoformat(first['created_on']) if first['created_on'] else None,
                    details=InitiativeDetails(
                        name=first['name'],
                        description=first['description'],
                        status=Status(first['status']),
                        priority=Priority(first['priority']),
                        start_date=date.fromisoformat(first['start_date']) if first['start_date'] else None,
                        due_date=date.fromisoformat(first['due_date']) if first['due_date'] else None,
                        categories=categories,
                    ),
                ))
        return initiatives
