# FlowNotes — visión y especificación del producto

> Propuesta inicial de alcance funcional y visual para desarrollar el proyecto con OpenCode. Las decisiones propuestas están pendientes de validación.

## 1. Objetivo

Centralizar la gestión personal del trabajo de ingeniería de datos mediante una aplicación local que permita gestionar iniciativas asignadas, controlar fechas de entrega, registrar avances y actividades, identificar pendientes y bloqueos, consultar el historial y organizar notas técnicas.

Al abrir FlowNotes, el usuario debe saber inmediatamente qué tiene pendiente, en qué está trabajando y qué debe priorizar.

El producto no se limita a un editor de notas: su núcleo es el seguimiento de iniciativas laborales.

## 2. Estado actual

- Nombre: FlowNotes.
- Lenguaje: Python.
- Interfaz: NiceGUI 3.6.1.
- Estética acordada: minimalista premium.
- Prototipo en main.py con formulario de nombre de nota y notificación de demostración.
- Ejecución local en 127.0.0.1:8080.
- Sin persistencia, navegación, módulos separados ni pruebas implementadas.
- Fuente del estado técnico: PROJECT_CONTEXT.md.

## 3. Módulos propuestos

| Módulo | Funcionalidades |
|---|---|
| Dashboard | Resumen de iniciativas activas, próximas entregas, pendientes, bloqueos y progreso. |
| Iniciativas | Crear, consultar, editar y organizar iniciativas; asignar prioridad, estado, fechas y actividades. |
| Actividades | Checklist de tareas por iniciativa, seguimiento de cumplimiento y próximos pasos. |
| Notas | Crear y editar notas técnicas, reuniones, ideas, fragmentos de código y aprendizajes; vincularlas opcionalmente con iniciativas. |
| Calendario | Visualizar entregas, hitos y actividades programadas. |
| Historial | Registro cronológico de avances, cambios de estado y actividades completadas. |

## 4. Estructura de una iniciativa

| Campo | Descripción |
|---|---|
| Nombre | Identificación de la iniciativa. |
| Descripción | Objetivo, contexto y alcance. |
| Categoría | Área o tipo de trabajo. |
| Estado | Pendiente, en progreso, en revisión, bloqueada o finalizada. |
| Prioridad | Baja, media o alta. |
| Fecha de inicio | Inicio del trabajo. |
| Fecha de entrega | Fecha límite. |
| Actividades | Tareas necesarias para completar la iniciativa. |
| Avances | Entradas cronológicas con fecha y descripción. |
| Bloqueos | Impedimentos identificados y su contexto. |
| Notas vinculadas | Documentación relacionada. |
| Progreso | Porcentaje de actividades completadas. |

### Ejemplo ilustrativo

**Optimización de pipeline ETL**

- Estado: en progreso.
- Prioridad: alta.
- Inicio: 1 de diciembre de 2026.
- Entrega: 11 de diciembre de 2026.
- Progreso: 75 %.

Actividades:

- [x] Analizar pipeline actual.
- [x] Identificar cuellos de botella.
- [x] Implementar optimizaciones.
- [ ] Ejecutar pruebas y documentar.

Últimos avances:

- 7 de diciembre: implementación de optimizaciones.
- 4 de diciembre: identificación de cuellos de botella.
- 1 de diciembre: inicio de la iniciativa.

Notas vinculadas:

- Análisis del pipeline actual.
- Resultados de pruebas de rendimiento.

### Regla inicial de progreso propuesta

Progreso = actividades completadas / total de actividades × 100.

Si todas las tareas no tienen el mismo peso, este indicador refleja cumplimiento de actividades, no necesariamente esfuerzo ejecutado. Si no existen actividades, mostrar «Sin actividades» en lugar de calcular una división entre cero.

## 5. Diseño visual

### Dashboard

