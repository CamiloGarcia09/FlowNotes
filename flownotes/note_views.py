import logging
import re
import sqlite3
from pathlib import Path
from textwrap import shorten
from typing import Optional
from urllib.parse import urlencode
from uuid import uuid4

import markdown2
from markdown_it import MarkdownIt
from markdown_it.token import Token
from nh3 import Cleaner
from nicegui import ui

from .components import badge, heading, layout, line_icon, panel_section
from .initiatives import normalize_categories
from .note_media import ImageDrafts, register_note_media
from .notes import NOTE_IMAGE_LAYOUT, NOTE_IMAGE_MARKUP, NOTE_IMAGE_PATH, Note, NoteDetails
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

_LOCAL_IMAGE_SRC = re.compile(rf'{NOTE_IMAGE_PATH}(?:{NOTE_IMAGE_LAYOUT})?')
_VISUAL_MARKDOWN = MarkdownIt('commonmark', {'breaks': True, 'html': False}).enable('table')


def _preview_attribute(tag: str, name: str, value: str) -> Optional[str]:
    if tag == 'img':
        patterns = {'src': _LOCAL_IMAGE_SRC, 'width': r'(?:[1-9][0-9]|100)%', 'data-note-image': r'[0-9]+', 'tabindex': '0'}
        if name in patterns and re.fullmatch(patterns[name], value) is None:
            return None
    if tag == 'div' and name == 'data-note-drop' and not value.isdecimal():
        return None
    return value


_MARKDOWN_CLEANER = Cleaner(
    tags={
        'a', 'blockquote', 'br', 'code', 'div', 'em', 'h1', 'h2', 'h3', 'h4', 'h5', 'h6', 'hr',
        'img', 'li', 'ol', 'p', 'pre', 'span', 'strong', 'table', 'tbody', 'td', 'th', 'thead', 'tr', 'ul',
    },
    attributes={
        'a': {'href', 'title'}, 'img': {'src', 'alt', 'title', 'width', 'data-note-image', 'tabindex'}, 'ol': {'start'},
        'div': {'data-note-drop'},
    },
    attribute_filter=_preview_attribute,
    url_schemes={'http', 'https', 'mailto'},
)


def _markdown(content: str, *, edit_images: bool = False) -> str:
    marker = f'flow-preview-{uuid4().hex}=' if edit_images else ''
    if marker:
        # Let Markdown decide which occurrences are actual images (rather than code).
        def mark_image(match: re.Match) -> str:
            end_of_path = match.end(1) - match.start()
            return f'{match[0][:end_of_path]}?{marker}{match.start()}{match[0][end_of_path:]}'

        content = NOTE_IMAGE_MARKUP.sub(mark_image, content)
    if marker:
        html = _visual_markdown(content)
    else:
        html = markdown2.markdown(content, safe_mode='escape', extras=['fenced-code-blocks', 'tables', 'break-on-newline'])
    position = rf'(?:\?{marker}(?P<offset>[0-9]+))?' if marker else ''
    image = re.compile(rf'<img src="(?P<path>{NOTE_IMAGE_PATH}){position}(?P<layout>{NOTE_IMAGE_LAYOUT})?"')

    def image_attributes(match: re.Match) -> str:
        layout = match['layout'] or ''
        attrs = f'<img src="{match["path"]}{layout}"'
        if layout:
            attrs += f' width="{layout.split("-")[1]}%"'
        if marker and match['offset'] is not None:
            attrs += f' data-note-image="{match["offset"]}" tabindex="0"'
        return attrs

    html = image.sub(image_attributes, html)
    return re.sub(rf'\?{marker}[0-9]+', '', html) if marker else html


