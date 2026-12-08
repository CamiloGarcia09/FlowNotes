import json
import logging
import sqlite3
from datetime import date, timedelta
from html import escape
from typing import Callable, Mapping, Optional

from nicegui import app, ui

from .backup_views import register_backup_page
from .backups import BackupManager
from .components import badge, heading, layout, panel_section
from .initiatives import BlockageDetails, Initiative, InitiativeDetails, Priority, Status, Tracking
from .note_views import register_note_pages
from .search_views import register_search_page
from .storage import InitiativeRepository
from .tracking_views import blockage_inputs, daily_tracking

logger = logging.getLogger(__name__)

STATUS_TONES = {
    Status.PENDING.value: 'neutral',
    Status.IN_PROGRESS.value: 'blue',
    Status.IN_REVIEW.value: 'violet',
    Status.BLOCKED.value: 'red',
    Status.COMPLETED.value: 'green',
}
PRIORITY_TONES = {
    Priority.LOW.value: 'neutral',
    Priority.MEDIUM.value: 'blue',
    Priority.HIGH.value: 'amber',
}

STYLES = """
body {
    color: #18181b;
    background: #fafafa;
    font-family: Inter, system-ui, sans-serif;
}
.nicegui-content { padding: 0; gap: 0; }
.flow-width { width: min(100% - 2rem, 58rem); margin-inline: auto; }
.flow-header { background: white; border-bottom: 1px solid #e4e4e7; }
.flow-nav { padding: .5rem .65rem; border-radius: .5rem; color: #52525b; }
.flow-nav[aria-current="page"] { background: #f4f4f5; color: #18181b; font-weight: 600; }
.flow-panel { background: white; border: 1px solid #e4e4e7; border-radius: .9rem; }
.flow-muted { color: #71717a; }
.flow-link { color: #18181b; text-decoration: none; }
.flow-link:hover { text-decoration: underline; }
.q-btn { text-transform: none; letter-spacing: 0; }

[data-tone="neutral"] { --tone-bg: #f1f5f9; --tone-text: #334155; --tone-dot: #64748b; }
[data-tone="blue"] { --tone-bg: #dbeafe; --tone-text: #1e40af; --tone-dot: #2563eb; }
[data-tone="violet"] { --tone-bg: #ede9fe; --tone-text: #5b21b6; --tone-dot: #7c3aed; }
[data-tone="red"] { --tone-bg: #fee2e2; --tone-text: #991b1b; --tone-dot: #dc2626; }
[data-tone="green"] { --tone-bg: #dcfce7; --tone-text: #166534; --tone-dot: #16a34a; }
[data-tone="amber"] { --tone-bg: #fef3c7; --tone-text: #92400e; --tone-dot: #b45309; }

.flow-pill {
    display: inline-flex;
    align-items: center;
    width: fit-content;
    gap: .4rem;
    padding: .25rem .65rem;
    border-radius: 999px;
    color: var(--tone-text);
    background: var(--tone-bg);
    font-size: .8rem;
    font-weight: 600;
    line-height: 1.35;
}
.flow-pill::before {
    content: '';
    flex: 0 0 .42rem;
    height: .42rem;
    border-radius: 50%;
    background: var(--tone-dot);
}
.flow-initiative-hero {
    position: relative;
    overflow: hidden;
    padding: clamp(1rem, 3vw, 1.4rem);
    border: 1px solid #e2e8f0;
    border-radius: 1.25rem;
    background: radial-gradient(ellipse at top right, var(--tone-bg), transparent 72%), #fff;
}
.flow-initiative-hero::before {
    content: '';
    position: absolute;
    inset: 0 auto 0 0;
    width: 4px;
    background: var(--tone-dot);
}
.flow-initiative-title { overflow-wrap: anywhere; }
.q-dialog__inner--right:has(> .flow-edit-drawer) { padding: 0; }
.q-dialog__inner > .flow-edit-drawer {
    width: min(100vw, 34rem);
    max-width: 100vw;
    height: 100vh;
    height: 100dvh;
    max-height: 100vh;
    max-height: 100dvh;
    padding: 0;
    gap: 0;
}
.flow-edit-body { flex: 1 1 0; min-height: 0; overflow-y: auto; }
.flow-form-section {
    min-width: 0;
    padding: 1.25rem;
    box-shadow: 0 2px 8px rgb(15 23 42 / 4%);
}
.flow-form-icon {
    border-radius: .65rem;
    background: #eef2ff;
    color: #4338ca;
}
.flow-form-section .q-field--outlined .q-field__control {
    background: #f8fafc;
    border-radius: .65rem;
}
.flow-form-section .q-field--outlined .q-field__control::before { border-color: #cbd5e1; }
.flow-form-section .q-field--focused .q-field__control { background: white; }
.flow-form-section .q-field__label { color: #475569; }
.flow-form-actions .q-btn { border-radius: .65rem; padding: .55rem 1rem; }
.flow-work-tabs { border-bottom: 1px solid #e4e4e7; }
.flow-work-tabs .q-tab { text-transform: none; }
.flow-work-panels { background: transparent; }
.flow-work-panels .q-tab-panel { padding: .75rem 0 0; }
.flow-work-summary {
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: .75rem;
}
.flow-work-summary .flow-panel { min-width: 0; padding: .85rem 1rem; }
.flow-next-card { border-color: #c7d2fe; background: #f5f7ff; }
.flow-work-preview {
    display: -webkit-box;
    -webkit-box-orient: vertical;
    -webkit-line-clamp: 2;
    overflow: hidden;
}
.flow-search-target { outline: 2px solid #818cf8; outline-offset: -2px; border-radius: .6rem; }
.flow-markdown { line-height: 1.65; }
.flow-markdown :where(p, pre, blockquote, ul, ol, table) { margin: 0 0 .8rem; }
.flow-markdown :where(h1, h2, h3, h4, h5, h6) { font-weight: 650; margin: .9rem 0 .4rem; }
.flow-markdown h1 { font-size: 1.55rem; }
.flow-markdown h2 { font-size: 1.3rem; }
.flow-markdown ul { list-style: disc; padding-inline-start: 1.5rem; }
.flow-markdown ol { list-style: decimal; padding-inline-start: 1.5rem; }
.flow-markdown a { color: #3730a3; text-decoration: underline; }
.flow-markdown pre { overflow-x: auto; padding: .8rem; border-radius: .65rem; background: #f1f5f9; }
.flow-markdown :where(th, td) { border: 1px solid #e2e8f0; padding: .3rem .55rem; }
.flow-markdown img { display: block; max-width: 100%; height: auto; border-radius: .55rem; margin: .5rem 0; }
.flow-markdown img:not([src]) { display: none; }
.flow-note-source.q-field--outlined .q-field__control { border-top-left-radius: 0; border-top-right-radius: 0; }
.flow-wrap, .flow-wrap .q-checkbox__label { overflow-wrap: anywhere; min-width: 0; }
.flow-activity:has(.q-checkbox[aria-checked="true"]) .q-checkbox__label {
    color: #71717a;
    text-decoration: line-through;
}
.flow-timeline-entry {
    border-inline-start: 2px solid #e0e7ff;
    padding-inline-start: .85rem;
}
@media (min-width: 681px) and (min-height: 600px) {
    .flow-work-list {
        max-height: min(36vh, 20rem);
        overflow-y: auto;
        overscroll-behavior: contain;
    }
}
@media (max-width: 560px) {
    .flow-work-summary { grid-template-columns: minmax(0, 1fr); }
}
@media (max-width: 480px) {
    .flow-form-actions .q-btn { flex: 1; }
}
"""


