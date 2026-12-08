from nicegui import ui


def layout(section: str) -> ui.column:
    with ui.element('header').classes('flow-header w-full'):
        with ui.row().classes('flow-width min-h-16 items-center gap-x-6 gap-y-1 py-2'):
            ui.link('FlowNotes', '/').classes('flow-link text-lg font-semibold')
            with ui.element('nav').props('aria-label="Navegación principal"').classes('flex flex-wrap gap-1'):
                for name, target in (
                    ('Vista general', '/'), ('Iniciativas', '/iniciativas'), ('Notas', '/notas'), ('Buscar', '/buscar'),
                    ('Configuración', '/configuracion'),
                ):
                    link = ui.link(name, target).classes('flow-link flow-nav text-sm')
                    if name == section:
                        link.props('aria-current=page')
    with ui.element('main').classes('flow-width py-8'):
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


def panel_section(title: str, icon: str) -> ui.column:
    with ui.column().classes('flow-panel flow-form-section w-full gap-4') as section:
        with ui.row().classes('items-center gap-3'):
            ui.icon(icon, size='1.15rem').classes('flow-form-icon p-2').props('aria-hidden=true')
            ui.label(title).classes('text-lg font-semibold').props('role=heading aria-level=2')
    return section
