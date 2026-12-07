import sqlite3
from contextlib import closing, contextmanager
from datetime import date
from itertools import groupby
from pathlib import Path
from typing import Iterator, List, Optional, Tuple

from .initiatives import (
    Activity, BlockageDetails, Initiative, InitiativeDetails, Priority, Status, TimelineEntry, Tracking,
)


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
        with closing(self._connect()) as connection:
            connection.executescript("""
                BEGIN;
                CREATE TABLE IF NOT EXISTS initiatives (
                    id INTEGER PRIMARY KEY,
                    name TEXT NOT NULL,
                    description TEXT NOT NULL,
                    status TEXT NOT NULL,
                    priority TEXT NOT NULL,
                    start_date TEXT,
                    due_date TEXT,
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
                    recorded_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%d %H:%M:%f', 'now', 'localtime'))
                );
                CREATE INDEX IF NOT EXISTS initiative_advances ON advances(initiative_id);
                COMMIT;
            """)

    def create(self, details: InitiativeDetails) -> int:
        with closing(self._connect()) as connection, connection:
            cursor = connection.execute("""
                INSERT INTO initiatives (name, description, status, priority, start_date, due_date)
                VALUES (?, ?, ?, ?, ?, ?)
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

    def set_archived(self, initiative_id: int, archived: bool) -> bool:
        with closing(self._connect()) as connection, connection:
            cursor = connection.execute(
                'UPDATE initiatives SET archived = ? WHERE id = ?', (archived, initiative_id)
            )
            return bool(cursor.rowcount)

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
        connection: sqlite3.Connection, initiative_id: int, categories: Tuple[str, ...]
    ) -> None:
        for category in categories:
            key = category.casefold()
            connection.execute("""
                INSERT INTO categories (name, normalized_name) VALUES (?, ?)
                ON CONFLICT(normalized_name) DO NOTHING
            """, (category, key))
            connection.execute("""
                INSERT INTO initiative_categories (initiative_id, category_id)
                SELECT ?, id FROM categories WHERE normalized_name = ?
            """, (initiative_id, key))

    def category_names(self) -> List[str]:
        with closing(self._connect()) as connection:
            return [
                row['name'] for row in connection.execute(
                    'SELECT name FROM categories ORDER BY normalized_name'
                )
            ]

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

    def add_activity(self, initiative_id: int, title: str) -> None:
        title = title.strip()
        if not title:
            raise ValueError('Escribe un nombre para la actividad.')
        with closing(self._connect()) as connection, connection:
            connection.execute(
                'INSERT INTO activities (initiative_id, title) VALUES (?, ?)', (initiative_id, title)
            )

    def set_activity_completed(self, initiative_id: int, activity_id: int, completed: bool) -> None:
        with self._write() as connection:
            activity = self._activity(connection, initiative_id, activity_id)
            if completed and activity['blocked']:
                raise ValueError('Desbloquea la actividad antes de completarla.')
            connection.execute("""
                UPDATE activities
                SET completed = ?, is_next = CASE WHEN ? THEN 0 ELSE is_next END
                WHERE id = ?
            """, (completed, completed, activity_id))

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
                SELECT i.id AS initiative_id, a.id AS activity_id, a.title, a.completed, a.is_next,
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
                        )
                        for row in group_rows if row['activity_id'] is not None
                    ),
                )
        return tracking

    @staticmethod
    def _read_blockage(row: sqlite3.Row, column_prefix: str) -> Optional[BlockageDetails]:
        reason = row[f'{column_prefix}_reason']
        return BlockageDetails(reason, row[f'{column_prefix}_dependency']) if reason is not None else None

    def record_advance(self, initiative_id: int, day: date, description: str) -> None:
        description = description.strip()
        if not description:
            raise ValueError('Describe el avance antes de registrarlo.')
        with closing(self._connect()) as connection, connection:
            connection.execute("""
                INSERT INTO advances (initiative_id, entry_date, description) VALUES (?, ?, ?)
            """, (initiative_id, day.isoformat(), description))

    def timeline(self, initiative_id: int) -> List[TimelineEntry]:
        with closing(self._connect()) as connection:
            rows = connection.execute("""
                SELECT entry_date AS day, recorded_at, id AS entry_id, 0 AS event_order, 'Avance' AS kind,
                       description AS text, NULL AS activity, '' AS dependency
                FROM advances WHERE initiative_id = :initiative_id
                UNION ALL
                SELECT substr(b.opened_at, 1, 10), b.opened_at, b.id, 1, 'Bloqueo', b.reason, a.title, b.dependency
                FROM blockages AS b LEFT JOIN activities AS a ON a.id = b.activity_id
                WHERE b.initiative_id = :initiative_id
                UNION ALL
                SELECT substr(b.resolved_at, 1, 10), b.resolved_at, b.id, 2, 'Desbloqueo', b.reason, a.title, b.dependency
                FROM blockages AS b LEFT JOIN activities AS a ON a.id = b.activity_id
                WHERE b.initiative_id = :initiative_id AND b.resolved_at IS NOT NULL
                ORDER BY day DESC, recorded_at DESC, entry_id DESC, event_order DESC
            """, {'initiative_id': initiative_id})
            return [
                TimelineEntry(date.fromisoformat(row['day']), row['kind'], row['text'], row['activity'], row['dependency'])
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