def _create_button(repository: InitiativeRepository) -> None:
    with ui.dialog() as dialog, ui.card().classes('w-full max-w-md p-5 gap-4'):
        ui.label('Nueva iniciativa').classes('text-xl font-semibold')
        ui.label('Solo necesitas un nombre para empezar.').classes('flow-muted')
        name = ui.input('Nombre', validation={'Escribe un nombre.': lambda value: bool(value.strip())})
        name.classes('w-full').props('autofocus outlined')
        created = False

        def create() -> None:
            nonlocal created
            if created or not name.validate():
                return
            try:
                initiative_id = repository.create(InitiativeDetails(name=name.value))
            except sqlite3.Error:
                logger.exception('No se pudo crear la iniciativa')
                ui.notify('No se pudo guardar. Inténtalo de nuevo.', type='negative')
                return
            created = True
            dialog.close()
            ui.navigate.to(f'/iniciativas/{initiative_id}')

        name.on('keydown.enter', create)
        with ui.row().classes('w-full justify-end'):
            ui.button('Cancelar', on_click=dialog.close).props('flat no-caps')
            ui.button('Crear iniciativa', on_click=create).props('unelevated no-caps')
    ui.button('Nueva iniciativa', icon='add', on_click=dialog.open).props('unelevated no-caps')


