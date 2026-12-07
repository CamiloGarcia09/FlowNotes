from nicegui import ui


def badge(text: str, tone: str) -> None:
    ui.label(text).classes('flow-pill').props(f'data-tone={tone}')


def panel_section(title: str, icon: str) -> ui.column:
    with ui.column().classes('flow-panel flow-form-section w-full gap-4') as section:
        with ui.row().classes('items-center gap-3'):
            ui.icon(icon, size='1.15rem').classes('flow-form-icon p-2').props('aria-hidden=true')
            ui.label(title).classes('text-lg font-semibold').props('role=heading aria-level=2')
    return section