- Navegación: Vista general, Iniciativas, Notas y Calendario.
- Encabezado de bienvenida.
- Indicadores compactos de iniciativas activas, próximas entregas y finalizadas.
- Listado de iniciativas con nombre, categoría, estado, progreso y fecha de entrega.
- Acción principal: Nueva iniciativa.
- Acceso rápido a búsqueda y configuración.

### Detalle de iniciativa

- Nombre y descripción.
- Badges de estado y prioridad.
- Fechas de inicio y entrega.
- Barra de progreso.
- Checklist de actividades.
- Línea de tiempo de avances.
- Notas vinculadas.

### Identidad visual

| Elemento | Color |
|---|---|
| Principal | #18181B |
| Fondo | #FAFAFA |
| Tarjetas | #FFFFFF |
| Texto secundario | #71717A |
| Bordes | #E4E4E7 |

Colores semánticos: gris para pendiente, azul para en progreso, violeta para en revisión, verde para finalizada y rojo para bloqueada; ámbar para alertas de prioridad.

- Tipografía Inter o equivalente.
- Iconografía de estilo Lucide con recursos locales compatibles.
- Bordes sutiles, esquinas redondeadas y espaciado amplio.
- Animaciones discretas.
- Modo claro y oscuro.
- Evitar una apariencia corporativa recargada.
- Inspiración conceptual: Linear (organización), Notion (documentación) y Things 3 (simplicidad), sin replicar sus interfaces.

## 6. Arquitectura propuesta

| Componente | Tecnología |
|---|---|
| Lenguaje | Python |
| Interfaz | NiceGUI 3.6.1 |
| Estilos | Clases utilitarias y CSS personalizado |
| Persistencia | SQLite |
| Acceso a datos | sqlite3 |
| Validaciones | Python |
| Pruebas | Pytest, sujeto a disponibilidad |
| Ejecución | Localhost |
| Versionamiento | Git |

```mermaid
flowchart TD
    A[Interfaz NiceGUI] --> B[Lógica de negocio]
    B --> C[Acceso a datos]
    C --> D[(SQLite)]
```

Mantener responsabilidades separadas entre interfaz, lógica de negocio y persistencia. Evitar introducir Django, React, un servidor independiente de base de datos o una API REST sin una necesidad funcional concreta.

## 7. Restricciones

- Compatibilidad con NiceGUI 3.6.1.
- Priorizar dependencias disponibles y permitidas en el entorno laboral.
- Mantener la aplicación local y sin servicios externos por defecto.
- Respetar las políticas internas de seguridad de información de Bancolombia.
- No almacenar credenciales, secretos ni información restringida sin autorización.
- No publicar ni sincronizar información laboral con servicios externos sin autorización.
- Establecer versiones reproducibles de dependencias.
- Mantener la aplicación sencilla, modular y mantenible.

## 8. Roadmap

| Fase | Entregable |
|---|---|
| 01 | Arquitectura base y diseño general. |
| 02 | Gestión de iniciativas y persistencia. |
| 03 | Actividades y seguimiento de avances. |
| 04 | Dashboard de productividad. |
| 05 | Notas independientes y vinculadas. |
| 06 | Calendario e historial. |
| 07 | Búsqueda, filtros y personalización. |
| 08 | Pruebas y optimización. |

## 9. Decisiones pendientes

- Validar los campos mínimos de una iniciativa.
- Precisar cómo se realiza actualmente el seguimiento laboral.
- Definir estados, prioridades y reglas de transición.
- Validar el cálculo de progreso.
- Definir campos y operaciones de notas.
- Determinar reglas de fechas, alertas y bloqueos.
- Confirmar tecnologías permitidas y alcance de la primera versión.
- Definir la versión de Python compatible y las dependencias disponibles.

## 10. Método de trabajo

ChatGPT se utiliza para definir funcionalidades, requisitos, experiencia de usuario y decisiones de arquitectura. OpenCode se utiliza para implementar las decisiones en el repositorio, mantener pruebas y actualizar el contexto técnico.

Este documento complementa PROJECT_CONTEXT.md; no afirma que las funcionalidades propuestas ya estén implementadas.