def _initiative_rows(
    initiatives: list[Initiative], empty_message: str, tracking: Optional[dict[int, Tracking]] = None,
) -> None:
    with ui.column().classes('flow-panel w-full gap-0 divide-y divide-zinc-200'):
        if not initiatives:
            ui.label(empty_message).classes('flow-muted p-5')
            return
        for initiative in initiatives:
            details = initiative.details
            with ui.row().classes('w-full items-center justify-between gap-3 px-4 py-3'):
                with ui.column().classes('gap-1 min-w-0 max-w-full'):
                    ui.link(details.name, f'/iniciativas/{initiative.id}').classes(
                        'flow-link font-semibold flow-wrap max-w-full'
                    )
                    if details.categories:
                        ui.label(' · '.join(details.categories)).classes('flow-muted text-sm break-words')
                    if tracking is not None:
                        summary = tracking.get(initiative.id, Tracking())
                        if summary.next_activity and details.status != Status.BLOCKED:
                            ui.link(
                                f'Próximo paso: {summary.next_activity.title}', f'/iniciativas/{initiative.id}'
                            ).classes(
                                'text-indigo-800 text-sm flow-wrap underline underline-offset-2'
                            )
                        if summary.progress is None:
                            ui.label('Sin actividades').classes('flow-muted text-sm')
                        else:
                            ui.label(f'{summary.progress} % · {summary.pending_count} pendientes').classes(
                                'flow-muted text-sm'
                            )
                with ui.row().classes('items-center gap-x-3 gap-y-1 text-sm'):
                    badge(details.status.value, STATUS_TONES[details.status.value])
                    badge(f'Prioridad {details.priority.value.lower()}', PRIORITY_TONES[details.priority.value])
                    if details.due_date:
                        ui.label(f'Entrega: {details.due_date:%d/%m/%Y}').classes('flow-muted')
                    else:
                        ui.label('Sin fecha de entrega').classes('flow-muted')


def _tone_select(label: str, value: str, tones: Mapping[str, str]) -> ui.select:
    select = ui.select(list(tones), label=label, value=value).props('outlined stack-label').classes('w-full')
    tones_expression = escape(json.dumps(dict(tones)), quote=True)
    badge = (
        f'<span class="flow-pill" :data-tone="{tones_expression}[props.opt.label]">'
        '{{ props.opt.label }}</span>'
    )
    select.add_slot('selected-item', badge)
    select.add_slot('option', f'<q-item v-bind="props.itemProps"><q-item-section>{badge}</q-item-section></q-item>')
    return select


