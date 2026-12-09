import logging
import sqlite3
from calendar import Calendar
from datetime import date
from textwrap import shorten
from typing import Optional

from nicegui import ui

from .components import badge, heading, layout, panel_section
from .dates import MONTHS, WEEKDAYS, day_label
from .notes import NOTE_IMAGE_MARKUP
from .sprints import Sprint, sprint_by_number, sprint_number
from .storage import InitiativeRepository

logger = logging.getLogger(__name__)


def _shift_month(month: date, step: int) -> Optional[date]:
    year, month_index = divmod(month.year * 12 + month.month - 1 + step, 12)
    return date(year, month_index + 1, 1) if date.min.year <= year <= date.max.year else None


def _sprint_setup(repository: InitiativeRepository) -> None:
    with panel_section('Configura el primer sprint', 'tune'):
        ui.label(
            'Elige el día de inicio. A partir de esa fecha FlowNotes calculará los sprints consecutivos '
            'de 15 días naturales.'
        ).classes('flow-muted max-w-lg')
        first_day = ui.input('Fecha de inicio del primer sprint', value=date.today().isoformat()).props(
            'outlined stack-label type=date'
        ).classes('w-full max-w-xs')

        def confirm_date() -> None:
            try:
                start = date.fromisoformat(first_day.value)
            except (TypeError, ValueError):
                ui.notify('Elige una fecha de inicio válida.', type='warning')
                return

            with ui.dialog() as dialog, ui.card().classes('flow-form-section w-full max-w-md gap-4'):
                dialog.on('hide', dialog.delete)
                ui.label('Confirmar inicio de los sprints').classes('text-lg font-semibold')
                ui.label(
                    f'El Sprint 1 comienza el {day_label(start)} de {start.year}. '
                    'Esta fecha se guarda una sola vez.'
                ).classes('flow-muted')

                def save() -> None:
                    try:
                        if not repository.set_sprint_anchor(start):
                            ui.notify('La fecha de inicio ya está configurada.', type='info')
                    except sqlite3.Error:
                        logger.exception('No se pudo guardar el inicio de los sprints')
                        ui.notify('No se pudo guardar la fecha. Inténtalo de nuevo.', type='negative')
                        return
                    ui.navigate.to('/sprints')

                with ui.row().classes('w-full justify-end'):
                    ui.button('Cancelar', on_click=dialog.close).props('flat')
                    ui.button('Confirmar inicio', on_click=save).props('unelevated')
            dialog.open()

        ui.button('Guardar fecha de inicio', icon='check', on_click=confirm_date).props('unelevated')


