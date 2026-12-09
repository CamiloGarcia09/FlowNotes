import logging
import sqlite3
from typing import Callable

from nicegui import app, run, ui

from .backups import BackupCopy, BackupManager
from .components import badge, heading, layout, panel_section
from .storage import InitiativeRepository

logger = logging.getLogger(__name__)


def _show_error(error: Exception, message: str) -> None:
    if isinstance(error, ValueError):
        ui.notify(str(error), type='warning')
    else:
        logger.exception(message)
        ui.notify(message, type='negative')


def _confirm_restore(backup: BackupCopy, backups: BackupManager, refreshed: Callable[[], None]) -> None:
    restoring = False
    with ui.dialog().props('persistent') as dialog, ui.card().classes('flow-form-section w-full max-w-md gap-4'):
        dialog.on('hide', dialog.delete)
        ui.label('Restaurar copia').classes('text-lg font-semibold')
        ui.label(backup.name).classes('font-medium flow-wrap')
        ui.label(
            'Esta copia sustituirá los datos actuales. Antes de restaurarla, '
            'FlowNotes guardará una copia de lo que tienes ahora.'
        ).classes('flow-muted')

        async def restore() -> None:
            nonlocal restoring
            if restoring:
                return
            restoring = True
            confirm.disable()
            cancel.disable()
            try:
                await run.io_bound(backups.restore, backup.name)
            except (OSError, ValueError, sqlite3.Error) as error:
                _show_error(error, 'No se pudo restaurar la copia.')
                confirm.enable()
                cancel.enable()
                restoring = False
                return
            dialog.close()
            refreshed()
            ui.notify('Copia restaurada. Se guardó una copia de los datos anteriores.', type='positive')

        with ui.row().classes('w-full justify-end'):
            cancel = ui.button('Cancelar', on_click=dialog.close).props('flat')
            confirm = ui.button('Restaurar copia', color='negative', on_click=restore).props('unelevated')
    dialog.open()


def register_backup_page(backups: BackupManager, repository: InitiativeRepository) -> None:
    backups.initialize()

    async def scheduled_backup() -> None:
        try:
            await run.io_bound(backups.run_weekly)
        except (OSError, ValueError, sqlite3.Error) as error:
            logger.warning('No se pudo crear la copia semanal de FlowNotes: %s', error)

    app.timer(60, scheduled_backup, immediate=True)

    @ui.page('/configuracion')
    def configuration() -> None:
        folder = backups.folder()
        with layout('Configuración', repository):
            heading('Configuración', 'Administra las copias de seguridad de tu trabajo.')
            with panel_section('Carpeta de copias', 'folder'):
                path = ui.input('Ruta de la carpeta local', value=str(folder) if folder else '').props(
                    'outlined stack-label'
                ).classes('w-full')
                ui.label('Pega la ruta completa de una carpeta que ya exista.').classes('flow-muted text-sm')
                ui.label(
                    'FlowNotes crea una copia cada viernes. Si está cerrado, hace la copia pendiente '
                    'la próxima vez que lo abras. Las copias se conservan.'
                ).classes('flow-muted text-sm')

                async def save_folder() -> None:
                    save_button.disable()
                    try:
                        updated = await run.io_bound(backups.configure_folder, path.value)
                    except (OSError, ValueError, sqlite3.Error) as error:
                        _show_error(error, 'No se pudo guardar la carpeta.')
                        return
                    finally:
                        save_button.enable()
                    path.set_value(str(updated))
                    await scheduled_backup()
                    copies.refresh()
                    ui.notify('Carpeta guardada.', type='positive')

                save_button = ui.button('Guardar carpeta', on_click=save_folder).props('unelevated')

            dialogs = ui.element('div').classes('contents')

            def show_restore(backup: BackupCopy) -> None:
                with dialogs:
                    _confirm_restore(backup, backups, copies.refresh)

            @ui.refreshable
            def copies() -> None:
                with panel_section('Copias disponibles', 'backup'):
                    async def create_manual() -> None:
                        manual_button.disable()
                        try:
                            await run.io_bound(backups.create_manual)
                        except (OSError, ValueError, sqlite3.Error) as error:
                            _show_error(error, 'No se pudo crear la copia manual.')
                            manual_button.enable()
                            return
                        copies.refresh()
                        ui.notify('Copia manual creada.', type='positive')

                    manual_button = ui.button(
                        'Crear copia manual', icon='save', on_click=create_manual,
                    ).props('unelevated')
                    if backups.folder() is None:
                        manual_button.disable()
                        ui.label('Configura la carpeta para comenzar.').classes('flow-muted text-sm')
                        return
                    try:
                        available = backups.list_copies()
                    except ValueError as error:
                        manual_button.disable()
                        ui.label(str(error)).classes('flow-danger text-sm')
                        return
                    except OSError:
                        manual_button.disable()
                        ui.label('No se pudo leer la carpeta de copias.').classes('flow-danger text-sm')
                        return
                    if not available:
                        ui.label('Todavía no hay copias en esta carpeta.').classes('flow-muted text-sm')
                        return
                    with ui.column().classes('flow-panel flow-divide w-full gap-0'):
                        for backup in available:
                            with ui.row().classes('w-full items-center justify-between gap-3 px-4 py-3'):
                                with ui.column().classes('min-w-0 gap-1'):
                                    with ui.row().classes('items-center gap-2'):
                                        badge(backup.kind, 'violet' if backup.kind == 'Semanal' else 'neutral')
                                        ui.label(f'{backup.created_at:%d/%m/%Y a las %H:%M}').classes('flow-muted text-sm')
                                    ui.label(backup.name).classes('flow-wrap text-sm')
                                ui.button(
                                    'Restaurar', icon='restore', color='primary',
                                    on_click=lambda _, current=backup: show_restore(current),
                                ).props('flat')

            copies()
