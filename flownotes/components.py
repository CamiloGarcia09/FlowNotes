from pathlib import Path

from nicegui import ui

from .initiatives import Priority


LOGO_PATH = Path(__file__).resolve().parents[1] / 'images' / 'Icono_Banco.png'
LOGO_URL = '/flownotes-sidebar-icon.png'

PRIORITY_TONES = {
    Priority.LOW.value: 'blue',
    Priority.MEDIUM.value: 'violet',
    Priority.HIGH.value: 'amber',
}


def line_icon(name: str) -> None:
    ui.html(
        f'<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" '
        f'stroke-linecap="round" stroke-linejoin="round"><use href="/flownotes-assets/lucide.svg#{name}"/></svg>',
        sanitize=False,
    ).classes('flow-icon').props('aria-hidden=true')


def layout(section: str) -> ui.column:
    ui.dark_mode(True)
    with ui.element('button').classes('flow-toggle-mobile flow-icon-button').props(
        'type=button aria-label="Mostrar navegación" aria-controls=flow-sidebar aria-expanded=false'
    ) as mobile_toggle:
        line_icon('panel-left')
    mobile_toggle.on('click', js_handler='event => window.flowToggleSidebar(event.currentTarget)')

    with ui.element('div').classes('flow-shell'):
        with ui.element('aside').props('id=flow-sidebar').classes('flow-sidebar'):
            with ui.link(target='/iniciativas').classes('flow-sidebar-brand').props(
                'aria-label="FlowNotes: inicio" title="FlowNotes"'
            ):
                ui.element('img').props(f'src="{LOGO_URL}" alt="" width=34 height=34').classes('flow-sidebar-logo')
                ui.label('FlowNotes').classes('flow-sidebar-label')
            with ui.element('nav').props('aria-label="Navegación principal"').classes('flow-sidebar-nav'):
                for name, target, glyph in (
                    ('Iniciativas', '/iniciativas', 'folder'),
                    ('Notas', '/notas', 'notebook-pen'),
                    ('Sprints', '/sprints', 'calendar-clock'),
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
        ui.element('button').classes('flow-nav-overlay').props(
            'type=button aria-label="Cerrar navegación"'
        ).on('click', js_handler='() => window.flowCloseMobileSidebar()')
        with ui.element('main').classes('flow-width'):
            content = ui.column().classes('w-full gap-6')
            with ui.element('footer').classes('flow-design-credit'):
                ui.label('Designed for FlowDev')
    return content


def heading(title: str, description: str) -> ui.row:
    with ui.row().classes('flow-page-banner flow-page-heading') as row:
        with ui.column().classes('min-w-0 gap-2'):
            ui.label(title).classes('flow-display-title flow-wrap').props('role=heading aria-level=1')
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
        with ui.row().classes('flow-section-heading w-full items-center gap-3'):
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