def _visual_markdown(content: str) -> str:
    # Drop locations come from top-level Markdown blocks, never from inside a list or code block.
    # Preview-only URL markers add characters but never change line numbers.
    tokens = _VISUAL_MARKDOWN.parse(content)
    visual_tokens: list[Token] = []
    for token in tokens:
        if token.level == 0 and token.map and token.type != 'inline':
            visual_tokens.append(_drop_token(token.map[0]))
        visual_tokens.append(token)
    visual_tokens.append(_drop_token(len(_line_offsets(content)) - 1))
    return _VISUAL_MARKDOWN.renderer.render(visual_tokens, _VISUAL_MARKDOWN.options, {})


def _drop_token(line: int) -> Token:
    token = Token('html_block', '', 0)
    token.content = f'<div data-note-drop="{line}"></div>\n'
    return token


def _line_offsets(content: str) -> list[int]:
    offsets = [0, *(match.end() for match in re.finditer(r'\r\n?|\n', content))]
    if offsets[-1] != len(content):
        offsets.append(len(content))
    return offsets


def _last_updated(note: Note) -> None:
    ui.html(
        f'Última actualización: {note.updated_at:%d/%m/%Y a las %H:%M}', tag='time', sanitize=False,
    ).props(f'datetime="{note.updated_at.isoformat()}"').classes('flow-muted text-sm')


def _note_query(initiative_id: Optional[int], category: Optional[str], *, edit: bool = False) -> str:
    params = {}
    if initiative_id is not None:
        params['iniciativa'] = initiative_id
    if category:
        params['categoria'] = category
    if edit:
        params['editar'] = 'true'
    return f'?{urlencode(params)}' if params else ''


def _activity_links(
    note: Note, initiatives: dict[int, str], activities: dict[int, tuple[int, str]],
) -> None:
    for activity_id in note.details.activity_ids:
        if activity_id in activities:
            initiative_id, title = activities[activity_id]
            ui.link(
                f'{initiatives.get(initiative_id, "Iniciativa")} · {title}',
                f'/iniciativas/{initiative_id}?actividad={activity_id}',
            ).classes('flow-accent flow-note-initiative-link text-sm underline flow-wrap')


def _reader(
    repository: InitiativeRepository, note: Note, initiative_id: Optional[int], category: Optional[str],
) -> None:
    names = repository.initiative_names()
    initiative_id = initiative_id if initiative_id in names else None
    back = '/notas' + _note_query(initiative_id, category)
    edit = f'/notas/{note.id}' + _note_query(initiative_id, category, edit=True)

    def delete() -> None:
        try:
            repository.delete_note(note.id)
        except ValueError as error:
            ui.notify(str(error), type='warning')
            return
        except sqlite3.Error:
            logger.exception('No se pudo eliminar la nota')
            ui.notify('No se pudo eliminar la nota.', type='negative')
            return
        ui.navigate.to(back)

    details = note.details
    with layout('Notas'):
        with ui.dialog() as confirm, ui.card().classes('flow-form-section w-full max-w-md gap-4'):
            ui.label('¿Eliminar esta nota?').classes('text-lg font-semibold')
            ui.label(details.title).classes('flow-wrap')
            ui.label('Se eliminarán la nota y sus vínculos con iniciativas y actividades.').classes('flow-muted')
            with ui.row().classes('w-full justify-end'):
                ui.button('Cancelar', on_click=confirm.close).props('flat')
                ui.button('Eliminar definitivamente', color='negative', on_click=delete).props('unelevated')

        with ui.column().classes('flow-note-reader w-full gap-5'):
            with ui.row().classes('w-full items-center justify-between gap-2'):
                ui.link('Volver a notas', back).classes('flow-link text-sm')
                with ui.row().classes('items-center gap-2'):
                    ui.button('Editar', icon='edit', on_click=lambda: ui.navigate.to(edit)).props('flat dense')
                    with ui.button(icon='more_vert').props('flat round dense aria-label="Acciones de la nota"'):
                        with ui.menu().props('auto-close'):
                            ui.menu_item('Eliminar nota', on_click=confirm.open)
            with ui.element('article').classes('flow-panel flow-note-document w-full'):
                with ui.element('header').classes('flow-note-document-header'):
                    ui.label(details.title).classes('flow-display-title flow-wrap').props('role=heading aria-level=1')
                    _last_updated(note)
                    if details.categories or details.initiative_ids or details.activity_ids:
                        with ui.row().classes('items-center gap-x-3 gap-y-2'):
                            for topic in details.categories:
                                badge(topic, 'violet')
                            for linked_id in details.initiative_ids:
                                ui.link(names.get(linked_id, 'Iniciativa'), f'/iniciativas/{linked_id}').classes(
                                    'flow-accent text-sm underline flow-wrap'
                                )
                            _activity_links(note, names, repository.note_activity_options())
                if details.content.strip():
                    ui.html(_markdown(details.content), sanitize=_MARKDOWN_CLEANER.clean).classes(
                        'flow-markdown w-full flow-wrap'
                    )
                else:
                    ui.label('Esta nota aún no tiene contenido.').classes('flow-muted')


