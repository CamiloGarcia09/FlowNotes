from textwrap import shorten
from urllib.parse import quote

from nicegui import ui

from .components import badge, heading, layout
from .notes import SearchResult
from .storage import InitiativeRepository


def _result_link(kind: str, result: SearchResult) -> str:
    if kind == 'Notas':
        return f'/notas/{result.id}'
    initiative_path = f'/iniciativas/{result.initiative_id}'
    if kind == 'Actividades':
        return f'{initiative_path}?actividad={result.id}'
    if kind == 'Avances':
        return f'{initiative_path}?avance={result.id}'
    return initiative_path


def register_search_page(repository: InitiativeRepository) -> None:
    @ui.page('/buscar')
    def search(q: str = '') -> None:
        query = q.strip()
        with layout('Buscar'):
            heading('Búsqueda general', 'Encuentra iniciativas, actividades, avances y notas desde un solo lugar.')
            with ui.row().classes('flow-panel flow-search-bar w-full items-center gap-2'):
                field = ui.input('Buscar en FlowNotes', value=query).props('outlined dense autofocus').classes(
                    'grow min-w-0'
                )

                def submit() -> None:
                    term = field.value.strip()
                    ui.navigate.to(f'/buscar?q={quote(term, safe="")}' if term else '/buscar')

                field.on('keydown.enter', submit)
                ui.button('Buscar', icon='search', on_click=submit).props('unelevated')
            if not query:
                return
            groups = repository.search(query)
            if not groups:
                ui.label('No se encontraron resultados. Prueba con otras palabras.').classes(
                    'flow-panel flow-muted w-full p-4'
                )
            for kind in ('Iniciativas', 'Actividades', 'Avances', 'Notas'):
                results = groups.get(kind)
                if not results:
                    continue
                with ui.element('section').props(f'aria-label="{kind}"').classes('w-full'):
                    ui.label(kind).classes('text-lg font-semibold mb-2').props('role=heading aria-level=2')
                    with ui.column().classes('flow-panel flow-divide w-full gap-0'):
                        for result in results:
                            with ui.column().classes('flow-result-row w-full gap-1 px-4 py-3'):
                                title = result.title or shorten(result.text, width=140, placeholder='…')
                                ui.link(title, _result_link(kind, result)).classes('flow-link font-semibold flow-wrap')
                                if result.initiative_name:
                                    ui.label(result.initiative_name).classes('flow-muted text-sm flow-wrap')
                                if result.title and result.text.strip():
                                    ui.label(shorten(result.text, width=140, placeholder='…')).classes(
                                        'flow-muted text-sm flow-wrap'
                                    )
                                if result.archived:
                                    badge('Iniciativa archivada', 'neutral')
