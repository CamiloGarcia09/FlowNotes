import logging
import sqlite3
from datetime import date
from typing import Callable, Optional

from nicegui import ui

from .components import badge, line_icon, panel_section
from .initiatives import Activity, BlockageDetails, Initiative, Status, TimelineEntry, Tracking
from .storage import InitiativeRepository

logger = logging.getLogger(__name__)

TIMELINE_TONES = {'Avance': 'violet', 'Bloqueo': 'red', 'Desbloqueo': 'green'}


def blockage_inputs(blockage: Optional[BlockageDetails] = None) -> tuple[ui.textarea, ui.input]:
    reason = ui.textarea('Motivo del bloqueo', value=blockage.reason if blockage else '').props(
        'outlined stack-label rows=2'
    ).classes('w-full')
    dependency = ui.input('De quién o qué depende (opcional)', value=blockage.dependency if blockage else '').props(
        'outlined stack-label'
    ).classes('w-full')
    return reason, dependency


def _tracking_action(write: Callable[[], None]) -> bool:
    try:
        write()
    except ValueError as error:
        ui.notify(str(error), type='warning')
        return False
    except sqlite3.Error:
        logger.exception('No se pudo guardar el seguimiento')
        ui.notify('No se pudo guardar. Inténtalo de nuevo.', type='negative')
        return False
    return True


def _block_dialog(
    activity: Activity, submit: Callable[[BlockageDetails], None], saved: Callable[[], None],
) -> None:
    with ui.dialog() as dialog, ui.card().classes('flow-form-section w-full max-w-md gap-4'):
        dialog.on('hide', dialog.delete)
        ui.label('Editar bloqueo' if activity.blockage else 'Bloquear actividad').classes('text-lg font-semibold')
        ui.label(activity.title).classes('flow-muted flow-wrap')
        reason, dependency = blockage_inputs(activity.blockage)

        def save() -> None:
            if _tracking_action(lambda: submit(BlockageDetails(reason.value, dependency.value))):
                dialog.close()
                saved()

        with ui.row().classes('w-full justify-end'):
            ui.button('Cancelar', on_click=dialog.close).props('flat')
            ui.button('Guardar bloqueo', color='negative', on_click=save).props('unelevated')
    dialog.open()


def _advance_dialog(
    activities: tuple[Activity, ...], submit: Callable[[date, str, Optional[int]], None], saved: Callable[[], None],
) -> None:
    with ui.dialog() as dialog, ui.card().classes('flow-form-section w-full max-w-md gap-4'):
        dialog.on('hide', dialog.delete)
        ui.label('Registrar avance').classes('text-lg font-semibold')
        description = ui.textarea('¿Qué avanzó?').props('outlined stack-label rows=3').classes('w-full')
        activity = None
        if activities:
            activity = ui.select(
                {item.id: item.title for item in activities},
                label='Actividad vinculada (opcional)',
                clearable=True,
                with_input=True,
            ).props('outlined stack-label').classes('w-full')
        day = ui.input('Fecha del avance', value=date.today().isoformat()).props(
            'outlined type=date stack-label'
        ).classes('w-full')

        def save() -> None:
            if not day.value:
                ui.notify('Elige una fecha para el avance.', type='warning')
                return
            activity_id = activity.value if activity is not None else None
            if _tracking_action(lambda: submit(date.fromisoformat(day.value), description.value, activity_id)):
                dialog.close()
                saved()

        with ui.row().classes('w-full justify-end'):
            ui.button('Cancelar', on_click=dialog.close).props('flat')
            ui.button('Guardar avance', on_click=save).props('unelevated')
    dialog.open()


def _activity_action(icon: str, label: str, color: str, action: Callable[[], None]) -> None:
    ui.button(icon=icon, color=color, on_click=action).props(f'flat round aria-label="{label}" title="{label}"')


def _activity_editor(activity: Activity, submit: Callable[[str, str], None], saved: Callable[[], None]) -> None:
    with ui.dialog() as dialog, ui.card().classes('flow-form-section w-full max-w-md gap-4'):
        dialog.on('hide', dialog.delete)
        ui.label('Editar actividad').classes('text-lg font-semibold')
        if activity.created_on or activity.completed_on:
            with ui.row().classes('items-center gap-3 text-xs flow-muted'):
                if activity.created_on:
                    ui.label(f'Creada: {activity.created_on:%d/%m/%Y}')
                if activity.completed_on:
                    ui.label(f'Finalizada: {activity.completed_on:%d/%m/%Y}')
        name = ui.input('Nombre de la actividad', value=activity.title).props('outlined stack-label').classes('w-full')
        description = ui.textarea('Descripción de la actividad', value=activity.description).props(
            'outlined stack-label rows=5'
        ).classes('w-full')

        def save() -> None:
            if _tracking_action(lambda: submit(name.value, description.value)):
                dialog.close()
                saved()

        with ui.row().classes('w-full justify-end'):
            ui.button('Cancelar', on_click=dialog.close).props('flat')
            ui.button('Guardar actividad', on_click=save).props('unelevated')
    dialog.open()


