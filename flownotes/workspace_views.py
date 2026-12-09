import logging
import sqlite3
from dataclasses import dataclass
from datetime import date
from textwrap import shorten
from typing import Optional

from nicegui import ui

from .components import badge, line_icon, progress_meter
from .dates import WEEKDAYS, day_label
from .initiatives import Activity, BlockageDetails, Initiative, Status, Tracking, WorkspaceUpdate
from .notes import NoteDetails
from .storage import InitiativeRepository

logger = logging.getLogger(__name__)

_VISIBLE_ITEMS = 4


def workspace_date(day: date) -> str:
    return f'{WEEKDAYS[day.weekday()].capitalize()}, {day_label(day)}'


def _available(tracking: Tracking) -> list[Activity]:
    return [
        activity for activity in tracking.activities
        if not activity.completed and activity.blockage is None
    ]


@dataclass(frozen=True)
class _Workspace:
    resume: Optional[Initiative]
    tracking: dict[int, Tracking]
    available: list[tuple[Initiative, Activity]]
    waiting: list[tuple[Initiative, str, Optional[BlockageDetails]]]
    commitments: list[Initiative]
    latest: Optional[WorkspaceUpdate]


def _read_workspace(repository: InitiativeRepository) -> _Workspace:
    active = [initiative for initiative in repository.list() if initiative.details.status != Status.COMPLETED]
    tracking = repository.tracking()
    updates = repository.workspace_updates()
    candidates = {}
    available = []
    waiting = []
    for initiative in active:
        summary = tracking.get(initiative.id, Tracking())
        if initiative.details.status == Status.BLOCKED:
            waiting.append((initiative, 'Iniciativa bloqueada', summary.blockage))
        else:
            eligible = _available(summary)
            available.extend((initiative, activity) for activity in eligible)
            if eligible or not summary.pending_count:
                candidates[initiative.id] = initiative
        waiting.extend(
            (initiative, activity.title, activity.blockage)
            for activity in summary.activities if activity.blockage is not None
        )
    resume = next((candidates[update.initiative_id] for update in updates if update.initiative_id in candidates), None)
    if resume is None and candidates:
        resume = next(
            (item for item in candidates.values() if tracking.get(item.id, Tracking()).next_activity),
            next(iter(candidates.values())),
        )
    available.sort(key=lambda item: (item[0] != resume, not item[1].is_next))
    commitments = sorted(
        (initiative for initiative in active if initiative.details.due_date is not None),
        key=lambda initiative: initiative.details.due_date,
    )
    return _Workspace(resume, tracking, available, waiting, commitments, updates[0] if updates else None)


def _card_heading(title: str, glyph: str, tone: str) -> None:
    with ui.row().classes('flow-home-card-heading items-center gap-2').props(f'data-tone={tone}'):
        with ui.element('span').classes('flow-toned-icon'):
            line_icon(glyph)
        ui.label(title).classes('text-sm font-semibold').props('role=heading aria-level=2')


def _update_target(update: WorkspaceUpdate) -> str:
    if update.note_id is not None:
        return f'/notas/{update.note_id}'
    path = f'/iniciativas/{update.initiative_id}'
    if update.advance_id is not None:
        return f'{path}?avance={update.advance_id}'
    if update.activity_id is not None:
        return f'{path}?actividad={update.activity_id}'
    return path


