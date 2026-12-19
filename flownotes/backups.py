import os
import re
import sqlite3
from contextlib import closing, contextmanager
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory, mkstemp
from typing import Iterator, Optional

from .storage import DATABASE_APPLICATION_ID, DATABASE_SCHEMA_VERSION, InitiativeRepository

_FRIDAY = 4
_COPY_NAME = re.compile(
    r'FlowNotes-(?:(semanal)-\d{4}-\d{2}-\d{2}|(manual|antes-de-restaurar)-\d{8}-\d{6}-\d{6})\.sqlite3'
)
_COPY_TYPES = {
    'semanal': 'Semanal',
    'manual': 'Manual',
    'antes-de-restaurar': 'Antes de restaurar',
}
_DATA_TABLES = {
    'initiatives', 'categories', 'initiative_categories', 'activities', 'blockages',
    'advances', 'notes', 'note_initiatives',
}


@dataclass(frozen=True)
class BackupCopy:
    name: str
    kind: str
    created_at: datetime


class BackupManager:
    def __init__(self, database_path: Path) -> None:
        self.database_path = database_path.resolve()
        self.settings_path = self.database_path.with_name('backup_settings.sqlite3')

    def initialize(self) -> None:
        with closing(sqlite3.connect(self.settings_path)) as connection, connection:
            connection.execute("""
                CREATE TABLE IF NOT EXISTS backup_settings (
                    id INTEGER PRIMARY KEY CHECK (id = 1),
                    folder TEXT NOT NULL,
                    first_friday TEXT NOT NULL
                )
            """)

    @contextmanager
    def _operation(self) -> Iterator[sqlite3.Connection]:
        # Serialize backup and restore operations even across different app processes.
        with closing(sqlite3.connect(self.settings_path, timeout=30)) as connection, connection:
            connection.execute('BEGIN IMMEDIATE')
            yield connection

    @staticmethod
    def _configuration(connection: sqlite3.Connection) -> Optional[tuple[Path, date]]:
        row = connection.execute('SELECT folder, first_friday FROM backup_settings WHERE id = 1').fetchone()
        return (Path(row[0]), date.fromisoformat(row[1])) if row is not None else None

    def folder(self) -> Optional[Path]:
        with closing(sqlite3.connect(self.settings_path)) as connection:
            configuration = self._configuration(connection)
        return configuration[0] if configuration else None

    def configure_folder(self, value: str, today: Optional[date] = None) -> Path:
        text = value.strip().strip('"')
        folder = Path(text).expanduser()
        if not text or not folder.is_absolute() or folder.drive.startswith('\\\\'):
            raise ValueError('Ingresa la ruta completa de una carpeta local.')
        folder = folder.resolve()
        if not folder.is_dir() or folder.drive.startswith('\\\\'):
            raise ValueError('Elige una carpeta local que ya exista.')
        try:
            descriptor, filename = mkstemp(prefix='.flownotes-', suffix='.tmp', dir=folder)
            os.close(descriptor)
            Path(filename).unlink()
        except OSError as error:
            raise ValueError('FlowNotes no puede guardar archivos en esa carpeta.') from error

        day = today or date.today()
        first_friday = day + timedelta(days=(_FRIDAY - day.weekday()) % 7)
        with self._operation() as connection:
            configuration = self._configuration(connection)
            if configuration is not None:
                first_friday = configuration[1]
            connection.execute("""
                INSERT INTO backup_settings (id, folder, first_friday) VALUES (1, ?, ?)
                ON CONFLICT(id) DO UPDATE SET folder = excluded.folder
            """, (str(folder), first_friday.isoformat()))
        return folder

    @staticmethod
    def _require_folder(connection: sqlite3.Connection) -> Path:
        configuration = BackupManager._configuration(connection)
        if configuration is None:
            raise ValueError('Primero configura la carpeta de copias.')
        folder = configuration[0]
        if not folder.is_dir():
            raise ValueError('La carpeta de copias no está disponible. Revisa la ruta en Configuración.')
        return folder

    def list_copies(self) -> list[BackupCopy]:
        folder = self.folder()
        if folder is None:
            return []
        if not folder.is_dir():
            raise ValueError('La carpeta de copias no está disponible.')
        copies = []
        for path in folder.iterdir():
            match = _COPY_NAME.fullmatch(path.name)
            if match and not path.is_symlink() and path.is_file():
                modified = datetime.fromtimestamp(path.stat().st_mtime)
                copies.append(BackupCopy(path.name, _COPY_TYPES[match[1] or match[2]], modified))
        return sorted(copies, key=lambda copy: (copy.created_at, copy.name), reverse=True)

    def run_weekly(self, today: Optional[date] = None) -> Optional[Path]:
        day = today or date.today()
        friday = day - timedelta(days=(day.weekday() - _FRIDAY) % 7)
        with self._operation() as connection:
            configuration = self._configuration(connection)
            if configuration is None or friday < configuration[1]:
                return None
            folder = self._require_folder(connection)
            target = folder / f'FlowNotes-semanal-{friday:%Y-%m-%d}.sqlite3'
            if target.exists():
                return None
            return self._create_copy(target)

    def create_manual(self) -> Path:
        with self._operation() as connection:
            folder = self._require_folder(connection)
            return self._create_copy(self._dated_path(folder, 'manual'))

    def restore(self, name: str) -> Path:
        if not _COPY_NAME.fullmatch(name):
            raise ValueError('Selecciona una copia de FlowNotes.')
        with self._operation() as connection:
            folder = self._require_folder(connection)
            path = folder / name
            if path.is_symlink() or not path.is_file():
                raise ValueError('La copia seleccionada ya no está disponible.')
            with closing(self._read_only(path)) as source:
                # Validate and restore the same snapshot, even if the source file changes.
                source.execute('BEGIN')
                version = self._validate_copy(source)
                if version == DATABASE_SCHEMA_VERSION:
                    return self._restore_snapshot(source, folder)
                with TemporaryDirectory(dir=self.database_path.parent) as staging:
                    staged = Path(staging) / 'restauracion.sqlite3'
                    with closing(sqlite3.connect(staged)) as migrated:
                        source.backup(migrated)
                    InitiativeRepository(staged).initialize()
                    with closing(self._read_only(staged)) as upgraded:
                        self._validate_copy(upgraded)
                        return self._restore_snapshot(upgraded, folder)

    def _restore_snapshot(self, source: sqlite3.Connection, folder: Path) -> Path:
        safety_copy = self._create_copy(self._dated_path(folder, 'antes-de-restaurar'))
        with closing(sqlite3.connect(self.database_path)) as destination:
            source.backup(destination)
        return safety_copy

    @staticmethod
    def _dated_path(folder: Path, kind: str) -> Path:
        return folder / f'FlowNotes-{kind}-{datetime.now():%Y%m%d-%H%M%S-%f}.sqlite3'

    @staticmethod
    def _read_only(path: Path) -> sqlite3.Connection:
        connection = sqlite3.connect(f'{path.as_uri()}?mode=ro', uri=True)
        connection.execute('PRAGMA trusted_schema = OFF')
        return connection

    def _create_copy(self, target: Path) -> Path:
        descriptor, filename = mkstemp(prefix='.flownotes-', suffix='.tmp', dir=target.parent)
        os.close(descriptor)
        temporary = Path(filename)
        try:
            with closing(self._read_only(self.database_path)) as source:
                with closing(sqlite3.connect(temporary)) as destination:
                    source.backup(destination)
                    self._validate_copy(destination)
            if target.exists():
                raise FileExistsError(target)
            temporary.rename(target)
        finally:
            temporary.unlink(missing_ok=True)
        return target

    @staticmethod
    def _validate_copy(connection: sqlite3.Connection) -> int:
        try:
            application_id = connection.execute('PRAGMA application_id').fetchone()[0]
            version = connection.execute('PRAGMA user_version').fetchone()[0]
            if application_id != DATABASE_APPLICATION_ID or not 1 <= version <= DATABASE_SCHEMA_VERSION:
                raise ValueError('La copia no es compatible con esta versión de FlowNotes.')
            tables = {row[0] for row in connection.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
            required = _DATA_TABLES | {'note_images'} if version >= 2 else _DATA_TABLES
            if not required.issubset(tables):
                raise ValueError('La copia no contiene todos los datos de FlowNotes.')
            if version >= 3:
                activity_columns = {row[1] for row in connection.execute('PRAGMA table_info(activities)')}
                if 'description' not in activity_columns:
                    raise ValueError('La copia no contiene las descripciones de actividades.')
            if version >= 4 and 'recent_work' not in tables:
                raise ValueError('La copia no contiene el registro de trabajo reciente.')
            if version >= 7 and 'note_categories' not in tables:
                raise ValueError('La copia no contiene las categorías de notas.')
            if version >= 9 and 'note_activities' not in tables:
                raise ValueError('La copia no contiene los vínculos entre notas y actividades.')
            if version >= 5:
                note_columns = {row[1] for row in connection.execute('PRAGMA table_info(notes)')}
                if (
                    'sprint_settings' not in tables
                    or not {'created_on', 'completed_on'} <= activity_columns
                    or 'created_on' not in note_columns
                ):
                    raise ValueError('La copia no contiene la información de sprints.')
            if connection.execute('PRAGMA quick_check').fetchone()[0] != 'ok':
                raise ValueError('La copia de seguridad está dañada.')
            if connection.execute('PRAGMA foreign_key_check').fetchone() is not None:
                raise ValueError('La copia de seguridad tiene datos incompletos.')
            return version
        except sqlite3.DatabaseError as error:
            raise ValueError('El archivo no es una copia de seguridad válida.') from error