def _edit_form(
    initiative: Initiative, repository: InitiativeRepository, tracking: Tracking, cancel: Callable[[], None],
) -> None:
    details = initiative.details
    expired_date = details.due_date if details.status == Status.COMPLETED and details.due_date else None
    if expired_date and expired_date >= date.today():
        expired_date = None
    keep_due_date = None

    with ui.column().classes('flow-edit-body w-full flex-nowrap gap-4 px-4 py-4'):
        with panel_section('Información general', 'description'):
            name = ui.input('Nombre', value=details.name).props('outlined stack-label').classes('w-full')
            description = ui.textarea('Descripción', value=details.description).props(
                'outlined stack-label rows=4'
            ).classes('w-full')
            categories = ui.select(
                repository.category_names(),
                label='Categorías',
                value=list(details.categories),
                multiple=True,
                clearable=True,
                new_value_mode='add-unique',
            ).props('outlined stack-label use-chips').classes('w-full')
            ui.label('Escribe una categoría nueva y pulsa Enter para añadirla.').classes('flow-muted text-sm')
        with panel_section('Seguimiento', 'tune'):
            status = _tone_select('Estado', details.status.value, STATUS_TONES)
            with ui.column().classes('w-full gap-3').bind_visibility_from(
                status, 'value', value=Status.BLOCKED.value
            ):
                block_reason, block_dependency = blockage_inputs(tracking.blockage)
            priority = _tone_select('Prioridad', details.priority.value, PRIORITY_TONES)
            start_date = ui.input(
                'Fecha de inicio', value=details.start_date.isoformat() if details.start_date else ''
            ).props('outlined type=date stack-label').classes('w-full')
            due_date = ui.input(
                'Fecha de entrega', value=details.due_date.isoformat() if details.due_date else ''
            ).props('outlined type=date stack-label').classes('w-full')
            if expired_date:
                with ui.column().classes('w-full gap-1').bind_visibility_from(
                    status, 'value', backward=lambda value: value != Status.COMPLETED.value
                ):
                    ui.label(
                        'Al reabrir se quitará la fecha anterior si sigue vencida. '
                        'Puedes cambiarla o conservarla.'
                    ).classes('flow-muted text-sm')
                    keep_due_date = ui.checkbox('Conservar la fecha anterior')

    def save() -> None:
        try:
            selected_status = Status(status.value)
            delivery = date.fromisoformat(due_date.value) if due_date.value else None
            if keep_due_date is not None and selected_status != Status.COMPLETED and delivery == expired_date:
                if not keep_due_date.value:
                    delivery = None
            edited = InitiativeDetails(
                name=name.value,
                description=description.value,
                status=selected_status,
                priority=Priority(priority.value),
                start_date=date.fromisoformat(start_date.value) if start_date.value else None,
                due_date=delivery,
                categories=tuple(categories.value or ()),
            )
            blockage = None
            if selected_status == Status.BLOCKED:
                blockage = BlockageDetails(block_reason.value, block_dependency.value)
            if not repository.update(initiative.id, edited, blockage):
                ui.notify('No se encontró la iniciativa.', type='warning')
                return
        except ValueError as error:
            ui.notify(str(error), type='warning')
            return
        except sqlite3.Error:
            logger.exception('No se pudo actualizar la iniciativa')
            ui.notify('No se pudieron guardar los cambios. Inténtalo de nuevo.', type='negative')
            return
        ui.navigate.to(f'/iniciativas/{initiative.id}')

    with ui.row().classes('flow-form-actions w-full justify-end border-t border-zinc-200 px-4 py-3'):
        ui.button('Cancelar', on_click=cancel).props('flat')
        ui.button('Guardar cambios', icon='check', color='indigo-8', on_click=save).props('unelevated no-caps')


def _open_editor(initiative_id: int, repository: InitiativeRepository) -> None:
    initiative = repository.get(initiative_id)
    if initiative is None:
        ui.notify('No se encontró la iniciativa.', type='warning')
        return
    tracking = repository.tracking(initiative_id).get(initiative_id, Tracking())
    with ui.dialog().props('position=right no-backdrop-dismiss') as dialog, ui.card().classes('flow-edit-drawer'):
        dialog.on('hide', dialog.delete)
        with ui.row().classes('w-full items-center justify-between border-b border-zinc-200 px-4 py-3'):
            ui.label('Editar iniciativa').classes('text-xl font-semibold').props('role=heading aria-level=2')
            ui.button(icon='close', on_click=dialog.close).props('flat round aria-label="Cerrar edición"')
        _edit_form(initiative, repository, tracking, dialog.close)
    dialog.open()


