from pathlib import Path

from nicegui import ui

from flownotes.storage import InitiativeRepository
from flownotes.views import register_pages


if __name__ == '__main__':
    root = Path(__file__).resolve().parent
    repository = InitiativeRepository(root / 'data' / 'flownotes.sqlite3')
    repository.initialize()
    register_pages(repository)
    ui.run(
        host='127.0.0.1',
        port=8080,
        reload=False,
        title='FlowNotes',
        favicon=root / 'images' / 'Logo_Banco.png',
        language='es',
        show=False,
    )
