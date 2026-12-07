from pathlib import Path

from nicegui import ui

from flownotes.storage import InitiativeRepository
from flownotes.views import register_pages


if __name__ == '__main__':
    repository = InitiativeRepository(Path(__file__).resolve().parent / 'data' / 'flownotes.sqlite3')
    repository.initialize()
    register_pages(repository)
    ui.run(
        host='127.0.0.1',
        port=8080,
        reload=False,
        title='FlowNotes',
        language='es',
        show=False,
    )