def _sprint_workspace(
    repository: InitiativeRepository, anchor: date, requested_number: Optional[int], requested_month: Optional[date],
) -> None:
    today = date.today()
    current_number = sprint_number(anchor, today) or 1
    selected = sprint_by_number(anchor, requested_number or current_number) or sprint_by_number(anchor, current_number)
    default_day = max(anchor, today) if selected.number == current_number else selected.starts_on
    month = (requested_month or default_day).replace(day=1)

    def remember_selection() -> None:
        ui.run_javascript(
            f'history.replaceState(null, "", "/sprints?sprint={selected.number}&mes={month.isoformat()}")'
        )

    def show_month(target: date) -> None:
        nonlocal month
        month = target
        remember_selection()
        calendar_panel.refresh()

    def select_sprint(target: Sprint, target_month: date) -> None:
        nonlocal selected, month
        selected = target
        month = target_month
        remember_selection()
        calendar_panel.refresh()
        retrospective.refresh()

    def select_day(day: date) -> None:
        period = sprint_number(anchor, day)
        if period is not None:
            target = sprint_by_number(anchor, period)
            if target is not None:
                select_sprint(target, day.replace(day=1))

    @ui.refreshable
    def calendar_panel() -> None:
        previous = _shift_month(month, -1)
        following = _shift_month(month, 1)
        with panel_section('Calendario de sprints', 'calendar'):
            with ui.row().classes('w-full items-center justify-between gap-1'):
                backward = ui.button(icon='chevron_left', on_click=lambda: show_month(previous)).props(
                    'flat round dense aria-label="Mes anterior"'
                )
                if previous is None:
                    backward.disable()
                ui.label(f'{MONTHS[month.month - 1].capitalize()} de {month.year}').classes('font-semibold')
                forward = ui.button(icon='chevron_right', on_click=lambda: show_month(following)).props(
                    'flat round dense aria-label="Mes siguiente"'
                )
                if following is None:
                    forward.disable()

            with ui.element('div').classes('flow-sprint-calendar w-full').props(
                'role=group aria-label="Selecciona un día para mostrar su sprint"'
            ):
                for weekday in WEEKDAYS:
                    ui.label(weekday[:3].capitalize()).classes('flow-sprint-weekday')
                for year, month_number, day_number, _ in Calendar().itermonthdays4(month.year, month.month):
                    if not date.min.year <= year <= date.max.year:
                        ui.element('span')
                        continue
                    day = date(year, month_number, day_number)
                    number = sprint_number(anchor, day)
                    chosen = number == selected.number
                    period_label = f', Sprint {number}' if number is not None else ', antes del primer sprint'
                    with ui.element('button').classes('flow-sprint-day').props(
                        f'type=button aria-label="{day_label(day)} de {day.year}{period_label}"'
                    ) as cell:
                        ui.label(str(day.day))
                    if number is None:
                        cell.props('disabled')
                    else:
                        cell.props(f'aria-pressed={str(chosen).lower()} data-band={number % 2}')
                        if sprint_by_number(anchor, number).starts_on == day:
                            cell.classes('flow-sprint-start')
                        cell.on('click', lambda _, picked=day: select_day(picked))
                    if day.month != month.month:
                        cell.classes('flow-sprint-adjacent')
                    if day == today:
                        cell.props('aria-current=date')

            with ui.row().classes('w-full items-center justify-between gap-2'):
                ui.label('Elige cualquier día para ver su sprint.').classes('flow-muted text-xs')
                ui.button('Hoy', on_click=lambda: select_day(max(anchor, today))).props('flat dense')
            ui.label(f'Primer sprint: {anchor:%d/%m/%Y}').classes('flow-muted text-xs')

    @ui.refreshable
    def retrospective() -> None:
        previous = sprint_by_number(anchor, selected.number - 1)
        following = sprint_by_number(anchor, selected.number + 1)
        activities = repository.sprint_activities(selected)
        notes = repository.sprint_notes(selected)
        with ui.column().classes('w-full gap-3'):
            with ui.column().classes('flow-panel flow-next-card w-full gap-2 p-4'):
                with ui.row().classes('w-full items-center justify-between gap-2'):
                    ui.label(f'Sprint {selected.number}').classes('text-2xl font-semibold').props(
                        'role=heading aria-level=2'
                    )
                    with ui.row().classes('items-center gap-1'):
                        backward = ui.button(
                            icon='chevron_left',
                            on_click=lambda: select_sprint(previous, previous.starts_on.replace(day=1)),
                        ).props('flat round dense aria-label="Sprint anterior"')
                        if previous is None:
                            backward.disable()
                        forward = ui.button(
                            icon='chevron_right',
                            on_click=lambda: select_sprint(following, following.starts_on.replace(day=1)),
                        ).props('flat round dense aria-label="Sprint siguiente"')
                        if following is None:
                            forward.disable()
                ui.label(
                    f'{selected.starts_on:%d/%m/%Y} – {selected.ends_on:%d/%m/%Y}'
                ).classes('flow-muted text-sm')
                if selected.starts_on <= today <= selected.ends_on:
                    badge('Sprint actual', 'violet')

            with ui.row().classes('flow-sprint-jumps w-full gap-3'):
                ui.link(f'Actividades ({len(activities)})', '#actividades-del-sprint').classes('flow-accent text-sm')
                ui.link(f'Notas ({len(notes)})', '#notas-del-sprint').classes('flow-accent text-sm')

            with ui.element('div').classes('flow-sprint-results w-full'):
                with panel_section(f'Actividades ({len(activities)})', 'checklist').props('id=actividades-del-sprint'):
                    if not activities:
                        ui.label('No hay actividades registradas en este sprint.').classes('flow-muted text-sm')
                    with ui.column().classes('flow-divide w-full gap-0'):
                        for activity in activities:
                            with ui.column().classes('w-full gap-1 py-2'):
                                ui.link(
                                    activity.title, f'/iniciativas/{activity.initiative_id}?actividad={activity.id}',
                                ).classes('flow-link font-semibold flow-wrap')
                                suffix = ' · Archivada' if activity.archived else ''
                                ui.label(f'{activity.initiative_name}{suffix}').classes('flow-muted flow-wrap text-xs')
                                if activity.description:
                                    ui.label(activity.description).classes(
                                        'flow-muted flow-work-preview flow-wrap text-sm'
                                    )
                                with ui.row().classes('items-center gap-2'):
                                    if activity.completed:
                                        badge('Completada', 'green')
                                    else:
                                        badge('Por hacer', 'neutral')
                                    reference = activity.completed_on or activity.created_on
                                    label = 'Finalizada' if activity.completed_on else 'Creada'
                                    ui.label(f'{label}: {reference:%d/%m/%Y}').classes('flow-muted text-xs')
                with panel_section(f'Notas ({len(notes)})', 'description').props('id=notas-del-sprint'):
                    if not notes:
                        ui.label('No hay notas creadas en este sprint.').classes('flow-muted text-sm')
                    with ui.column().classes('flow-divide w-full gap-0'):
                        for note in notes:
                            with ui.column().classes('w-full gap-1 py-2'):
                                ui.link(note.details.title, f'/notas/{note.id}').classes(
                                    'flow-link font-semibold flow-wrap'
                                )
                                ui.label(f'Creada: {note.created_on:%d/%m/%Y}').classes('flow-muted text-xs')
                                excerpt = NOTE_IMAGE_MARKUP.sub('[Imagen]', note.details.content)
                                if excerpt.strip():
                                    ui.label(shorten(excerpt, width=140, placeholder='…')).classes(
                                        'flow-muted flow-wrap text-sm'
                                    )
            ui.label(
                'Las actividades anteriores sin fecha registrada no aparecen en la retrospectiva.'
            ).classes('flow-muted text-xs')

    with ui.element('div').classes('flow-sprints-layout w-full'):
        with ui.element('aside').classes('flow-sprints-calendar-column'):
            calendar_panel()
        with ui.element('section').props('aria-label="Retrospectiva del sprint"'):
            retrospective()


def register_sprint_page(repository: InitiativeRepository) -> None:
    @ui.page('/sprints')
    def sprints(sprint: Optional[int] = None, mes: Optional[date] = None) -> None:
        anchor = repository.sprint_anchor()
        with layout('Sprints', repository):
            heading('Sprints', 'Consulta las actividades y notas de cada período para preparar tu retrospectiva.')
            if anchor is None:
                _sprint_setup(repository)
            else:
                _sprint_workspace(repository, anchor, sprint, mes)