def _overview_sections(active: list[Initiative], tracking: dict[int, Tracking], today: date) -> None:
    blockers = []
    for initiative in active:
        summary = tracking.get(initiative.id, Tracking())
        if initiative.details.status == Status.BLOCKED:
            blockers.append((initiative, 'Iniciativa bloqueada', summary.blockage))
        blockers.extend(
            (initiative, f'Actividad bloqueada: {activity.title}', activity.blockage)
            for activity in summary.activities if activity.blockage
        )

    with ui.element('section').props('aria-label=Bloqueos').classes('w-full'):
        with ui.column().classes('w-full gap-3'):
            with ui.row().classes('items-center gap-2'):
                ui.label('Bloqueos').classes('text-lg font-semibold').props('role=heading aria-level=2')
                if blockers:
                    badge(str(len(blockers)), 'red')
            with ui.column().classes('flow-panel w-full gap-0 divide-y divide-zinc-200'):
                if not blockers:
                    ui.label('No hay bloqueos registrados.').classes('flow-muted p-4')
                for initiative, label, blockage in blockers:
                    with ui.row().classes('flow-blockage-row w-full flex-nowrap items-start justify-between gap-3 px-4 py-3'):
                        with ui.column().classes('min-w-0 gap-1'):
                            ui.link(initiative.details.name, f'/iniciativas/{initiative.id}').classes(
                                'flow-link font-semibold flow-wrap'
                            )
                            ui.label(blockage.reason if blockage else 'Sin motivo registrado.').classes(
                                'flow-wrap text-sm'
                            )
                            if blockage and blockage.dependency:
                                ui.label(f'Depende de: {blockage.dependency}').classes('flow-muted flow-wrap text-sm')
                        with ui.element('div').classes('flow-wrap max-w-[50%] shrink-0'):
                            badge(label, 'red')

    dated = sorted(
        (initiative for initiative in active if initiative.details.due_date is not None),
        key=lambda initiative: initiative.details.due_date,
    )
    overdue = [initiative for initiative in dated if initiative.details.due_date < today]
    upcoming = [initiative for initiative in dated if today <= initiative.details.due_date <= today + timedelta(days=7)]
    for title, initiatives, empty, tone in (
        ('Entregas vencidas', overdue, 'No hay entregas vencidas.', 'red'),
        ('Próximas entregas', upcoming, 'No hay entregas en los próximos 7 días.', 'amber'),
        ('Iniciativas activas', active, 'Todavía no hay iniciativas activas. Crea una para empezar.', 'blue'),
    ):
        with ui.element('section').props(f'aria-label="{title}"').classes('w-full'):
            with ui.column().classes('w-full gap-3'):
                with ui.row().classes('items-center gap-2'):
                    ui.label(title).classes('text-lg font-semibold').props('role=heading aria-level=2')
                    if initiatives:
                        badge(str(len(initiatives)), tone)
                _initiative_rows(initiatives, empty, tracking if title == 'Iniciativas activas' else None)


