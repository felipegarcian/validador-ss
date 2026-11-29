# Disparadores automáticos con Power Automate

Esta guía es solo para el [stack compatible](STACK_MINIMO.md). Otras plataformas no están incluidas.

Objetivo: usar Office 365 sin registrar aplicaciones ni dar permisos de Graph al motor.
Power Automate, que viene con Office 365 en los planes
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
   no existen. El [Flujo 1](#flujo-1--recibir-planillas) también necesitará `Bandeja`,
   `Bandeja/Confirmadas` y `Bandeja/Movidas`, sin acceso para auditoría; todavía no las crea el
   motor. `Auditoria` necesita permisos propios ([AUDITORIA.md](AUDITORIA.md#permisos-y-conservación)).
3. **Sincronizar** esa biblioteca con OneDrive en el equipo donde corre el motor.

## Flujo 1 · Recibir planillas

> **Todavía no se puede activar.** Desarrolla el diseño aprobado; TI debe revisar y probar los detalles.
> Falta que el motor lea el manifiesto y escriba la confirmación. Hasta entonces, no lo conectes a un buzón real. Para pruebas
> con datos ficticios, usa el [formato que el motor lee hoy](#lo-que-el-motor-lee-hoy).

Reglas del diseño:

- **Se registra todo:** cualquier formato o asunto, y también los correos sin adjuntos.
- **El correo no se mueve hasta que el motor confirme** que guardó y verificó los originales. Lo que
  siga en la Bandeja de entrada está pendiente.
- **Los nombres recibidos solo se guardan como dato.** No se usan en rutas ni para saber de quién es
  el archivo.

Son tres flujos: 1A recibe, 1B mueve lo confirmado y 1C avisa de lo que falta.

### 1A · Guardar el correo y su manifiesto

| Paso | Acción de Power Automate | Configuración |
|---|---|---|
| Disparador | *Cuando llega un correo nuevo a un buzón compartido (V2)* | Buzón exclusivo · Carpeta: Bandeja de entrada · **Sin filtro de asunto** · Solo con adjuntos: **No** · Incluir adjuntos: **No** [1] |
| 1 | *Redactar* | Crea un ID nuevo, `ENT-@{guid()}`. La carpeta será `Bandeja/<ID>/` |
| 2 | *Obtener correo electrónico (V2)* | Buzón: el compartido · Incluir adjuntos: No. TI debe probar que entrega la lista de adjuntos sin su contenido |
| 3 | *Aplicar a cada uno* sobre **todos** los adjuntos, de a uno | Sin filtrar por extensión, tamaño ni si está incrustado |
| 4 | Dentro del paso 3: *Obtener datos adjuntos (V2)* y *Crear archivo* (SharePoint) | Buzón: el compartido · Nombre fijo: `adjunto-001.bin`, `adjunto-002.bin`… · Contenido sin cambios |
| 5 | *Crear archivo* (SharePoint), **siempre de último** | `Bandeja/<ID>/manifiesto.json` (formato abajo) |

**Si falla un adjunto, el flujo no crea el manifiesto, no mueve el correo y avisa.** El siguiente
intento usa una carpeta nueva, sin reemplazar la anterior. El motor debe reconocer las repeticiones
por `internet_message_id`, el ID del adjunto y la huella del archivo. Una carpeta sin manifiesto no
se procesa, pero tampoco se borra.

Arma el manifiesto con *Redactar*, como en el Flujo 2, y no uniendo textos: un asunto con comillas
lo dañaría. Ejemplo ficticio:

```json
{
  "formato": 1,
  "entrega": "ENT-00000000-0000-0000-0000-000000000001",
  "message_id": "<ID del correo en Outlook>",
  "internet_message_id": "<prueba-001@ejemplo.com>",
  "remitente": "prestador01@ejemplo.com",
  "asunto": "Documentos",
  "recibido": "2026-11-04T14:00:00Z",
  "tiene_adjuntos": true,
  "adjuntos": [
    {
      "archivo": "adjunto-001.bin",
      "attachment_id": "<ID del adjunto>",
      "nombre_original": "planilla (3) FINAL.pdf",
      "tipo_declarado": "application/pdf",
      "bytes_outlook": 48213,
      "bytes_guardados": 48213,
      "incrustado": false
    }
  ]
}
```

- `bytes_guardados` es el tamaño del archivo creado, según SharePoint. El motor espera hasta tener
  **todos** los archivos con ese tamaño. `bytes_outlook` solo se guarda como dato: TI debe probar si
  los dos coinciden. El tipo real y la huella SHA-256 los calcula el motor.
- Las imágenes incrustadas también se guardan: una foto pegada en el correo puede ser la planilla.
- Si `adjuntos` está vacío, el correo va a revisión. Si además `tiene_adjuntos` es `true`, **la entrega
  está incompleta** y no se confirma hasta que una persona la revise. Defender puede activar el flujo
  dos veces, la primera sin adjuntos [1]; si el segundo intento trae los archivos, completa la entrega.
- El cuerpo no se copia en el manifiesto. Como puede traer enlaces o la clave del PDF, se revisa en
  el buzón, con acceso restringido. Los enlaces no se abren automáticamente.
- Guardar el correo completo (`.eml`) es opcional. Existe *Exportar correo electrónico (V2)*, pero
  también guarda el cuerpo: la empresa debe aprobar su uso, los accesos y la retención.

### 1B · Mover solo lo confirmado

El motor calcula las huellas, guarda los originales, comprueba las copias y registra la recepción.
Después escribe `Bandeja/Confirmadas/<ID>.json` con el mismo `entrega`, `message_id` e
`internet_message_id`, los `REC-…` que creó, las huellas y la hora.

| Paso | Acción | Configuración |
|---|---|---|
| Disparador | *Periódico*, cada 15 minutos, una ejecución a la vez | **No uses «Cuando se crea un archivo»:** Microsoft advierte que un archivo sincronizado con OneDrive puede no activar el flujo [2] |
| 1 | Leer cada confirmación y su manifiesto | Los tres ID deben coincidir. Si no coinciden, avisar y no mover nada |
| 2 | *Obtener correo electrónico (V2)* | Si el correo no aparece, avisar. No buscarlo por asunto ni por remitente |
| 3 | *Mover correo (V2)* | Buzón: el compartido · Carpeta: «Procesados» |
| 4 | Guardar el resultado en un archivo nuevo, `Bandeja/Movidas/<ID>.json` | Las ejecuciones siguientes omiten las confirmaciones que ya lo tienen. Si el correo se movió, pero este archivo no se creó, una persona compara los ID antes de resolverlo |

«Procesados» significa **recibido y guardado**, no identificado ni validado. Un caso en revisión
también se mueve cuando sus originales están a salvo. Nadie debe mover correos a mano: si hay que
hacerlo, se anota.

### 1C · Encontrar lo que falta

**1A puede no activarse** con correos de más de 50 MB (o menos, según el límite de Exchange),
protegidos o dañados. En casos raros, también puede perder otros cuando llegan muchos a la vez [1].
Por eso se necesita este control:

| Paso | Acción | Configuración |
|---|---|---|
| Disparador | *Periódico*, cada hora | También antes del cierre y de aprobar los correos 7.4 |
| 1 | *Obtener correos electrónicos (V3)* | Buzón: el compartido · Bandeja de entrada · Solo no leídos: **No** · Solo con adjuntos: **No** · Superior: 1000, el máximo [1]. Si llegan 1000, avisar que la lista puede estar incompleta |
| 2 | Comparar el `internet_message_id` con los manifiestos y las confirmaciones | Avisar de los correos que superen el plazo acordado sin manifiesto o sin confirmación. También de las carpetas sin manifiesto |
| 3 | Publicar el aviso | Solo cantidades, códigos `ENT-…` o `REC-…`, si existen, y la hora. **Sin nombres, cédulas, asuntos ni nombres de archivos** |

Una persona revisa cada caso en el buzón. **Mientras haya correos pendientes, no se aprueban los 7.4
ni se firma el cierre.** Hoy el motor no ve esos correos y no puede bloquear esos pasos. Los
responsables también revisan **Correo no deseado** y la **cuarentena**, porque 1C no los consulta.

### Casos que necesitan a una persona

| Caso | Qué hacer |
|---|---|
| Otro correo como adjunto, o un `.eml`, `.msg` o `.ics` suelto | El conector no entrega correos adjuntos, y los `.eml`, `.msg` e `.ics` solo llegan dentro de un ZIP [1]. Una persona revisa el correo original. `tiene_adjuntos` podría no detectar estos casos, sobre todo si hay otros adjuntos. **Si las pruebas lo confirman, no se activa el flujo sin otro control** |
| Correo cifrado, protegido o con firma digital | Se revisa en el buzón. Si tiene firma digital, el contenido del adjunto puede llegar mal [1]: hay que compararlo con el original. Falta definir cómo se detectan y se detienen estos correos antes de confirmarlos |
| Enlace a un archivo | No se abre automáticamente. Gestión Humana pide el archivo |
| Se usa el buzón de la analista | **No muevas correos a una carpeta para activar 1A:** el resultado no es confiable [1]. Se necesita un flujo periódico que revise esa carpeta, todavía sin diseñar. Se recomienda un buzón exclusivo |

### Pruebas antes de activarlo

Con datos ficticios y en un buzón de prueba, TI comprueba que **ningún correo se pierda ni se mueva
antes de tiempo** en estos casos:

- [ ] Asunto vacío o distinto, y correo sin adjuntos.
- [ ] PDF, JPG, PNG, HEIC, Word, Excel, ZIP, imagen incrustada y dos adjuntos con el mismo nombre.
- [ ] Nombre y asunto con comillas, tildes y emojis.
- [ ] Correo adjunto, `.eml` y `.msg`, solos y junto a un PDF. También enlaces, correos protegidos y
      correos con firma digital.
- [ ] Correo cerca del límite de tamaño y otro que lo supere: si se recibe y no activa 1A, 1C debe
      avisar. Si Exchange lo rechaza, no llega al buzón y 1C no puede verlo: TI revisa qué aviso
      recibe quien lo envió.
- [ ] Muchos correos al mismo tiempo y el mismo correo procesado dos veces.
- [ ] Falla al guardar el segundo adjunto: no hay manifiesto y el correo no se mueve.
- [ ] El manifiesto se sincroniza antes que un adjunto: el motor espera.
- [ ] Motor apagado: el correo sigue en la Bandeja de entrada y 1C avisa. Al encenderlo, se completa.
- [ ] Confirmación con un ID que no coincide: 1B avisa y no mueve el correo.
- [ ] Falla después de mover el correo y antes de crear el archivo en `Movidas`: 1B no mueve otro
      correo ni oculta la falla.

### Lo que el motor lee hoy

**Solo para pruebas con datos ficticios:** cada entrega tiene dos archivos en `01_Entrada`, por
ejemplo `correo_001.pdf` (o `.txt`) y `correo_001.json`:

```json
{"remitente": "prestador01@ejemplo.com", "recibido": "2026-11-04T09:00:00", "asunto": "Seguridad Social"}
```

El motor no lee el manifiesto nuevo ni guarda el nombre original o el ID del correo. **No copies los
archivos de `Bandeja` a `01_Entrada`.** Si el remitente es una dirección de correo, el motor la busca
en la columna CORREO de la Base.

### Fuentes del Flujo 1

Consultadas el 29 de noviembre de 2026. TI debe revisar si cambiaron y probar el flujo en su entorno.

1. [Conector de Office 365 Outlook: acciones, límites y problemas conocidos](https://learn.microsoft.com/connectors/office365/)
2. [Conector de SharePoint: archivos sincronizados y activación de flujos](https://learn.microsoft.com/sharepoint/dev/business-apps/power-automate/sharepoint-connector-actions-triggers)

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

1. Si `sin_asignar` es mayor que 0, buscar de quién son esas entregas, aunque se conozca el
   remitente: su dueño puede aparecer en
   NO ENVIÓ. Ese número también incluye planillas de personas que no están en la Base.
2. Confirmar en el tablero que la persona sigue en NO ENVIÓ. Si su planilla llegó después de
   crear el borrador, la aprobación de Teams no se retira sola: hay que rechazarla.
3. La primera vez que corra con un mes vencido, pueden llegar muchas aprobaciones juntas: una
   por cada persona que no envió.

Usar el motor sin un equipo Windows, por ejemplo con Azure Functions o Microsoft Graph,
[no está incluido](STACK_MINIMO.md#otros-stacks-no-incluidos).
