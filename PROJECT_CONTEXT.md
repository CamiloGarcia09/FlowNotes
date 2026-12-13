# FlowNotes — contexto del proyecto

## Objetivo

FlowNotes es una aplicación local y personal para organizar compromisos de ingeniería de datos. Al abrirla, la persona debe poder identificar qué está bloqueado, qué vence pronto y cuál es su próximo paso. Una iniciativa representa un objetivo grande que puede llegar sin fecha; sus actividades se organizan al ritmo de la persona. Las notas complementan el seguimiento y también pueden existir por separado.

[`FLOWNOTES_PRODUCT_SPEC.md`](FLOWNOTES_PRODUCT_SPEC.md) conserva la propuesta original. Este documento recoge las decisiones posteriores y distingue lo implementado de lo pendiente.

## Funcionalidades implementadas

- **Enfoque** es la pantalla inicial. **Retoma tu trabajo** propone la iniciativa disponible con trabajo más reciente; **Por hacer** reúne actividades sin completar ni bloquear y permite marcarlas desde ahí. **En espera** reúne los bloqueos. **Próximo compromiso** muestra la entrega más cercana o vencida, y **Captura rápida** guarda notas sueltas. **Última actividad** enlaza al último avance, cambio de actividad o nota guardada. El listado completo está en **Iniciativas**.
- Flujo de alta rápida: pulsar **Nueva iniciativa**, escribir un nombre y guardar. Abre el detalle con estado **Pendiente** y prioridad **Media**.
- **Trabajo** es la vista inicial de la iniciativa: una cabecera con estado y progreso, actividades a la izquierda y próximo paso, último avance y notas vinculadas a la derecha. En móvil se muestra primero el próximo paso. Las actividades completadas quedan plegadas y las acciones del checklist se guardan al instante.
- **Editar iniciativa** abre un panel lateral para cambiar nombre, descripción, estado, prioridad, fechas y categorías. Al guardar correctamente se vuelve a **Trabajo** en la misma iniciativa; si hay un error, el formulario conserva los datos introducidos. Las fechas son opcionales; si ambas están presentes, la entrega no puede ser anterior al inicio. Se admiten varias categorías por iniciativa y se pueden reutilizar o filtrar desde el listado.
- Estados: **Pendiente**, **En progreso**, **En revisión**, **Bloqueada** y **Finalizada**. Finalizar quita la iniciativa de la Vista general. Se puede reabrir cambiando su estado; el archivo es una acción independiente.
- **Iniciativas** tiene pestañas **Activas** y **Finalizadas**. La función de archivar se retiró; las iniciativas anteriormente archivadas vuelven a la pestaña que corresponda a su estado.
- **Actividades:** checklist sin fechas individuales, con una descripción opcional que se puede añadir al crear o editar una actividad. La descripción se muestra en el checklist y en **Próximo paso**, y aparece en la búsqueda general. El progreso es acumulado, con un contador de pendientes. Marca una actividad disponible con la estrella para elegir el próximo paso. Si la completas o la bloqueas, queda sin seleccionar para que puedas elegir otro. Completar el checklist no finaliza la iniciativa.
- **Bloqueos:** se pueden registrar por actividad o por iniciativa de forma independiente. Se pide un motivo y se puede indicar una dependencia. Para desbloquear una iniciativa, cambia su estado; el motivo queda en la línea de tiempo. Si reabres una iniciativa con fecha vencida, puedes cambiarla o elegir conservarla: si no, queda sin fecha de entrega.
- **Avances:** pestaña dedicada a registrar y consultar avances manuales con fecha. Al registrar un avance, se puede vincular a una actividad sin completar de la misma iniciativa o guardarlo como avance general. Si la actividad se completa después, el vínculo se conserva. Los bloqueos y desbloqueos anteriores aparecen en un historial plegable y conservan su orden cronológico.
- **Notas:** apuntes locales con título, contenido Markdown, barra de formato y vista previa. Se pueden pegar imágenes desde el portapapeles mientras se escribe. Se guardan dentro de SQLite con la nota y viajan en sus copias de seguridad. Al guardar se vuelve al listado de notas de origen. Una nota puede quedar suelta o vincularse a varias iniciativas sin duplicarse. Se consulta desde el listado general o desde **Notas vinculadas** en una iniciativa, incluso si esta está archivada.
- **Búsqueda general:** disponible desde la navegación. Busca en nombres y descripciones de iniciativas y actividades, textos de avances y títulos y contenidos de notas. Agrupa por tipo y abre directamente la coincidencia. La comparación ignora mayúsculas y acentos.
- **Sprints:** calendario para retrospectivas. Se configura una vez la fecha de inicio; cada sprint dura 15 días naturales consecutivos. Al seleccionar un día se ven las actividades del sprint por fecha de finalización, o por creación si no hay finalización. Las notas se agrupan por creación y no cambian de sprint al editarlas. Las notas anteriores toman su última fecha guardada como referencia inicial; las actividades antiguas sin una fecha conocida quedan sin asignar.
- **Copias de seguridad:** desde **Configuración** se elige una carpeta local existente, se crean copias manuales y se restauran copias anteriores. El programa hace una copia semanal los viernes; si estaba cerrado, al abrirse guarda la copia pendiente del viernes más reciente. Conserva todas las copias y, antes de restaurar, guarda una copia de los datos que se van a sustituir.

## Arquitectura y ejecución

- Versiones objetivo: **Python 3.9.12** y **NiceGUI 3.6.1**. `requirements.txt` fija NiceGUI y las dependencias del Markdown local y de la validación de imágenes.
- `main.py` inicializa SQLite y arranca la interfaz local. `flownotes/views.py` contiene las páginas y `flownotes/tracking_views.py` contiene el checklist y la línea de tiempo. `flownotes/initiatives.py` contiene el modelo y las validaciones, y `flownotes/storage.py` gestiona la persistencia con `sqlite3`.
- La base `data/flownotes.sqlite3` se crea o amplía al arrancar, conservando las iniciativas existentes. La carpeta de copias se guarda por separado en `data/backup_settings.sqlite3`, por lo que no cambia al restaurar. El directorio `data/`, las copias generadas y el entorno `.venv/` quedan fuera de Git.
- La interfaz usa superficies azul noche y turquesa glaciar para las acciones principales. Las prioridades mantienen sus propios colores: azul para Baja, violeta para Media y ámbar para Alta. Geist, JetBrains Mono, los iconos Lucide y el paquete de animaciones se sirven localmente. La barra lateral muestra solo iconos en escritorio y se abre con un botón en móvil.
- El paquete de animaciones integra componentes de Motion Primitives, React Bits y Magic UI. Se reconstruye con `npm ci` y `npm run build` desde `frontend/`; la aplicación usa el paquete compilado y no necesita Node para arrancar.

En PowerShell, desde la raíz, con un `python.exe` de la versión objetivo:

```powershell
python --version
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe main.py
```

Si `python --version` no devuelve `Python 3.9.12`, usar la ruta explícita a ese intérprete para crear `.venv`. Abrir `http://127.0.0.1:8080` en el navegador.

## Límites de alcance

Sin cuentas, servicios remotos ni integración con notificaciones o tareas programadas de Windows. Los datos de trabajo no se sincronizan ni se versionan. OneNote queda como archivo histórico: no hay importación; las iniciativas activas se registran manualmente. La planificación general de entregas en el calendario y los adjuntos de archivos quedan para una versión posterior.