def register_pages(repository: InitiativeRepository) -> None:
    app.colors(primary='#18181B')
    ui.add_css(STYLES, shared=True)
    register_note_pages(repository)
    register_search_page(repository)
    register_backup_page(BackupManager(repository.database_path))

    @ui.page('/')
    def overview() -> None:
        with layout('Vista general'):
            with heading('Vista general', 'Consulta las iniciativas en las que estás trabajando.'):
                _create_button(repository)
            active = [
                initiative for initiative in repository.list()
                if initiative.details.status != Status.COMPLETED
            ]
            _overview_sections(active, repository.tracking(), date.today())

    @ui.page('/iniciativas')
    def initiatives(archivadas: bool = False) -> None:
        with layout('Iniciativas'):
            with heading('Iniciativas', 'Organiza tus compromisos y consulta su estado.'):
                _create_button(repository)
            with ui.row().classes('w-full items-center justify-between gap-3'):
                with ui.row().classes('items-center gap-1'):
                    for label, target, selected in (
                        ('Todas', '/iniciativas', not archivadas),
                        ('Archivadas', '/iniciativas?archivadas=true', archivadas),
                    ):
                        link = ui.link(label, target).classes('flow-link flow-nav text-sm')
                        if selected:
                            link.props('aria-current=page')

                def filter_category(event) -> None:
                    results.refresh(event.value)

                ui.select(
                    repository.category_names(),
                    label='Filtrar por categoría',
                    clearable=True,
                    on_change=filter_category,
                ).props('outlined dense').classes('w-full sm:w-60')

            @ui.refreshable
            def results(category: Optional[str] = None) -> None:
                if category is not None:
                    empty = 'No hay iniciativas con esta categoría.'
                elif archivadas:
                    empty = 'No tienes iniciativas archivadas.'
                else:
                    empty = 'Todavía no hay iniciativas. Crea una para empezar.'
                _initiative_rows(repository.list(archived=archivadas, category=category), empty)

            results()

    @ui.page('/iniciativas/{initiative_id}')
    def initiative_detail(initiative_id: int, actividad: Optional[int] = None, avance: Optional[int] = None) -> None:
        initiative = repository.get(initiative_id)
        with layout('Iniciativas').classes(add='gap-3', remove='gap-6'):
            back_target = '/iniciativas?archivadas=true' if initiative and initiative.archived else '/iniciativas'
            ui.link('← Volver a iniciativas', back_target).classes('flow-link text-sm')
            if initiative is None:
                heading('Iniciativa no encontrada', 'Selecciona una iniciativa del listado.')
                return

            def toggle_archive() -> None:
                try:
                    if not repository.set_archived(initiative.id, not initiative.archived):
                        ui.notify('No se encontró la iniciativa.', type='warning')
                        return
                except sqlite3.Error:
                    logger.exception('No se pudo cambiar el estado de archivo')
                    ui.notify('No se pudo completar la acción. Inténtalo de nuevo.', type='negative')
                    return
                ui.navigate.to(f'/iniciativas/{initiative.id}')

            details = initiative.details
            tone = STATUS_TONES[details.status.value]
            with ui.row().classes('flow-initiative-hero w-full items-center justify-between gap-3').props(
                f'data-tone={tone}'
            ):
                with ui.column().classes('min-w-0 gap-1'):
                    ui.label(details.name).classes('flow-initiative-title text-2xl font-semibold tracking-tight').props(
                        'role=heading aria-level=1'
                    )
                    with ui.row().classes('items-center gap-x-2 gap-y-1'):
                        badge(details.status.value, tone)
                        badge(f'Prioridad {details.priority.value.lower()}', PRIORITY_TONES[details.priority.value])
                        if initiative.archived:
                            badge('Archivada', 'neutral')
                        deadline = f'Entrega: {details.due_date:%d/%m/%Y}' if details.due_date else 'Sin fecha de entrega'
                        ui.label(deadline).classes('flow-muted text-sm')
                with ui.row().classes('items-center gap-2'):
                    ui.link('Notas vinculadas', f'/notas?iniciativa={initiative_id}').classes(
                        'flow-link flow-nav text-sm font-medium'
                    )
                    ui.button(
                        'Editar iniciativa', icon='edit', color='indigo-8',
                        on_click=lambda: _open_editor(initiative.id, repository),
                    ).props('outline')
                    ui.button(
                        'Restaurar' if initiative.archived else 'Archivar',
                        icon='unarchive' if initiative.archived else 'archive',
                        on_click=toggle_archive,
                    ).props('flat no-caps').classes('rounded-lg')
            daily_tracking(initiative, repository, activity_id=actividad, advance_id=avance)
