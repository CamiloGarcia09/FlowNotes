import json
import logging
import sqlite3
from datetime import date
from html import escape
from pathlib import Path
from typing import Callable, Mapping, Optional

from nicegui import app, ui

from .backup_views import register_backup_page
from .backups import BackupManager
from .components import badge, heading, layout, line_icon, panel_section, progress_meter
from .initiatives import BlockageDetails, Initiative, InitiativeDetails, Priority, Status, Tracking
from .note_views import register_note_pages
from .search_views import register_search_page
from .sprint_views import register_sprint_page
from .storage import InitiativeRepository
from .tracking_views import blockage_inputs, daily_tracking
from .workspace_views import workspace, workspace_date

logger = logging.getLogger(__name__)

STATUS_TONES = {
    Status.PENDING.value: 'neutral',
    Status.IN_PROGRESS.value: 'violet',
    Status.IN_REVIEW.value: 'blue',
    Status.BLOCKED.value: 'red',
    Status.COMPLETED.value: 'green',
}
PRIORITY_TONES = {
    Priority.LOW.value: 'neutral',
    Priority.MEDIUM.value: 'neutral',
    Priority.HIGH.value: 'amber',
}

def _create_button(repository: InitiativeRepository) -> ui.button:
    with ui.dialog() as dialog, ui.card().classes('flow-form-section w-full max-w-md p-5 gap-4'):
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
    return ui.button('Nueva iniciativa', icon='add', on_click=dialog.open).props('unelevated no-caps').classes('px-3')


def _initiative_rows(
    initiatives: list[Initiative], tracking: Optional[dict[int, Tracking]],
) -> None:
    with ui.column().classes('flow-initiative-list'):
        for initiative in initiatives:
            details = initiative.details
            target = f'/iniciativas/{initiative.id}'
            tone = STATUS_TONES[details.status.value]
            summary = tracking.get(initiative.id, Tracking()) if tracking is not None else None
            with ui.element('article').classes('flow-initiative-card flow-panel'):
                with ui.row().classes('w-full items-center justify-between gap-3'):
                    with ui.row().classes('items-center gap-3 min-w-0 max-w-full flex-nowrap'):
                        with ui.element('span').classes('flow-list-icon').props(f'data-tone={tone}'):
                            line_icon('folder')
                        with ui.column().classes('gap-1 min-w-0'):
                            ui.link(details.name, target).classes('flow-link font-semibold flow-wrap')
                            if details.categories:
                                ui.label(' · '.join(details.categories)).classes('flow-muted text-sm flow-wrap')
                    badge(details.status.value, tone)
                if summary and summary.progress is not None:
                    completed = len(summary.activities) - summary.pending_count
                    progress_meter(summary.progress, f'{completed} de {len(summary.activities)} actividades')
                with ui.row().classes('w-full items-center justify-between gap-2 text-sm'):
                    ui.label(
                        f'Entrega: {details.due_date:%d/%m/%Y}' if details.due_date else 'Sin fecha de entrega'
                    ).classes('flow-muted')
                    if summary and summary.next_activity and details.status != Status.BLOCKED:
                        ui.link(f'Próximo paso: {summary.next_activity.title}', target).classes(
                            'flow-accent text-sm flow-wrap underline-offset-2 hover:underline'
                        )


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

    with ui.row().classes('flow-form-actions w-full justify-end border-t flow-border px-4 py-3'):
        ui.button('Cancelar', on_click=cancel).props('flat')
        ui.button('Guardar cambios', icon='check', on_click=save).props('unelevated no-caps')


def _open_editor(initiative_id: int, repository: InitiativeRepository) -> None:
    initiative = repository.get(initiative_id)
    if initiative is None:
        ui.notify('No se encontró la iniciativa.', type='warning')
        return
    tracking = repository.tracking(initiative_id).get(initiative_id, Tracking())
    with ui.dialog().props('position=right no-backdrop-dismiss') as dialog, ui.card().classes('flow-edit-drawer'):
        dialog.on('hide', dialog.delete)
        with ui.row().classes('w-full items-center justify-between border-b flow-border px-4 py-3'):
            ui.label('Editar iniciativa').classes('text-xl font-semibold').props('role=heading aria-level=2')
            ui.button(icon='close', on_click=dialog.close).props('flat round aria-label="Cerrar edición"')
        _edit_form(initiative, repository, tracking, dialog.close)
    dialog.open()


