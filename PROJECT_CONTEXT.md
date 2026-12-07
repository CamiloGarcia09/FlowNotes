# FlowNotes — contexto del proyecto

## Objetivo

FlowNotes es una aplicación local y personal para organizar compromisos de ingeniería de datos. Al abrirla, la persona debe poder identificar qué está bloqueado, qué vence pronto y cuál es su próximo paso. Una iniciativa representa un objetivo grande que puede llegar sin fecha; sus actividades se organizan al ritmo de la persona. Las notas complementan el seguimiento y también pueden existir por separado.

[`FLOWNOTES_PRODUCT_SPEC.md`](FLOWNOTES_PRODUCT_SPEC.md) conserva la propuesta original. Este documento recoge las decisiones posteriores y distingue lo implementado de lo pendiente.

## Funcionalidades implementadas

- La **Vista general** muestra primero los bloqueos de iniciativas y actividades, después las entregas vencidas y próximas (desde hoy hasta siete días después), y luego las iniciativas activas por prioridad. El próximo paso es un enlace directo a **Trabajo** en la iniciativa. Las iniciativas sin fecha siguen visibles sin contar como próximas ni vencidas.
- Flujo de alta rápida: pulsar **Nueva iniciativa**, escribir un nombre y guardar. Abre el detalle con estado **Pendiente** y prioridad **Media**.
- **Trabajo** es la vista inicial de la iniciativa: próximo paso accionable y último avance en la parte superior, actividades pendientes debajo y completadas plegadas. Las acciones del checklist guardan al instante.
- **Editar iniciativa** abre un panel lateral para cambiar nombre, descripción, estado, prioridad, fechas y categorías. Al guardar correctamente se vuelve a **Trabajo** en la misma iniciativa; si hay un error, el formulario conserva los datos introducidos. Las fechas son opcionales; si ambas están presentes, la entrega no puede ser anterior al inicio. Se admiten varias categorías por iniciativa y se pueden reutilizar o filtrar desde el listado.
- Estados: **Pendiente**, **En progreso**, **En revisión**, **Bloqueada** y **Finalizada**. Finalizar quita la iniciativa de la Vista general. Se puede reabrir cambiando su estado; el archivo es una acción independiente.
- **Archivar** retira la iniciativa de las vistas habituales. La sección **Archivadas** permite consultarla y restaurarla sin alterar su estado ni otros datos.
- **Actividades:** checklist sin fechas individuales, progreso acumulado y contador de pendientes. Marca una actividad disponible con la estrella para elegir un **Próximo paso**. Si la completas o la bloqueas, queda sin seleccionar para que puedas elegir otro. Completar el checklist no finaliza la iniciativa.
- **Bloqueos:** se pueden registrar por actividad o por iniciativa de forma independiente. Se pide un motivo y se puede indicar una dependencia. Para desbloquear una iniciativa, cambia su estado; el motivo queda en la línea de tiempo. Si reabres una iniciativa con fecha vencida, puedes cambiarla o elegir conservarla: si no, queda sin fecha de entrega.
- **Avances:** pestaña dedicada a registrar y consultar avances manuales con fecha. Los bloqueos y desbloqueos anteriores aparecen en un historial plegable y conservan su orden cronológico.

## Arquitectura y ejecución

- Versiones objetivo: **Python 3.9.12** y **NiceGUI 3.6.1**. `requirements.txt` fija la versión de NiceGUI.
- `main.py` inicializa SQLite y arranca la interfaz local. `flownotes/views.py` contiene las páginas y `flownotes/tracking_views.py` contiene el checklist y la línea de tiempo. `flownotes/initiatives.py` contiene el modelo y las validaciones, y `flownotes/storage.py` gestiona la persistencia con `sqlite3`.
- La base `data/flownotes.sqlite3` se crea o amplía al arrancar, conservando las iniciativas existentes. El directorio `data/` y el entorno `.venv/` quedan fuera de Git.
- El diseño es minimalista premium: superficies claras, acento índigo para las acciones principales e indicadores de estado y prioridad con texto y color. La cabecera del detalle sigue el color del estado guardado. Las listas largas de actividades tienen desplazamiento propio en escritorio; en móvil se usa el desplazamiento de la página. La interfaz usa fuentes del sistema como alternativa local.

En PowerShell, desde la raíz, con un `python.exe` de la versión objetivo:

```powershell
python --version
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe main.py
```

Si `python --version` no devuelve `Python 3.9.12`, usar la ruta explícita a ese intérprete para crear `.venv`. Abrir `http://127.0.0.1:8080` en el navegador.

## Funcionalidades acordadas y pendientes de implementación

1. **Notas y búsqueda.** Notas con título, contenido Markdown y vista previa; pueden quedar sueltas o vincularse a varias iniciativas sin duplicarse. Archivar una iniciativa no archiva sus notas. El buscador general estará disponible desde cualquier pantalla y consultará iniciativas, actividades, avances y notas, agrupando los resultados por tipo.
2. **Copias de seguridad.** La persona elige una carpeta local desde Configuración. Generar una copia completa cada viernes, o al siguiente arranque si la app estaba cerrada. Conservar todas las copias, permitir crear una manual y restaurar una anterior. Verificar la restauración antes de usar datos reales.

## Límites de alcance

Sin cuentas, servicios remotos ni integración con notificaciones o tareas programadas de Windows. Los datos de trabajo no se sincronizan ni se versionan. OneNote queda como archivo histórico: no hay importación; las iniciativas activas se registran manualmente. El calendario mensual, los adjuntos y el modo oscuro quedan para una versión posterior.