def workspace(repository: InitiativeRepository, today: date) -> None:
    state = _read_workspace(repository)

    def refresh() -> None:
        nonlocal state
        state = _read_workspace(repository)
        resume_card.refresh()
        todo_items.refresh()
        waiting_items.refresh()
        commitments.refresh()
        recent_activity.refresh()

    def complete(initiative_id: int, activity_id: int) -> None:
        try:
            repository.set_activity_completed(initiative_id, activity_id, True)
        except ValueError as error:
            ui.notify(str(error), type='warning')
        except sqlite3.Error:
            logger.exception('No se pudo completar la actividad')
            ui.notify('No se pudo completar la actividad. Inténtalo de nuevo.', type='negative')
        refresh()

    @ui.refreshable
    def resume_card() -> None:
        initiative = state.resume
        with ui.column().classes('flow-panel flow-focus flow-home-resume w-full gap-3').props('data-tone=violet'):
            _card_heading('Retoma tu trabajo', 'circle-dot', 'violet')
            if initiative is None:
                ui.label('Nada para retomar por ahora.').classes('text-xl font-semibold')
                ui.label('Revisa lo que está en espera o registra una iniciativa nueva.').classes('flow-muted')
                return
            summary = state.tracking.get(initiative.id, Tracking())
            next_activity = summary.next_activity or next(iter(_available(summary)), None)
            ui.label(initiative.details.name).classes('flow-wrap text-2xl font-semibold')
            if next_activity is not None:
                ui.label(next_activity.title).classes('flow-wrap flow-muted')
            else:
                ui.label('Abre la iniciativa para definir qué sigue.').classes('flow-muted')
            if summary.progress is not None:
                completed = len(summary.activities) - summary.pending_count
                progress_meter(summary.progress, f'{completed} de {len(summary.activities)} actividades completadas')
            target = f'/iniciativas/{initiative.id}'
            if next_activity is not None:
                target += f'?actividad={next_activity.id}'
            with ui.row().classes('w-full justify-end'):
                ui.button(
                    'Retomar iniciativa', icon='arrow_forward', on_click=lambda: ui.navigate.to(target),
                ).props('unelevated')

    @ui.refreshable
    def todo_items() -> None:
        if not state.available:
            ui.label('No hay actividades disponibles por ahora.').classes('flow-muted text-sm')
            return
        for initiative, activity in state.available[:_VISIBLE_ITEMS]:
            with ui.row().classes('flow-home-task w-full items-center gap-2'):
                def on_completed(event, initiative_id=initiative.id, activity_id=activity.id) -> None:
                    if event.value:
                        complete(initiative_id, activity_id)

                ui.checkbox(activity.title, on_change=on_completed).props('dense').classes('flow-wrap min-w-0')
                if initiative != state.resume:
                    ui.link(initiative.details.name, f'/iniciativas/{initiative.id}?actividad={activity.id}').classes(
                        'flow-muted text-xs flow-wrap'
                    )
        with ui.row().classes('flow-home-card-footer w-full items-center justify-between text-xs gap-2'):
            count = len(state.available)
            ui.label(f'{count} {"actividad disponible" if count == 1 else "actividades disponibles"}').classes(
                'flow-muted'
            )
            if count > _VISIBLE_ITEMS:
                ui.link('Ver iniciativas', '/iniciativas').classes('flow-accent')

    def waiting_item(initiative: Initiative, title: str, blockage: Optional[BlockageDetails]) -> None:
        with ui.column().classes('flow-home-waiting w-full gap-1'):
            ui.link(initiative.details.name, f'/iniciativas/{initiative.id}').classes('flow-link font-semibold flow-wrap')
            if title != 'Iniciativa bloqueada':
                ui.label(title).classes('flow-wrap text-sm')
            if blockage:
                ui.label(blockage.reason).classes('flow-muted flow-wrap text-sm')
                if blockage.dependency:
                    ui.label(f'Pendiente de {blockage.dependency}').classes('flow-muted flow-wrap text-xs')
            badge('Bloqueada', 'red')

    @ui.refreshable
    def waiting_items() -> None:
        if not state.waiting:
            ui.label('No hay bloqueos registrados.').classes('flow-muted text-sm')
            return
        for item in state.waiting[:2]:
            waiting_item(*item)
        if len(state.waiting) > 2:
            with ui.expansion(f'Ver {len(state.waiting) - 2} más').classes('flow-home-card-footer w-full'):
                for item in state.waiting[2:]:
                    waiting_item(*item)

    @ui.refreshable
    def commitments() -> None:
        if not state.commitments:
            ui.label('Todavía no tienes entregas con fecha.').classes('flow-muted text-sm')
            return
        initiative = state.commitments[0]
        due = initiative.details.due_date
        delta = (due - today).days
        interval = 'Vencido' if delta < 0 else 'Hoy' if delta == 0 else 'Mañana' if delta == 1 else f'{delta} días'
        ui.label(interval).classes(f'text-2xl font-semibold {"flow-danger" if delta < 0 else ""}')
        ui.link(f'Entrega de {initiative.details.name}', f'/iniciativas/{initiative.id}').classes('flow-link flow-wrap')
        ui.label(day_label(due)).classes('flow-muted text-xs')
        if len(state.commitments) > 1:
            with ui.expansion('Otros compromisos').classes('flow-home-card-footer w-full'):
                for item in state.commitments[1:]:
                    with ui.row().classes('w-full items-baseline justify-between gap-2 py-1'):
                        ui.link(item.details.name, f'/iniciativas/{item.id}').classes('flow-link flow-wrap')
                        ui.label(day_label(item.details.due_date)).classes('flow-muted text-xs')

    @ui.refreshable
    def recent_activity() -> None:
        with ui.element('section').props('aria-label="Última actividad"').classes('w-full'):
            ui.label('Última actividad').classes('font-semibold mb-2').props('role=heading aria-level=2')
            update = state.latest
            if update is None:
                ui.label('Aún no has registrado actividad.').classes('flow-muted text-sm')
                return
            with ui.row().classes('flow-home-recent w-full items-center justify-between gap-3'):
                with ui.row().classes('min-w-0 items-center gap-3'):
                    with ui.element('span').classes('flow-accent'):
                        line_icon('circle-dot')
                    with ui.column().classes('min-w-0 gap-1'):
                        ui.link(shorten(update.title, width=105, placeholder='…'), _update_target(update)).classes(
                            'flow-link font-medium flow-wrap'
                        )
                        context = f'{update.initiative_name} · {update.action}' if update.initiative_name else update.action
                        ui.label(context).classes('flow-muted text-xs flow-wrap')
                ui.label(day_label(update.occurred_at.date())).classes('flow-muted text-xs')

    def capture() -> None:
        text = quick_note.value.strip()
        if not text:
            ui.notify('Escribe algo antes de guardar la nota.', type='warning')
            return
        first_line = text.splitlines()[0].strip()
        title = first_line if len(first_line) <= 72 else first_line[:71].rstrip() + '…'
        try:
            repository.save_note(NoteDetails(title, text))
        except (ValueError, sqlite3.Error):
            logger.exception('No se pudo crear la nota rápida')
            ui.notify('No se pudo crear la nota. Inténtalo de nuevo.', type='negative')
            return
        quick_note.set_value('')
        ui.notify('Nota guardada.', type='positive')
        refresh()

    resume_card()
    with ui.element('div').classes('flow-home-grid'):
        with ui.column().classes('flow-panel flow-home-card w-full gap-2').props('role=region aria-label="Por hacer"'):
            _card_heading('Por hacer', 'list-checks', 'violet')
            todo_items()
        with ui.column().classes('flow-panel flow-home-card w-full gap-2').props('role=region aria-label="En espera"'):
            _card_heading('En espera', 'clock-3', 'amber')
            waiting_items()
        with ui.column().classes('flow-panel flow-home-card w-full gap-2').props(
            'role=region aria-label="Próximo compromiso"'
        ):
            _card_heading('Próximo compromiso', 'calendar-clock', 'amber')
            commitments()
        with ui.column().classes('flow-panel flow-home-card flow-form-section w-full gap-2').props(
            'role=region aria-label="Captura rápida"'
        ):
            _card_heading('Captura rápida', 'notebook-pen', 'green')
            quick_note = ui.textarea('¿Qué necesitas recordar?').props('outlined dense rows=2').classes('w-full')
            ui.button('Crear nota rápida', icon='add', color='positive', on_click=capture).props('flat dense')
    recent_activity()