def _change_image(
    content: str, match: re.Match, path: str, size: int, alignment: str, target: Optional[int] = None,
) -> str:
    alt = match[0].rsplit('](', 1)[0]
    updated_image = f'{alt}]({path}#flow-{size}-{alignment})'
    if target is None or match.start() <= target <= match.end():
        return content[:match.start()] + updated_image + content[match.end():]
    without_image = content[:match.start()] + content[match.end():]
    if target > match.end():
        target -= len(match[0])
    before = without_image[:target].rstrip('\r\n')
    after = without_image[target:].lstrip('\r\n')
    return '\n\n'.join(part for part in (before, updated_image, after) if part)


def _edit_image(body: ui.textarea, offset: int, source: str, destination: Optional[int]) -> None:
    content = body.value
    match = NOTE_IMAGE_MARKUP.match(content, offset)
    if match is None or match[0].rsplit('](', 1)[1][:-1] != source:
        ui.notify('La nota cambió. Vuelve a seleccionar la imagen.', type='warning')
        return

    path, _, layout = source.partition('#flow-')
    size, _, alignment = layout.partition('-')
    positions = {'keep': 'Mantener posición', 'start': 'Principio de la nota', 'end': 'Final de la nota'}
    if destination is not None:
        positions['marked'] = 'Línea marcada en el editor'

    with ui.dialog() as dialog, ui.card().classes('flow-form-section w-full max-w-xl gap-4'):
        dialog.on('hide', dialog.delete)
        ui.label('Ajustar imagen').classes('text-lg font-semibold')
        with ui.element('div').classes('w-full'):
            sample = ui.image(path).classes('max-w-full')
        width_label = ui.label('Ancho de la imagen').classes('flow-muted text-sm')
        width = ui.slider(min=10, max=100, step=1, value=int(size or 100)).props(
            'label aria-label="Ancho de la imagen en porcentaje"'
        )
        align = ui.toggle(
            {'left': 'Izquierda', 'center': 'Centro', 'right': 'Derecha'}, value=alignment or 'left',
        ).props('aria-label="Alineación de la imagen"')
        move = ui.select(positions, value='keep', label='Mover imagen').props('outlined stack-label').classes('w-full')

        def update_sample() -> None:
            percent = int(width.value)
            left = '0' if align.value == 'left' else 'auto'
            right = '0' if align.value == 'right' else 'auto'
            sample.style(replace=f'width: {percent}%; margin-inline: {left} {right}')
            width_label.set_text(f'Ancho de la imagen: {percent} %')

        def apply() -> None:
            if body.value != content:
                ui.notify('La nota cambió. Vuelve a seleccionar la imagen.', type='warning')
                dialog.close()
                return
            target = {'start': 0, 'end': len(content), 'marked': destination}.get(move.value)
            body.set_value(_change_image(content, match, path, int(width.value), align.value, target))
            dialog.close()

        width.on_value_change(update_sample)
        align.on_value_change(update_sample)
        update_sample()
        with ui.row().classes('w-full justify-end'):
            ui.button('Cancelar', on_click=dialog.close).props('flat')
            ui.button('Aplicar', on_click=apply).props('unelevated')
    dialog.open()


