from nicegui import ui

from .initiatives import Status
from .storage import InitiativeRepository

def line_icon(name: str) -> None:
    ui.html(
        f'<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" '
        f'stroke-linecap="round" stroke-linejoin="round"><use href="/flownotes-assets/lucide.svg#{name}"/></svg>',
        sanitize=False,
    ).classes('flow-icon').props('aria-hidden=true')


def layout(section: str, repository: InitiativeRepository) -> ui.column:
    ui.dark_mode(True)
    with ui.element('header').classes('flow-header'):
        with ui.link(target='/').classes('flow-brand flow-link').props('aria-label=FlowNotes'):
            with ui.element('span').classes('flow-brand-mark'):
                line_icon('layers')
            ui.label('FlowNotes').classes('font-semibold')
        with ui.element('button').classes('flow-toggle-mobile flow-icon-button').props(
            'type=button aria-label="Mostrar navegación" aria-controls=flow-sidebar aria-expanded=false'
        ) as mobile_toggle:
            line_icon('panel-left')
        mobile_toggle.on('click', js_handler='event => window.flowToggleSidebar(event.currentTarget)')

    with ui.element('div').classes('flow-shell'):
        with ui.element('aside').props('id=flow-sidebar').classes('flow-sidebar'):
            with ui.row().classes('flow-sidebar-top items-center justify-between'):
                ui.label('Espacio personal').classes('flow-sidebar-label flow-kicker')
                with ui.element('button').classes('flow-toggle-desktop flow-icon-button').props(
                    'type=button aria-label="Plegar o expandir navegación" aria-controls=flow-sidebar'
                ) as desktop_toggle:
                    line_icon('panel-left')
                desktop_toggle.on('click', js_handler='event => window.flowToggleSidebar(event.currentTarget)')
            with ui.element('nav').props('aria-label="Navegación principal"').classes('flow-sidebar-nav'):
                for name, target, glyph in (
                    ('Enfoque', '/', 'layout-dashboard'),
                    ('Iniciativas', '/iniciativas', 'folder'),
                    ('Sprints', '/sprints', 'calendar-clock'),
                    ('Notas', '/notas', 'notebook-pen'),
                    ('Buscar', '/buscar', 'search'),
                    ('Configuración', '/configuracion', 'settings'),
                ):
                    with ui.link(target=target).classes('flow-side-link').props(
                        f'aria-label="{name}" title="{name}"'
                    ) as link:
                        line_icon(glyph)
                        ui.label(name).classes('flow-sidebar-label')
                        if name == section:
                            link.props('aria-current=page')
            active = [item for item in repository.list() if item.details.status != Status.COMPLETED]
            if active:
                tracking = repository.tracking()
                with ui.element('nav').classes('flow-sidebar-projects').props('aria-label="Iniciativas activas"'):
                    ui.label('Iniciativas activas').classes('flow-kicker')
                    for initiative in active:
                        details = initiative.details
                        summary = tracking.get(initiative.id)
                        status = details.status.value
                        if summary is not None and summary.progress is not None:
                            status = f'{summary.progress}% · {status}'
                        tone = 'red' if details.status == Status.BLOCKED else 'violet'
                        with ui.link(target=f'/iniciativas/{initiative.id}').classes('flow-project-link').props(
                            f'data-tone={tone}'
                        ):
                            ui.element('span').classes('flow-project-dot').props('aria-hidden=true')
                            with ui.column().classes('min-w-0 gap-1'):
                                ui.label(details.name).classes('flow-wrap font-semibold')
                                ui.label(status).classes('flow-muted text-xs')
            with ui.row().classes('flow-sidebar-footer').props('title="Ing. Juan Camilo Garcia Aguirre"'):
                with ui.element('span').classes('flow-profile-avatar'):
                    ui.icon('person_outline', size='19px').props('aria-hidden=true')
                ui.label('Ing. Juan Camilo Garcia Aguirre').classes('flow-sidebar-label flow-profile-name')
        ui.element('button').classes('flow-nav-overlay').props(
            'type=button aria-label="Cerrar navegación"'
        ).on('click', js_handler='() => window.flowCloseMobileSidebar()')
        with ui.element('main').classes('flow-width'):
            content = ui.column().classes('w-full gap-6')
    return content


def heading(title: str, description: str) -> ui.row:
    with ui.row().classes('w-full items-center justify-between gap-4') as row:
        with ui.column().classes('gap-1'):
            ui.label(title).classes('text-3xl font-semibold tracking-tight flow-wrap').props('role=heading aria-level=1')
            ui.label(description).classes('flow-muted')
    return row


def badge(text: str, tone: str) -> None:
    ui.label(text).classes('flow-pill').props(f'data-tone={tone}')


def progress_meter(value: int, description: str) -> None:
    with ui.column().classes('flow-progress gap-1.5') as meter:
        if value == 100:
            meter.classes('is-complete')
        with ui.row().classes('w-full items-baseline justify-between gap-2'):
            ui.label(description).classes('flow-muted text-sm')
            ui.label(f'{value}%').classes('flow-progress-value text-sm font-semibold')
        with ui.element('div').classes('flow-progress-track w-full').props(
            f'role=progressbar aria-label="Progreso de actividades" aria-valuenow={value} aria-valuemin=0 aria-valuemax=100'
        ):
            ui.element('div').classes('flow-progress-fill').style(f'width: {value}%')


def panel_section(title: str, icon: str) -> ui.column:
    with ui.column().classes('flow-panel flow-form-section w-full gap-4') as section:
        with ui.row().classes('items-center gap-3'):
            glyph = {
                'description': 'file-text', 'checklist': 'list-checks', 'history': 'clock-3',
                'folder': 'folder', 'backup': 'shield-check', 'tune': 'settings',
                'calendar': 'calendar-clock',
            }.get(icon)
            if glyph:
                with ui.element('span').classes('flow-form-icon p-2'):
                    line_icon(glyph)
            else:
                ui.icon(icon, size='1.15rem').classes('flow-form-icon p-2').props('aria-hidden=true')
            ui.label(title).classes('text-lg font-semibold').props('role=heading aria-level=2')
    return section