def register_pages(repository: InitiativeRepository) -> None:
    directory = Path(__file__).resolve().parent
    app.add_static_files('/flownotes-assets', directory / 'assets')
    app.colors(
        primary='#A394FF', dark='#151923', dark_page='#0B0D13', positive='#53DDB0',
        negative='#F87185', warning='#F3BC77',
    )
    ui.add_css(directory / 'theme.css', shared=True)
    ui.add_head_html('<script src="/flownotes-assets/workspace.js"></script>', shared=True)
    register_note_pages(repository)
    register_search_page(repository)
    register_sprint_page(repository)
    register_backup_page(BackupManager(repository.database_path), repository)

    @ui.page('/')
    def focus() -> None:
        today = date.today()
        with layout('Enfoque', repository).classes(add='flow-home', remove='gap-6'):
            with ui.row().classes('flow-home-top w-full items-center justify-between gap-2'):
                ui.label('Enfoque').classes('flow-kicker')
                ui.label(workspace_date(today)).classes('flow-muted text-sm')
            with heading('¿En qué vamos a trabajar hoy?', 'Bienvenido, Ing. Camilo. ¡Qué alegría volver a verte!'):
                _create_button(repository).props(add='outline dense', remove='unelevated')
            workspace(repository, today)

    @ui.page('/iniciativas')
    def initiatives(finalizadas: bool = False) -> None:
        with layout('Iniciativas', repository):
            with heading('Iniciativas', 'Organiza tus compromisos y consulta su estado.'):
                _create_button(repository)
            with ui.row().classes('items-center gap-1'):
                for label, target, selected in (
                    ('Activas', '/iniciativas', not finalizadas),
                    ('Finalizadas', '/iniciativas?finalizadas=true', finalizadas),
                ):
                    link = ui.link(label, target).classes('flow-link flow-nav text-sm')
                    if selected:
                        link.props('aria-current=page')

            items = repository.list()
            items = [item for item in items if (item.details.status == Status.COMPLETED) == finalizadas]
            if not items:
                empty = 'Todavía no tienes iniciativas finalizadas.' if finalizadas else (
                    'Todavía no hay iniciativas. Crea una para empezar.'
                )
                ui.label(empty).classes('flow-muted')
            tracking = None if finalizadas else repository.tracking()
            with ui.element('div').classes('flow-priority-board'):
                for priority, tone in (
                    (Priority.HIGH, 'amber'), (Priority.MEDIUM, 'violet'), (Priority.LOW, 'blue'),
                ):
                    group = [item for item in items if item.details.priority == priority]
                    label = f'Prioridad {priority.value.lower()}'
                    with ui.element('section').classes('flow-panel flow-priority-column').props(
                        f'data-tone={tone} aria-label="{label}"'
                    ):
                        with ui.row().classes('flow-priority-heading w-full items-center justify-between gap-2'):
                            ui.label(label).classes('font-semibold').props('role=heading aria-level=2')
                            badge(str(len(group)), tone)
                        if group:
                            _initiative_rows(group, tracking)
                        else:
                            ui.label('Sin iniciativas').classes('flow-muted text-sm')

    @ui.page('/iniciativas/{initiative_id}')
    def initiative_detail(initiative_id: int, actividad: Optional[int] = None, avance: Optional[int] = None) -> None:
        initiative = repository.get(initiative_id)
        with layout('Iniciativas', repository).classes(add='gap-3', remove='gap-6'):
            back_target = (
                '/iniciativas?finalizadas=true'
                if initiative and initiative.details.status == Status.COMPLETED else '/iniciativas'
            )
            ui.link('← Volver a iniciativas', back_target).classes('flow-link text-sm')
            if initiative is None:
                heading('Iniciativa no encontrada', 'Selecciona una iniciativa del listado.')
                return

            details = initiative.details
            tone = STATUS_TONES[details.status.value]
            tracking = repository.tracking(initiative.id).get(initiative.id, Tracking())

            @ui.refreshable
            def detail_progress(snapshot: Tracking) -> None:
                if snapshot.progress is not None:
                    completed = len(snapshot.activities) - snapshot.pending_count
                    progress_meter(snapshot.progress, f'{completed} de {len(snapshot.activities)} actividades')

            with ui.column().classes('flow-panel flow-initiative-hero w-full gap-3').props(
                f'data-tone={tone}'
            ):
                with ui.row().classes('w-full items-center justify-between gap-3'):
                    with ui.column().classes('min-w-0 gap-1'):
                        ui.label(details.name).classes('flow-initiative-title text-3xl font-semibold').props(
                            'role=heading aria-level=1'
                        )
                        with ui.row().classes('items-center gap-x-2 gap-y-1'):
                            badge(details.status.value, tone)
                            badge(f'Prioridad {details.priority.value.lower()}', PRIORITY_TONES[details.priority.value])
                            deadline = (
                                f'Entrega: {details.due_date:%d/%m/%Y}' if details.due_date else 'Sin fecha de entrega'
                            )
                            ui.label(deadline).classes('flow-muted text-sm')
                    with ui.row().classes('items-center gap-2'):
                        ui.button(
                            'Editar iniciativa', icon='edit', on_click=lambda: _open_editor(initiative.id, repository),
                        ).props('outline')
                detail_progress(tracking)
            daily_tracking(
                initiative, repository, tracking, detail_progress.refresh, activity_id=actividad, advance_id=avance,
            )