def _editor(
    repository: InitiativeRepository, drafts: ImageDrafts, note: Optional[Note], initiative_id: Optional[int] = None,
    category: Optional[str] = None,
) -> None:
    ui.add_head_html(f'<script>{_FORMAT_SCRIPT}</script>')
    draft_token = uuid4().hex
    image_draft = drafts[draft_token] = {}
    ui.context.client.on_delete(lambda: drafts.pop(draft_token, None))
    options = repository.initiative_names()
    activity_options = repository.note_activity_options()
    selected = (initiative_id,) if initiative_id in options else ()
    topic_options = repository.note_category_names()
    topics = (category,) if category in topic_options else ()
    details = note.details if note else NoteDetails('Nueva nota', initiative_ids=selected, categories=topics)
    selected_initiatives = list(dict.fromkeys((
        *details.initiative_ids,
        *(activity_options[activity_id][0] for activity_id in details.activity_ids if activity_id in activity_options),
    )))

    def activities_for(initiative_ids: list[int]) -> dict[int, str]:
        return {
            activity_id: f'{options.get(parent_id, "Iniciativa")} · {activity_title}'
            for activity_id, (parent_id, activity_title) in activity_options.items()
            if parent_id in initiative_ids
        }

    suffix = _note_query(initiative_id if initiative_id in options else None, category)
    back = f'/notas/{note.id}{suffix}' if note else f'/notas{suffix}'
    with layout('Notas'):
        with heading(details.title, 'Edita y da formato a tus apuntes.'):
            if note:
                _last_updated(note)
        with panel_section('Contenido de la nota', 'description').classes('flow-note-editor'):
            title = ui.input('Título', value=details.title if note else '').props('outlined stack-label').classes('w-full')
            categories = ui.select(
                topic_options, value=list(details.categories), label='Categorías (opcional)',
                multiple=True, new_value_mode='add-unique', clearable=True,
            ).props('outlined use-chips stack-label').classes('w-full')

            def open_category() -> None:
                with ui.dialog() as dialog, ui.card().classes('flow-form-section w-full max-w-md gap-4'):
                    dialog.on('hide', dialog.delete)
                    ui.label('Crear categoría').classes('text-lg font-semibold')
                    name = ui.input('Nombre de la categoría').props('outlined autofocus').classes('w-full')

                    def add_category() -> None:
                        topics = normalize_categories((name.value,))
                        if not topics:
                            ui.notify('Escribe un nombre para la categoría.', type='warning')
                            return
                        topic = topics[0]
                        options = normalize_categories((*categories.options, topic))
                        selected = next(option for option in options if option.casefold() == topic.casefold())
                        values = normalize_categories((*(categories.value or ()), selected))
                        categories.set_options(list(options), value=list(values))
                        dialog.close()

                    name.on('keydown.enter', add_category)
                    with ui.row().classes('w-full justify-end'):
                        ui.button('Cancelar', on_click=dialog.close).props('flat')
                        ui.button('Añadir a la nota', on_click=add_category).props('unelevated')
                dialog.open()

            ui.button('Crear categoría', icon='add', on_click=open_category).props('flat dense')
            with ui.row().classes('w-full items-start gap-3'):
                linked = ui.select(
                    options, value=selected_initiatives, label='Iniciativas vinculadas (opcional)',
                    multiple=True, with_input=True, clearable=True,
                ).props('outlined use-chips stack-label').classes('grow basis-64 min-w-0')
                available_activities = activities_for(selected_initiatives)
                linked_activities = ui.select(
                    available_activities,
                    value=[activity_id for activity_id in details.activity_ids if activity_id in available_activities],
                    label='Actividades vinculadas (opcional)', multiple=True, with_input=True, clearable=True,
                ).props('outlined use-chips stack-label').classes('grow basis-64 min-w-0')
                linked_activities.set_enabled(bool(available_activities))

            def update_activity_options() -> None:
                available = activities_for(linked.value or [])
                selected = [activity_id for activity_id in (linked_activities.value or []) if activity_id in available]
                linked_activities.set_options(available, value=selected)
                linked_activities.set_enabled(bool(available))

            linked.on_value_change(update_activity_options)
            if note and (details.initiative_ids or details.activity_ids):
                with ui.row().classes('gap-3'):
                    for linked_id in details.initiative_ids:
                        ui.link(options.get(linked_id, 'Iniciativa'), f'/iniciativas/{linked_id}').classes(
                            'flow-accent text-sm underline flow-wrap'
                        )
                    _activity_links(note, options, activity_options)

            initial_tab = 'preview' if NOTE_IMAGE_MARKUP.search(details.content) else 'write'
            with ui.tabs(value=initial_tab).props(
                'align=left dense inline-label active-color=primary indicator-color=primary'
            ).classes(
                'flow-work-tabs w-full'
            ) as tabs:
                write_tab = ui.tab('write', label='Escribir', icon='edit')
                preview_tab = ui.tab('preview', label='Edición visual', icon='image')
            with ui.tab_panels(
                tabs, value=initial_tab, animated=False,
            ).classes('flow-work-panels w-full') as panels:
                with ui.tab_panel(write_tab):
                    toolbar = ui.row().classes(
                        'flow-note-toolbar w-full items-center gap-1 rounded-t-xl border border-b-0 flow-border px-2 py-1'
                    ).props('role=group aria-label="Formato de texto"')
                    body = ui.textarea('Contenido Markdown', value=details.content).props(
                        'outlined stack-label rows=12'
                    ).classes('w-full flow-note-source')
                    editor_id = f'c{body.id}'
                    marked_destination: Optional[tuple[str, int]] = None

                    def mark_destination(event) -> None:
                        nonlocal marked_destination
                        marked_destination = (event.args['content'], event.args['offset'])
                        ui.notify('Destino marcado. Abre Edición visual y selecciona la imagen.')

                    with toolbar:
                        for action, icon, label in _FORMATS:
                            button = ui.button(icon=icon, color='primary').props(
                                f'flat dense aria-label="{label}" title="{label}"'
                            ).classes('px-1')
                            button.on('mousedown.prevent', js_handler='() => {}')
                            button.on('click', js_handler=f'() => window.flowFormatNote("{editor_id}", "{action}")')
                        destination_button = ui.button('Marcar destino', icon='place').props('flat dense')
                        destination_button.on('mousedown.prevent', js_handler='() => {}')
                        destination_button.on(
                            'click', mark_destination,
                            js_handler=f'() => window.flowMarkImageDestination("{editor_id}", emit)',
                        )
                    paste_status = ui.label(
                        'Selecciona el texto para darle formato o pega una imagen con Ctrl + V.'
                    ).classes('flow-muted text-sm mt-2').props('role=status')
                    body.on(
                        'paste',
                        js_handler=f'(event) => window.flowPasteNoteImages(event, "{editor_id}", '
                                   f'"c{paste_status.id}", "{draft_token}")',
                    )
                with ui.tab_panel(preview_tab):
                    with ui.element('div').classes('flow-note-sheet w-full'):
                        preview = ui.html(
                            _markdown(details.content, edit_images=True), sanitize=_MARKDOWN_CLEANER.clean,
                        ).classes(
                            'flow-markdown flow-image-preview w-full flow-wrap'
                        ).props('data-note-version=0')
                    visual_version = 0

            def select_image(event) -> None:
                offset = event.args.get('offset')
                source = event.args.get('source')
                if not isinstance(offset, int) or not 0 <= offset < len(body.value) or not isinstance(source, str):
                    return
                destination = (
                    marked_destination[1] if marked_destination and marked_destination[0] == body.value else None
                )
                _edit_image(body, offset, source, destination)

            def manipulate_image(event) -> None:
                data = event.args
                content = body.value
                offset = data.get('offset')
                source = data.get('source')
                if (
                    data.get('version') != str(visual_version)
                    or type(offset) is not int or not 0 <= offset < len(content)
                    or not isinstance(source, str)
                ):
                    return
                match = NOTE_IMAGE_MARKUP.match(content, offset)
                if match is None or match[0].rsplit('](', 1)[1][:-1] != source:
                    return
                path, _, layout = source.partition('#flow-')
                size, _, alignment = layout.partition('-')
                width = data.get('width', int(size or 100))
                align = data.get('alignment', alignment or 'left')
                line = data.get('line')
                lines = _line_offsets(content)
                if type(width) is not int or not 10 <= width <= 100 or align not in ('left', 'center', 'right'):
                    return
                if line is not None and (type(line) is not int or not 0 <= line < len(lines)):
                    return
                body.set_value(_change_image(content, match, path, width, align, None if line is None else lines[line]))

            select_image_js = '''
                event => {
                    const image = event.target.closest('img[data-note-image]');
                    if (!image) return;
                    event.preventDefault();
                    emit({offset: Number(image.dataset.noteImage), source: image.getAttribute('src')});
                }
            '''
            preview.on('dblclick', select_image, js_handler=select_image_js)
            preview.on('keydown.enter', select_image, js_handler=select_image_js)
            preview.on('pointerdown', manipulate_image, js_handler='(event) => window.flowManipulateNoteImage(event, emit)')
            preview.on('dragstart', js_handler='event => event.preventDefault()')

            def render_visual(content: str) -> None:
                nonlocal visual_version
                visual_version += 1
                preview.set_content(_markdown(content, edit_images=True))
                preview.props(f'data-note-version={visual_version}')

            def switch_tab(event) -> None:
                if event.value == 'preview':
                    render_visual(body.value)

            tabs.on_value_change(switch_tab)

            def update_preview(event) -> None:
                if panels.value == 'preview':
                    render_visual(event.value)

            body.on_value_change(update_preview)

            saved = False

            def save() -> None:
                nonlocal saved
                if saved:
                    return
                try:
                    updated = NoteDetails(
                        title.value, body.value, tuple(linked.value or ()), tuple(categories.value or ()),
                        activity_ids=tuple(linked_activities.value or ()),
                    )
                    note_id = repository.save_note(updated, note.id if note else None, images=image_draft)
                except ValueError as error:
                    ui.notify(str(error), type='warning')
                    return
                except sqlite3.Error:
                    logger.exception('No se pudo guardar la nota')
                    ui.notify('No se pudo guardar la nota. Inténtalo de nuevo.', type='negative')
                    return
                saved = True
                drafts.pop(draft_token, None)
                ui.navigate.to(f'/notas/{note_id}{suffix}')

            with ui.row().classes('flow-form-actions w-full justify-end'):
                ui.link('Cancelar', back).classes('flow-link flow-nav')
                ui.button('Guardar nota', icon='check').props('unelevated').on(
                    'click', save, js_handler=f'() => {{ if (!window.flowNoteUploads.has("{editor_id}")) emit(); }}'
                )