def _timeline_entry(entry: TimelineEntry, highlighted: bool = False) -> None:
    with ui.column().classes('flow-timeline-entry w-full gap-1') as card:
        if highlighted:
            card.classes('flow-search-target').props('id=resultado-encontrado')
        with ui.row().classes('items-center gap-2'):
            badge(entry.kind, TIMELINE_TONES[entry.kind])
            ui.label(f'{entry.day:%d/%m/%Y}').classes('flow-muted text-sm')
        if entry.activity:
            ui.label(entry.activity).classes('font-semibold flow-wrap')
        ui.label(entry.text).classes('flow-wrap whitespace-pre-wrap')
        if entry.dependency:
            ui.label(f'Depende de: {entry.dependency}').classes('flow-muted flow-wrap text-sm')


def daily_tracking(
    initiative: Initiative, repository: InitiativeRepository, tracking: Tracking,
    update_progress: Callable[[Tracking], None], *,
    activity_id: Optional[int] = None, advance_id: Optional[int] = None,
) -> None:
    initiative_id = initiative.id
    entries = repository.timeline(initiative_id)
    focused_advance = advance_id is not None and any(
        entry.id == advance_id and entry.kind == 'Avance' for entry in entries
    )
    focused_activity = next((activity for activity in tracking.activities if activity.id == activity_id), None)

    def progress_label() -> str:
        if tracking.progress is None:
            return 'Sin actividades'
        pending = tracking.pending_count
        noun = 'pendiente' if pending == 1 else 'pendientes'
        return f'{tracking.progress} % completado · {pending} {noun}'

    def completed_count() -> int:
        return len(tracking.activities) - tracking.pending_count

    def refresh(next_cleared: bool = False) -> None:
        nonlocal tracking, entries
        tracking = repository.tracking(initiative_id).get(initiative_id, Tracking())
        entries = repository.timeline(initiative_id)
        update_progress(tracking)
        work_focus.refresh()
        latest_update.refresh()
        progress.set_text(progress_label())
        pending_activities.refresh()
        completed.set_text(f'Completadas ({completed_count()})')
        completed.set_visibility(completed_count() > 0)
        completed_activities.refresh()
        advances.refresh()
        blockage_history.refresh()
        if next_cleared and any(not activity.completed and not activity.blockage for activity in tracking.activities):
            ui.notify('Elige otra actividad como próximo paso cuando quieras.', type='info')

    def commit(write: Callable[[], None], next_cleared: bool = False) -> None:
        if _tracking_action(write):
            refresh(next_cleared)

    def set_completed(activity: Activity, value: bool) -> None:
        saved = _tracking_action(lambda: repository.set_activity_completed(initiative_id, activity.id, value))
        refresh(next_cleared=saved and activity.is_next and value)

    def activity_row(activity: Activity) -> None:
        def show_activity_editor() -> None:
            with dialogs:
                _activity_editor(
                    activity,
                    lambda title, description: repository.update_activity(initiative_id, activity.id, title, description),
                    refresh,
                )

        def show_block_dialog() -> None:
            with dialogs:
                _block_dialog(
                    activity,
                    lambda details: repository.set_activity_blockage(initiative_id, activity.id, details),
                    lambda: refresh(next_cleared=activity.is_next),
                )

        def unblock() -> None:
            commit(lambda: repository.set_activity_blockage(initiative_id, activity.id, None))

        with ui.element('article').classes('flow-activity w-full px-3 py-2') as row:
            if not focused_advance and activity.id == activity_id:
                row.classes('flow-search-target').props('id=resultado-encontrado')
            with ui.row().classes('w-full items-center justify-between gap-1'):
                checkbox = ui.checkbox(
                    activity.title,
                    value=activity.completed,
                    on_change=lambda event: set_completed(activity, event.value),
                )
                checkbox.classes('min-w-0 max-w-full flow-wrap')
                if activity.blockage:
                    checkbox.disable()
                with ui.row().classes('items-center gap-0'):
                    _activity_action('edit', 'Editar actividad', 'primary', show_activity_editor)
                    if activity.blockage:
                        _activity_action('block', 'Editar bloqueo', 'negative', show_block_dialog)
                        _activity_action('lock_open', 'Desbloquear actividad', 'negative', unblock)
                    elif not activity.completed:
                        _activity_action(
                            'star' if activity.is_next else 'star_border',
                            'Quitar próximo paso' if activity.is_next else 'Marcar como próximo paso',
                            'primary',
                            lambda: commit(
                                lambda: repository.set_next_activity(initiative_id, activity.id, not activity.is_next)
                            ),
                        )
                        _activity_action('block', 'Bloquear actividad', 'negative', show_block_dialog)
            if activity.description:
                ui.label(activity.description).classes(
                    'flow-muted flow-work-preview flow-wrap whitespace-pre-wrap text-sm pl-2 pb-2'
                )
            label, day = (
                ('Finalizada', activity.completed_on) if activity.completed else ('Creada', activity.created_on)
            )
            ui.label(f'{label}: {day:%d/%m/%Y}' if day else f'{label}: fecha no registrada').classes(
                'flow-muted text-xs pl-2 pb-2'
            )
            if activity.is_next or activity.blockage:
                with ui.row().classes('items-start gap-2 pl-2 pb-2'):
                    if activity.is_next:
                        badge('Próximo paso', 'violet')
                    else:
                        badge('Bloqueada', 'red')
                        ui.label(activity.blockage.reason).classes('flow-wrap text-sm')
                        if activity.blockage.dependency:
                            ui.label(f'Depende de: {activity.blockage.dependency}').classes('flow-muted flow-wrap text-sm')

    def show_advance_dialog() -> None:
        current = repository.tracking(initiative_id).get(initiative_id, Tracking())
        with dialogs:
            _advance_dialog(
                tuple(activity for activity in current.activities if not activity.completed),
                lambda day, text, activity_id: repository.record_advance(initiative_id, day, text, activity_id),
                refresh,
            )

    @ui.refreshable
    def work_focus() -> None:
        blocked = initiative.details.status == Status.BLOCKED
        if blocked:
            with ui.column().classes('flow-panel w-full gap-1 px-4 py-3 mb-3'):
                badge('Iniciativa bloqueada', 'red')
                ui.label(tracking.blockage.reason if tracking.blockage else 'Sin motivo registrado.').classes(
                    'text-sm flow-wrap'
                )
                if tracking.blockage and tracking.blockage.dependency:
                    ui.label(f'Depende de: {tracking.blockage.dependency}').classes('flow-muted text-sm flow-wrap')

        next_activity = tracking.next_activity
        with ui.column().classes('flow-panel flow-next-card w-full gap-2 px-4 py-3'):
            ui.label('Próximo paso').classes('flow-kicker flow-accent')
            if blocked:
                ui.label('En pausa mientras se resuelve el bloqueo.').classes('flow-muted text-sm')
            elif next_activity:
                ui.label(next_activity.title).classes('font-semibold flow-wrap')
                if next_activity.description:
                    ui.label(next_activity.description).classes('flow-muted flow-work-preview flow-wrap text-sm')
                ui.button(
                    'Completar próximo paso', icon='check', on_click=lambda: set_completed(next_activity, True),
                ).props('unelevated dense').classes('px-2')
            elif any(not activity.completed and not activity.blockage for activity in tracking.activities):
                ui.label('Usa la estrella de una actividad para elegir qué sigue.').classes('flow-muted text-sm')
            else:
                ui.label('No hay actividades disponibles como próximo paso.').classes('flow-muted text-sm')

    @ui.refreshable
    def latest_update() -> None:
        latest = next((entry for entry in entries if entry.kind == 'Avance'), None)
        with ui.row().classes('w-full items-center justify-between gap-x-2 gap-y-0'):
            ui.label('Último avance').classes('text-sm font-semibold')
            if latest:
                ui.label(f'{latest.day:%d/%m/%Y}').classes('flow-muted text-xs')
        if latest:
            if latest.activity:
                ui.label(f'Actividad: {latest.activity}').classes('flow-muted flow-work-preview flow-wrap text-xs')
            ui.label(latest.text).classes('flow-work-preview flow-wrap text-sm')
        else:
            ui.label('Aún no has registrado avances.').classes('flow-muted text-sm')

    @ui.refreshable
    def pending_activities() -> None:
        pending = [activity for activity in tracking.activities if not activity.completed]
        if not pending:
            ui.label('No hay actividades pendientes.').classes('flow-muted text-sm px-3 py-2')
        for activity in sorted(pending, key=lambda item: (not item.is_next, item.blockage is None)):
            activity_row(activity)

    @ui.refreshable
    def completed_activities() -> None:
        for activity in tracking.activities:
            if activity.completed:
                activity_row(activity)

    @ui.refreshable
    def advances() -> None:
        manual_entries = [entry for entry in entries if entry.kind == 'Avance']
        if not manual_entries:
            ui.label('Aún no has registrado avances.').classes('flow-muted text-sm')
        for entry in manual_entries:
            _timeline_entry(entry, highlighted=focused_advance and entry.id == advance_id)

    @ui.refreshable
    def blockage_history() -> None:
        block_entries = [entry for entry in entries if entry.kind != 'Avance']
        with ui.column().classes('w-full gap-3 px-4 pb-4'):
            if not block_entries:
                ui.label('Todavía no hay bloqueos o desbloqueos registrados.').classes('flow-muted text-sm')
            for entry in block_entries:
                _timeline_entry(entry)

    def add_activity() -> None:
        if _tracking_action(lambda: repository.add_activity(initiative_id, title.value, new_description.value)):
            title.set_value('')
            new_description.set_value('')
            new_description.set_visibility(False)
            description_toggle.props('aria-expanded=false')
            title.run_method('focus')
            refresh()

    def toggle_description() -> None:
        visible = not new_description.visible
        new_description.set_visibility(visible)
        description_toggle.props(f'aria-expanded={str(visible).lower()}')
        if visible:
            new_description.run_method('focus')

    with ui.column().classes('w-full gap-0'):
        dialogs = ui.element('div').classes('contents')
        with ui.tabs().props('align=left dense inline-label active-color=primary indicator-color=primary').classes(
            'flow-work-tabs w-full'
        ) as tabs:
            work_tab = ui.tab('trabajo', 'Trabajo', icon='checklist')
            advances_tab = ui.tab('avances', 'Avances', icon='history')

        with ui.tab_panels(
            tabs, value=advances_tab if focused_advance else work_tab, animated=False,
        ).classes('flow-work-panels w-full'):
            with ui.tab_panel(work_tab):
                with ui.element('div').classes('flow-workspace-grid'):
                    with ui.element('div').classes('flow-work-focus min-w-0'):
                        work_focus()
                    with panel_section('Actividades', 'checklist').classes('flow-work-main'):
                        progress = ui.label(progress_label()).classes('flow-muted text-sm')
                        with ui.row().classes('w-full items-center gap-2'):
                            title = ui.input('Nueva actividad').props('outlined dense').classes('grow min-w-0')
                            title.on('keydown.enter', add_activity)
                            description_toggle = ui.button(icon='notes', on_click=toggle_description).props(
                                'flat dense aria-label="Añadir descripción" title="Añadir descripción" aria-expanded=false'
                            ).classes('px-2')
                            ui.button('Añadir actividad', icon='add', on_click=add_activity).props('unelevated')
                        new_description = ui.textarea('Descripción nueva (opcional)').props(
                            'outlined stack-label rows=3'
                        ).classes('w-full')
                        description_toggle.props(f'aria-controls={new_description.html_id}')
                        new_description.set_visibility(False)
                        with ui.column().classes('flow-panel flow-work-list flow-divide w-full flex-nowrap gap-0'):
                            pending_activities()
                        with ui.expansion(
                            f'Completadas ({completed_count()})', icon='done_all',
                            value=bool(focused_activity and focused_activity.completed),
                        ).classes('flow-panel w-full') as completed:
                            with ui.column().classes('flow-work-list flow-divide w-full flex-nowrap gap-0'):
                                completed_activities()
                        completed.set_visibility(completed_count() > 0)
                    with ui.column().classes('flow-work-context w-full min-w-0 gap-3'):
                        with ui.column().classes('flow-panel w-full gap-2 px-4 py-3'):
                            latest_update()
                            ui.button(
                                'Ver avances', on_click=lambda: tabs.set_value(advances_tab),
                            ).props('flat dense').classes('px-1')
                        with ui.column().classes('flow-panel w-full gap-2 px-4 py-3'):
                            ui.link('Notas vinculadas', f'/notas?iniciativa={initiative_id}').classes(
                                'flow-link font-semibold'
                            )
                            linked_notes = repository.list_notes(initiative_id)
                            if not linked_notes:
                                ui.label('Sin notas vinculadas.').classes('flow-muted text-sm')
                            for note in linked_notes[:3]:
                                with ui.link(
                                    target=f'/notas/{note.id}?iniciativa={initiative_id}',
                                ).classes('flow-accent inline-flex items-center gap-2 text-sm hover:underline'):
                                    line_icon('file-text')
                                    ui.label(note.details.title).classes('flow-wrap')
            with ui.tab_panel(advances_tab):
                with panel_section('Avances registrados', 'history'):
                    ui.button(
                        'Registrar avance', icon='add', on_click=show_advance_dialog,
                    ).props('unelevated')
                    advances()
                    with ui.expansion('Historial de bloqueos', icon='lock_clock').classes('flow-panel w-full'):
                        blockage_history()

        if focused_advance or focused_activity:
            ui.timer(0.2, lambda: ui.run_javascript(
                "document.getElementById('resultado-encontrado')?.scrollIntoView({block: 'nearest'})"
            ), once=True)
