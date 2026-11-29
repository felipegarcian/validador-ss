# Disparadores automáticos con Power Automate

Objetivo: que la parte de Office 365 se monte en una tarde, sin registrar aplicaciones ni
dar permisos de Graph al motor. Power Automate, que viene con Office 365 en los planes
empresariales, mueve los correos y los archivos; el motor solo lee y escribe una carpeta.

> PREGUNTAR a TI: que el plan de Office 365 incluya Power Automate con los conectores
> estándar de Outlook, SharePoint y Aprobaciones, y quién crea el buzón compartido. Todos los
> requisitos están en [STACK_MINIMO.md](STACK_MINIMO.md).

## Lo que crea TI (complejidad baja)

1. **Buzón compartido** `seguridadsocial@<dominio>`, con acceso para la analista. A partir de
   ese mes los prestadores envían ahí.
2. **Biblioteca de SharePoint** «Seguridad Social» con las carpetas `01_Entrada`,
   `02_Procesados`, `03_Por_revisar`, `Correos/pendientes`, `Correos/enviados`,
   `Correos/rechazados`, `Correos/aprobaciones`, `Salidas` y `Auditoria`. El motor las crea solo si
   no existen. `Auditoria` necesita permisos propios ([AUDITORIA.md](AUDITORIA.md#permisos-y-conservación)).
3. **Sincronizar** esa biblioteca con OneDrive en el equipo donde corre el motor.

## Flujo 1 · Recibir planillas

| Paso | Acción de Power Automate | Configuración |
|---|---|---|
| Disparador | *Cuando llega un correo nuevo a un buzón compartido (V2)* | Buzón: el compartido · Incluir adjuntos: Sí · Filtro de asunto: `Seguridad Social` |
| 1 | *Aplicar a cada uno* sobre los adjuntos | Condición: el nombre termina en `.pdf` |
| 2 | *Crear archivo* (SharePoint) | Carpeta `01_Entrada` · Nombre: `@{formatDateTime(triggerOutputs()?['body/receivedDateTime'],'yyyyMMdd-HHmmss')}-@{items('Aplicar_a_cada_uno')?['id']}.pdf` · Contenido: el del adjunto |
| 3 | *Crear archivo* (SharePoint) | Mismo nombre con `.json` · Contenido: `{"remitente": "@{triggerOutputs()?['body/from']}", "recibido": "@{triggerOutputs()?['body/receivedDateTime']}", "asunto": "@{triggerOutputs()?['body/subject']}"}` |
| 4 | *Mover correo (V2)* | A la carpeta «Procesados» del buzón compartido |

Si el remitente llega como correo y no como nombre, el motor lo cruza con el directorio de
prestadores.

## Flujo 2 · Aprobar y enviar correos

| Paso | Acción | Configuración |
|---|---|---|
| Disparador | *Cuando se crea un archivo* (SharePoint) | Carpeta `Correos/pendientes` |
| 1 | *Obtener contenido del archivo* y *Analizar JSON* | Claves: `para`, `asunto`, `cuerpo`, `causal` |
| 2 | *Iniciar y esperar una aprobación* | Tipo: Aprobar o rechazar, el primero en responder · Asignado a: la analista · Detalles: el cuerpo del correo. Llega a Teams y Outlook. |
| 3 | *Condición*: la respuesta es «Aprobar» | Los pasos siguientes van en cada rama |
| 4 | En las dos ramas: *Redactar* y *Crear archivo* (SharePoint) | Guarda quién decidió en `Correos/aprobaciones`, **con el mismo nombre del borrador** (formato abajo). Si falla, el flujo se detiene y no envía |
| 5 | Solo si se aprobó: *Enviar un correo desde un buzón compartido (V2)* | Desde: el compartido · Para, Asunto y Cuerpo del JSON. Si falla, no se mueve el borrador |
| 6 | *Mover archivo* | A `Correos/enviados` si se aprobó o a `Correos/rechazados` si se rechazó |

Así ningún correo sale sin aprobación y no hay que construir un tablero para aprobar.

En *Redactar*, usa este formato y reemplaza los textos entre `< >` con el contenido dinámico de la
aprobación. No armes el JSON uniendo textos: un comentario con comillas lo dañaría. `decision` es
un texto fijo en cada rama: `Aprobado` o `Rechazado`.

```json
{
  "decision": "Aprobado",
  "responsable": "<nombre y correo de quien respondió>",
  "fecha": "<fecha de la respuesta>",
  "comentarios": "<comentarios>"
}
```

Si el diseñador agrega un *Aplicar a cada uno* para las respuestas, deja dentro solo los pasos que
crean el archivo. El envío va después, una sola vez. Sin este archivo, el control de aprobaciones
del [registro de auditoría](AUDITORIA.md) queda en REVISAR.

## Flujo 3 · Avisos de salud (opcional, recomendado)

- Disparador: *Periódico*, cada día a las 7:00.
- Leer `salud.json`. Publicar en un canal de Teams: procesadas, por revisar, leídas por IA,
  habilitados, sin asignar, en espera, cierre, errores y `auditoria.estado`.
- Si `cierre` empieza por «aplazado», publicar el motivo: los correos 7.4 esperan a que se resuelva.
- Si hay un error A-01 o A-02, avisar de inmediato a TI y al responsable del control
  ([qué hacer](AUDITORIA.md#cómo-comprobar-que-nada-cambió)).
- Si la hora de `ejecucion` tiene más de 2 horas, publicar **«El motor no ha corrido»**.

## Flujo 4 · Publicar el tablero (siguiente paso)

El motor deja en cada ejecución `Salidas/tablero_AAAA-MM.json`. Un cuarto flujo lo pasa a las
listas «Casos SS» e «Indicadores SS» para la página del tablero. Pasos y permisos en
[TABLERO.md](TABLERO.md), Fase 2, paso 11.

El motor también deja `Salidas/visor_AAAA-MM.html`, el tablero local. Se abre desde la carpeta
sincronizada. Trae datos personales y honorarios, y sus pestañas no son permisos: limita el
acceso a `Salidas/` a `SS-GestionHumana` y `SS-Administrador`. Contabilidad recibe lo suyo aparte.

## Registro de auditoría

En cada ejecución, el motor actualiza `Auditoria/AAAA-MM/`: guarda los archivos, anota los cambios
y pone al día el Excel de consulta. Cuando el mes cierra, sella una copia con el acta. No necesita
otro flujo. Uso, permisos y límites en [AUDITORIA.md](AUDITORIA.md).

## El motor

En el equipo con la biblioteca sincronizada, una tarea programada de Windows cada 10
minutos:

```
python -m validador.adaptadores.carpeta_o365 "C:\Users\<usuario>\<empresa>\Seguridad Social" --periodo 2026-10
```

Cada ejecución es idempotente: reconstruye el mes desde lo recibido, así que si una falla
la siguiente deja todo bien. El periodo se cambia al abrir el mes; más adelante se calcula
solo desde la Base. El remitente se busca primero por su dirección en la columna CORREO de la
Base y después por su nombre.

### A qué mes pertenece cada entrega

La misma carpeta sirve para todos los meses. El motor usa el periodo de la planilla y la fecha
en que llegó, en hora de Colombia aunque el Flujo 1 la mande en UTC. Lo que llega en noviembre
corresponde a octubre. Aplica la primera regla que se cumpla:

| Entrega | A qué mes va |
|---|---|
| La planilla es del periodo que se procesa | A ese mes, sin importar cuándo llegó |
| La planilla es del periodo que tocaba cuando llegó | Solo a ese mes; no genera un 7.1 en otro |
| Es de otro periodo o no se puede leer, y ya se procesó | Al mes en que se procesó por primera vez (`periodo_proceso` en su `.json`); sin ese dato, al que tocaba cuando llegó |
| Es de otro periodo o no se puede leer, y es nueva | Al mes en proceso; si por su fecha es de uno posterior, espera en `01_Entrada` |

Una planilla de otro periodo sigue generando su 7.1, pero no anula una ya validada. Por eso, una
planilla anticipada no quita el OK de este mes y cuenta para el siguiente.

`en_espera` en `salud.json` indica cuántas entregas esperan a que se procese su mes, por ejemplo
`{"2026-11": 2}`. No frenan el cierre. Qué hacer:

- **Si es un mes posterior:** dejar la Base de ese mes como la más reciente y cambiar `--periodo`.
- **Si es un mes anterior:** pausar la tarea, dejar la Base de ese mes como la más reciente,
  ejecutar una vez con ese `--periodo`, y después restaurar la Base actual y reactivar la tarea.
  **No se debe procesar un mes con la Base de otro:** las cifras, los estados y los borradores
  saldrían mal.

**Caso para revisar:** si en diciembre llega una planilla o un ajuste de octubre, en noviembre
queda como OTRO PERIODO con un borrador 7.1, a menos que la persona ya esté habilitada. Antes
de aprobarlo, revisa si está completando octubre. Para que cuente allí, vuelve a procesar
octubre como se explica arriba.

### Cierre del mes

Desde el día siguiente a la fecha límite (hora de Colombia), quien sigue en ESPERADO pasa a
NO ENVIÓ y su borrador 7.4 queda en `Correos/pendientes`. Como los demás, sale solo si la
analista lo aprueba. Si la planilla llega después, se valida y cambia el estado.

`salud.json` indica en `cierre` si el mes está `abierto`, `cerrado` o `aplazado`. Mientras esté
aplazado, esa ejecución no marca NO ENVIÓ ni crea borradores 7.4:

| Motivo del aplazamiento | Qué hacer |
|---|---|
| La Base es de otro mes (según el encabezado «BASE RTTE OCTUBRE 2026») | Corregir `--periodo` o dejar la Base correcta como la más reciente. Si el encabezado no trae mes y año, no se puede comprobar y el cierre continúa |
| Hay errores por resolver | Revisar `errores` en `salud.json` |
| Hay archivos sin procesar en `01_Entrada` que no están en espera de otro mes | Esperar la sincronización; si sigue, completar el PDF o el `.json` que falta |
| En `02_Procesados` falta el archivo o el `.json` de una entrega | Recuperarlo desde SharePoint |

Quien envió algo que no se pudo validar queda en REVISIÓN MANUAL, no en NO ENVIÓ, si se sabe
quién es. **Antes de aprobar los 7.4:**

1. Si `sin_asignar` es mayor que 0, buscar de quién son esas entregas: su dueño puede aparecer en
   NO ENVIÓ. Ese número también incluye planillas de personas que no están en la Base.
2. Confirmar en el tablero que la persona sigue en NO ENVIÓ. Si su planilla llegó después de
   crear el borrador, la aprobación de Teams no se retira sola: hay que rechazarla.
3. La primera vez que corra con un mes vencido, pueden llegar muchas aprobaciones juntas: una
   por cada persona que no envió.

Cuando la empresa quiera quitar el equipo de en medio, el mismo motor se puede llevar a Azure
Functions o a la API de Graph (docs/INSTALACION.md). Los flujos 2 y 3 no cambian.