def register_note_pages(repository: InitiativeRepository) -> None:
    drafts = register_note_media(repository)

    @ui.page('/notas')
    def notes(iniciativa: Optional[int] = None, categoria: Optional[str] = None) -> None:
        names = repository.initiative_names()
        activity_options = repository.note_activity_options()
        with layout('Notas'):
            description = (
                'Apuntes técnicos, ideas y reuniones.' if iniciativa is None
                else f'Notas vinculadas a {names.get(iniciativa, "la iniciativa")}.'
            )
            scoped_id = iniciativa if iniciativa in names else None
            suffix = _note_query(scoped_id, categoria)
            with heading('Notas', description):
                ui.button(
                    'Nueva nota', icon='add',
                    on_click=lambda: ui.navigate.to(f'/notas/nueva{suffix}'),
                ).props('unelevated')
                if iniciativa is not None:
                    ui.link('Todas las notas', '/notas').classes('flow-link flow-nav')
            notes_in_scope = repository.list_notes(iniciativa)
            topics = sorted({topic for note in notes_in_scope for topic in note.details.categories}, key=str.casefold)

            def confirm_category_delete() -> None:
                with ui.dialog() as dialog, ui.card().classes('flow-form-section w-full max-w-md gap-4'):
                    dialog.on('hide', dialog.delete)
                    ui.label('Eliminar categoría').classes('text-lg font-semibold')
                    ui.label(categoria).classes('flow-wrap font-semibold')
                    ui.label('Las notas seguirán en Todas y conservarán sus otras categorías.').classes('flow-muted')

                    def delete() -> None:
                        try:
                            repository.delete_note_category(categoria)
                        except sqlite3.Error:
                            logger.exception('No se pudo eliminar la categoría de notas')
                            ui.notify('No se pudo eliminar la categoría.', type='negative')
                            return
                        ui.navigate.to('/notas' + _note_query(scoped_id, None))

                    with ui.row().classes('w-full justify-end'):
                        ui.button('Cancelar', on_click=dialog.close).props('flat')
                        ui.button('Quitar categoría', color='negative', on_click=delete).props('unelevated')
                dialog.open()

            if topics or categoria:
                with ui.row().classes('flow-note-filters w-full gap-2').props('role=group aria-label="Temas de notas"'):
                    for topic in [None, *topics]:
                        label = topic or 'Todas'
                        link = ui.link(label, '/notas' + _note_query(scoped_id, topic)).classes('flow-topic-chip')
                        if topic == categoria:
                            link.props('aria-current=page')
                    if categoria in topics:
                        ui.button(
                            'Eliminar categoría', icon='delete_outline', color='negative', on_click=confirm_category_delete,
                        ).props('flat dense').classes('ml-auto px-2')
            items = [note for note in notes_in_scope if not categoria or categoria in note.details.categories]
            if not items:
                ui.label('Todavía no hay notas aquí.').classes('flow-panel flow-muted w-full p-4')
            with ui.element('div').classes('flow-note-grid'):
                for note in items:
                    with ui.column().classes('flow-panel flow-note-card w-full gap-2 p-4'):
                        with ui.row().classes('w-full items-center gap-2 flex-nowrap'):
                            with ui.element('span').classes('flow-list-icon'):
                                line_icon('file-text')
                            ui.link(note.details.title, f'/notas/{note.id}{suffix}').classes(
                                'flow-link flow-note-card-link font-semibold flow-wrap'
                            )
                        if note.details.categories:
                            with ui.row().classes('gap-1'):
                                for topic in note.details.categories:
                                    badge(topic, 'violet')
                        if note.details.content.strip():
                            excerpt = NOTE_IMAGE_MARKUP.sub('[Imagen]', note.details.content)
                            ui.label(shorten(excerpt, width=140)).classes('flow-muted text-sm flow-wrap')
                        for initiative_id in note.details.initiative_ids:
                            ui.link(names.get(initiative_id, 'Iniciativa'), f'/iniciativas/{initiative_id}').classes(
                                'flow-accent flow-note-initiative-link text-sm flow-wrap'
                            )
                        _activity_links(note, names, activity_options)
                        with ui.element('div').classes('flow-note-card-date w-full'):
                            _last_updated(note)

    @ui.page('/notas/nueva')
    def new_note(iniciativa: Optional[int] = None, categoria: Optional[str] = None) -> None:
        _editor(repository, drafts, None, iniciativa, categoria)

    @ui.page('/notas/{note_id}')
    def note_detail(
        note_id: int, iniciativa: Optional[int] = None, categoria: Optional[str] = None, editar: bool = False,
    ) -> None:
        note = repository.get_note(note_id)
        if note is None:
            with layout('Notas'):
                heading('Nota no encontrada', 'Selecciona una nota del listado.')
            return
        if editar:
            _editor(repository, drafts, note, iniciativa, categoria)
        else:
            _reader(repository, note, iniciativa, categoria)
