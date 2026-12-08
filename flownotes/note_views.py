import logging
import re
import sqlite3
from pathlib import Path
from textwrap import shorten
from typing import Optional
from uuid import uuid4

import markdown2
from nh3 import Cleaner
from nicegui import ui

from .components import heading, layout, panel_section
from .note_media import ImageDrafts, register_note_media
from .notes import NOTE_IMAGE_MARKUP, NOTE_IMAGE_PATH, Note, NoteDetails
from .storage import InitiativeRepository

logger = logging.getLogger(__name__)

_FORMAT_SCRIPT = Path(__file__).with_name('note_format.js').read_text(encoding='utf-8')
_FORMATS = (
    ('bold', 'format_bold', 'Negrita'),
    ('italic', 'format_italic', 'Cursiva'),
    ('heading', 'title', 'Encabezado'),
    ('bullet', 'format_list_bulleted', 'Viñetas'),
    ('numbered', 'format_list_numbered', 'Lista numerada'),
    ('quote', 'format_quote', 'Cita'),
    ('code', 'code', 'Bloque de código'),
)

def _preview_attribute(tag: str, name: str, value: str) -> Optional[str]:
    if tag == 'img' and name == 'src' and re.fullmatch(NOTE_IMAGE_PATH, value) is None:
        return None
    return value


_MARKDOWN_CLEANER = Cleaner(
    tags={
        'a', 'blockquote', 'br', 'code', 'div', 'em', 'h1', 'h2', 'h3', 'h4', 'h5', 'h6', 'hr',
        'img', 'li', 'ol', 'p', 'pre', 'span', 'strong', 'table', 'tbody', 'td', 'th', 'thead', 'tr', 'ul',
    },
    attributes={'a': {'href', 'title'}, 'img': {'src', 'alt', 'title'}, 'ol': {'start'}},
    attribute_filter=_preview_attribute,
    url_schemes={'http', 'https', 'mailto'},
)


def _markdown(content: str) -> str:
    return markdown2.markdown(content, safe_mode='escape', extras=['fenced-code-blocks', 'tables'])


def _last_updated(note: Note) -> None:
    ui.html(
        f'Última actualización: {note.updated_at:%d/%m/%Y a las %H:%M}', tag='time', sanitize=False,
    ).props(f'datetime="{note.updated_at.isoformat()}"').classes('flow-muted text-sm')


def _editor(
    repository: InitiativeRepository, drafts: ImageDrafts, note: Optional[Note], initiative_id: Optional[int] = None,
) -> None:
    ui.add_head_html(f'<script>{_FORMAT_SCRIPT}</script>')
    draft_token = uuid4().hex
    image_draft = drafts[draft_token] = {}
    ui.context.client.on_delete(lambda: drafts.pop(draft_token, None))
    options = repository.initiative_names()
    selected = (initiative_id,) if initiative_id in options else ()
    details = note.details if note else NoteDetails('Nueva nota', initiative_ids=selected)
    back = f'/notas?iniciativa={initiative_id}' if initiative_id in options else '/notas'
    with layout('Notas'):
        ui.link('← Volver a notas', back).classes('flow-link text-sm')
        with heading(details.title, 'Edita y da formato a tus apuntes.'):
            if note:
                _last_updated(note)
        with panel_section('Contenido de la nota', 'description'):
            title = ui.input('Título', value=details.title if note else '').props('outlined stack-label').classes('w-full')
            linked = ui.select(
                options, value=list(details.initiative_ids), label='Iniciativas vinculadas (opcional)',
                multiple=True, with_input=True, clearable=True,
            ).props('outlined use-chips stack-label').classes('w-full')
            if note and details.initiative_ids:
                with ui.row().classes('gap-3'):
                    for linked_id in details.initiative_ids:
                        ui.link(options.get(linked_id, 'Iniciativa'), f'/iniciativas/{linked_id}').classes(
                            'text-indigo-800 text-sm underline flow-wrap'
                        )

            with ui.tabs().props('align=left dense inline-label active-color=indigo-8').classes(
                'flow-work-tabs w-full'
            ) as tabs:
                write_tab = ui.tab('write', label='Escribir', icon='edit')
                preview_tab = ui.tab('preview', label='Vista previa', icon='visibility')
            with ui.tab_panels(
                tabs, value=preview_tab if note else write_tab, animated=False,
            ).classes('flow-work-panels w-full'):
                with ui.tab_panel(write_tab):
                    toolbar = ui.row().classes(
                        'w-full items-center gap-1 rounded-t-xl border border-b-0 border-zinc-200 bg-white px-2 py-1'
                    ).props('role=group aria-label="Formato de texto"')
                    body = ui.textarea('Contenido Markdown', value=details.content).props(
                        'outlined stack-label rows=12'
                    ).classes('w-full font-mono flow-note-source')
                    editor_id = f'c{body.id}'
                    with toolbar:
                        for action, icon, label in _FORMATS:
                            button = ui.button(icon=icon, color='indigo-8').props(
                                f'flat dense aria-label="{label}" title="{label}"'
                            ).classes('px-1')
                            button.on('mousedown.prevent', js_handler='() => {}')
                            button.on('click', js_handler=f'() => window.flowFormatNote("{editor_id}", "{action}")')
                    paste_status = ui.label(
                        'Selecciona el texto para darle formato o pega una imagen con Ctrl + V.'
                    ).classes('flow-muted text-sm mt-2').props('role=status')
                    body.on(
                        'paste',
                        js_handler=f'(event) => window.flowPasteNoteImages(event, "{editor_id}", '
                                   f'"c{paste_status.id}", "{draft_token}")',
                    )
                with ui.tab_panel(preview_tab):
                    preview = ui.html(_markdown(details.content), sanitize=_MARKDOWN_CLEANER.clean).classes(
                        'flow-markdown w-full flow-wrap'
                    )

            def switch_tab(event) -> None:
                if event.value == 'preview':
                    preview.set_content(_markdown(body.value))

            tabs.on_value_change(switch_tab)

            def update_preview(event) -> None:
                if tabs.value == 'preview':
                    preview.set_content(_markdown(event.value))

            body.on_value_change(update_preview)

            saved = False

            def save() -> None:
                nonlocal saved
                if saved:
                    return
                try:
                    updated = NoteDetails(title.value, body.value, tuple(linked.value or ()))
                    repository.save_note(updated, note.id if note else None, images=image_draft)
                except ValueError as error:
                    ui.notify(str(error), type='warning')
                    return
                except sqlite3.Error:
                    logger.exception('No se pudo guardar la nota')
                    ui.notify('No se pudo guardar la nota. Inténtalo de nuevo.', type='negative')
                    return
                saved = True
                drafts.pop(draft_token, None)
                ui.navigate.to(back)

            with ui.row().classes('flow-form-actions w-full justify-end'):
                ui.link('Cancelar', back).classes('flow-link flow-nav')
                ui.button('Guardar nota', icon='check', color='indigo-8').props('unelevated').on(
                    'click', save, js_handler=f'() => {{ if (!window.flowNoteUploads.has("{editor_id}")) emit(); }}'
                )


def register_note_pages(repository: InitiativeRepository) -> None:
    drafts = register_note_media(repository)

    @ui.page('/notas')
    def notes(iniciativa: Optional[int] = None) -> None:
        names = repository.initiative_names()
        with layout('Notas'):
            if iniciativa is not None:
                ui.link('← Volver a la iniciativa', f'/iniciativas/{iniciativa}').classes('flow-link text-sm')
            description = (
                'Apuntes técnicos, ideas y reuniones.' if iniciativa is None
                else f'Notas vinculadas a {names.get(iniciativa, "la iniciativa")}.'
            )
            suffix = f'?iniciativa={iniciativa}' if iniciativa in names else ''
            with heading('Notas', description):
                ui.button(
                    'Nueva nota', icon='add', color='indigo-8',
                    on_click=lambda: ui.navigate.to(f'/notas/nueva{suffix}'),
                ).props('unelevated')
                if iniciativa is not None:
                    ui.link('Todas las notas', '/notas').classes('flow-link flow-nav')
            with ui.column().classes('flow-panel w-full gap-0 divide-y divide-zinc-200'):
                items = repository.list_notes(iniciativa)
                if not items:
                    ui.label('Todavía no hay notas aquí.').classes('flow-muted p-4')
                for note in items:
                    with ui.column().classes('w-full gap-1 px-4 py-3'):
                        with ui.row().classes('w-full items-baseline justify-between gap-x-3 gap-y-1'):
                            ui.link(note.details.title, f'/notas/{note.id}{suffix}').classes(
                                'flow-link font-semibold flow-wrap'
                            )
                            _last_updated(note)
                        if note.details.content.strip():
                            excerpt = NOTE_IMAGE_MARKUP.sub('[Imagen]', note.details.content)
                            ui.label(shorten(excerpt, width=140)).classes('flow-muted text-sm flow-wrap')
                        for initiative_id in note.details.initiative_ids:
                            ui.link(names.get(initiative_id, 'Iniciativa'), f'/iniciativas/{initiative_id}').classes(
                                'text-indigo-800 text-sm flow-wrap'
                            )

    @ui.page('/notas/nueva')
    def new_note(iniciativa: Optional[int] = None) -> None:
        _editor(repository, drafts, None, iniciativa)

    @ui.page('/notas/{note_id}')
    def note_detail(note_id: int, iniciativa: Optional[int] = None) -> None:
        note = repository.get_note(note_id)
        if note is None:
            with layout('Notas'):
                heading('Nota no encontrada', 'Selecciona una nota del listado.')
                ui.link('Volver a notas', '/notas').classes('flow-link')
            return
        _editor(repository, drafts, note, iniciativa)
