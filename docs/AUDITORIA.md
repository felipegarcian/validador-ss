# Registro de auditoría

El adaptador de carpeta guarda la evidencia **en cada ejecución, desde el primer día del mes**. El
cierre sella una copia de lo que ya estaba registrado.

> El sistema reúne evidencia y hace controles automáticos. **No certifica las cuentas:** lo hacen
> las personas que revisan y firman el acta.

Para verlo con datos ficticios:

```bash
python -m validador.demo_auditoria
```

## Dónde está

```text
Auditoria/AAAA-MM/
  Registro_auditoria_AAAA-MM.xlsx   Empieza aquí: consulta al día, con filtros y enlaces
  Cierre_AAAA-MM_v01.xlsx           Copia sellada con el acta para firmar (v02, v03... si algo cambia)
  evidencias/                       Copia de cada archivo, con la cédula al inicio del nombre si se confirmó
  bitacora.jsonl                    Fuente del registro; no se abre ni se edita a mano
```

Los enlaces funcionan mientras el Excel y `evidencias/` estén en la misma carpeta. Para entregar
un mes a auditoría, comparte la carpeta `AAAA-MM` completa.

## Cómo encontrar una evidencia

| Pregunta | Hoja | Qué hacer |
|---|---|---|
| ¿Por qué se habilitó este pago? | Personas | Filtrar por cédula o nombre y usar «Abrir planilla». Si hubo ajuste, también «Abrir último ajuste» |
| ¿Qué pasó con esta persona y cuándo? | Bitácora | Filtrar por cédula: entregas, cambios de estado y correos, en orden |
| ¿Quién aprobó este correo? | Correos | Ver responsable, decisión y fecha, y usar «Abrir aprobación» |
| ¿Qué se recibió y no se usó? | Evidencias | Filtrar «Sustenta el estado actual» = no |
| ¿Qué falta por revisar? | Controles | Filtrar «Resultado» = REVISAR |
| ¿Con qué reglas se calculó? | Parámetros | Ver los valores que usó el motor |
| ¿Qué cierres hay? | Cierres | Ver las versiones anteriores a este archivo, sus huellas y sus enlaces |

**Una planilla o un archivo recibido solo lleva cédula si se confirmó con el documento.** El remitente,
el parecido de nombre, la clave del PDF y una cédula suelta en el texto no bastan. Si no se puede
confirmar, la entrega queda sin dueño y en revisión. La hoja Personas puede enlazarla para explicar
por qué alguien está en revisión, pero eso no significa que sea suya.

Cada archivo tiene un código, como `EV-0012`, que no cambia durante el mes. Si hay más de dos
planillas de ajuste, todas están en «Todas sus evidencias» y se abren desde la hoja Evidencias.

## Qué se registra

| Evento | Cuándo se anota |
|---|---|
| INICIO, VERSIÓN DEL MOTOR, PARÁMETROS | Al abrir el mes y cuando cambian la versión, los parámetros o la fecha límite |
| BASE DEL MES | Al usar una Base nueva o modificada. Se guarda una copia de cada una |
| EVIDENCIA | Al guardar por primera vez un archivo: Base, planilla, datos del correo, lectura asistida, borrador, aprobación o salida del cierre |
| ENTREGA | Al procesar un adjunto o cambiar su resultado, aunque no se sepa de quién es |
| ENTREGA RETIRADA | Cuando deja de contar para el mes. Su copia se conserva |
| ESTADO | En cada cambio, por ejemplo «NO ENVIÓ → OK», con las planillas que lo sustentan |
| RETIRADO DE LA BASE | Cuando una persona ya no está en la Base |
| CORREO | Al crear un borrador y cuando se envía, se rechaza o deja de estar en las carpetas |
| EN ESPERA | Cuando hay entregas que esperan a que se procese su mes |
| INCIDENCIA | Cuando aparecen o se resuelven errores de la ejecución |
| CIERRE | Cuando el mes pasa a abierto, aplazado o cerrado |
| CIERRE SELLADO | Al crear una versión del cierre |

«Registrado» es la hora de Colombia en que el motor anotó el hecho. «Fecha del hecho» es, por
ejemplo, cuándo llegó la planilla. Si nada cambió, la ejecución no agrega líneas.

Lo que se edita en el tablero o a mano en los Excel no llega al registro. Tampoco las entregas que
esperan otro mes, salvo su aviso; se registran completas cuando se procesa ese mes. Entre dos
ejecuciones, un cambio que se deshaga no queda anotado.

## Controles

Cada control compara datos y muestra CUMPLE o REVISAR. **No cambia estados ni decide pagos.**

| Control | Qué compara |
|---|---|
| La Base es del mes | El encabezado de la Base con el periodo |
| Todas las filas de la Base están en el registro | Filas con cédula y personas. Detecta cédulas repetidas |
| Los honorarios suman lo mismo que la Base | La suma leída de la hoja con la del registro |
| Todas las personas tienen un resultado | Que nadie siga en ESPERADO. Antes del cierre es normal que diga REVISAR |
| No hay casos en revisión manual | Casos que debe resolver una persona |
| Cada pago habilitado tiene su planilla | Que cada pago tenga al menos una evidencia |
| Todas las entregas tienen dueño | Adjuntos cuya identidad no se confirmó o de personas que no están en la Base |
| Ninguna planilla sustenta dos pagos ni se suma dos veces | Contenido del archivo, operador y número de planilla, entre personas y en los ajustes |
| Las planillas leídas con Claude se compararon con el PDF | Muestra cuáles debe revisar una persona. Sigue en REVISAR: la revisión queda en el acta firmada |
| Todos los correos tienen una decisión | Borradores pendientes o que no se encuentran |
| Cada correo enviado o rechazado tiene su decisión, responsable y fecha | El archivo de aprobación con la carpeta del correo |
| No hay incidencias abiertas | Errores de la última ejecución registrada |

### Planillas reenviadas

Si la persona está en PENDIENTE AJUSTE o AJUSTADO, el motor compara cada planilla nueva que trae los
tres IBC con las que ya contó:

| Qué encuentra | Qué hace |
|---|---|
| **Repetida:** mismo número e IBC. Si ninguna tiene número, la fecha de pago y los demás datos leídos deben ser iguales; no se comparan el nombre ni cómo se leyó | No la suma y conserva el estado. La entrega y su evidencia quedan en el registro |
| **Distinta:** otro número. Si falta alguno, otro IBC u otra fecha de pago | Sigue el proceso normal: en PENDIENTE AJUSTE, se suma como ajuste |
| **Dudosa:** mismo número con otro IBC, o mismos IBC sin datos suficientes para confirmar | Pasa a REVISIÓN MANUAL (**R-03**) y no habilita el pago |

El número se compara sin letras, espacios ni ceros a la izquierda. En R-03, «Todas sus evidencias»
muestra las planillas que ya se habían contado y la que generó la duda, aunque la columna se llame
«Abrir último ajuste». Las entregas posteriores no cambian el caso y quedan en Bitácora y
Evidencias ([qué hacer](OPERACION.md#catálogo-de-errores)).

El control «Ninguna planilla sustenta dos pagos ni se suma dos veces» se mantiene como segunda
protección. También detecta si dos personas usan la misma planilla.

## Cierre y acta

1. **Cierre:** cuando el mes queda `cerrado`, no hay errores y las salidas se pudieron escribir, se
   crea `Cierre_AAAA-MM_v01.xlsx`. También se guardan como evidencia el Control, la Base
   diligenciada y, si hay ajustes pendientes, su formato.
2. **Versiones:** si cambian la Base, los parámetros, una entrega, un estado o los borradores, se
   crea otra versión y las anteriores se conservan. Las decisiones sobre los correos se incluyen
   en una nueva versión cuando no queda ninguno pendiente. Mientras tanto, se ven en la consulta al día.
3. **Revisión:** Contabilidad revisa la hoja Controles. Un cierre sellado **puede tener controles
   por revisar**; el acta muestra cuántos.
4. **Firma:** se imprime el acta o se guarda como PDF. No se debe guardar cambios en el Excel
   sellado: si cambia, aparece una alerta A-02.
5. **Custodia:** el acta firmada se guarda **fuera de la carpeta `Auditoria/`**, con permisos distintos.

## Cómo comprobar que nada cambió

En cada ejecución, el motor comprueba la bitácora, las evidencias y los cierres. También se puede
hacer a mano, con la huella de 64 caracteres del acta firmada:

```bash
python -m validador.auditoria "<carpeta>/Auditoria/2026-10" --huella <huella del acta>
```

Si algo cambió o falta, el comando indica qué es y termina con código 1. El Excel de consulta se
puede volver a generar y no se comprueba: la fuente es la bitácora.

| Qué pasó | Qué hace el motor | Qué hacer |
|---|---|---|
| Cambió o falta una evidencia o un cierre | Avisa con A-02, lo anota y no sella más cierres hasta que se resuelva | Restaurar ese archivo desde el historial de versiones o la papelera de SharePoint |
| Cambió, falta o está incompleta la bitácora | Avisa con A-02 y **deja de anotar** para no ocultar el problema. El resto del proceso sigue | Restaurar `bitacora.jsonl` desde SharePoint. La siguiente ejecución anota la situación actual, pero no los cambios intermedios |
| Alguien tiene abierto el Excel de consulta | Guarda la bitácora e indica en `salud.json` que falta actualizar el Excel | Cerrarlo; se actualiza en la siguiente ejecución |
| No se pudo completar el registro | Avisa con A-01. Lo que alcanzó a anotar se conserva | Revisar `errores` en `salud.json` |

Antes de restaurar un archivo, guarda una copia del alterado y avisa al responsable del control.

**Límites:** las huellas permiten detectar cambios, pero no los impiden. Quien pueda escribir en
la carpeta podría reemplazarla completa o quitar las últimas líneas de la bitácora. Comparar con
la huella del acta firmada permite detectar cambios hasta ese cierre. Para proteger también lo
posterior se necesitan los permisos y la retención de abajo. La huella no es una firma digital ni
demuestra por sí sola quién hizo el cambio o a qué hora ocurrió.

## Permisos y conservación

La carpeta contiene cédulas, correos, honorarios y planillas completas.

- **Escritura:** solo la cuenta que ejecuta el motor. Si esa cuenta usa OneDrive, ella necesita poder
  escribir, pero no debe ser la cuenta personal de quien prepara o aprueba.
- **Lectura:** Gestión Humana, Contabilidad, auditoría y quienes autorice la empresa. Los permisos
  de `Auditoria/` deben ser distintos a los del resto de la biblioteca.
- **Aprobaciones:** solo la conexión del Flujo 2 debe escribir en `Correos/aprobaciones/`. El motor
  registra lo que dice ese archivo; no consulta Teams. Para una auditoría, también se puede comparar
  con el historial de aprobaciones de Power Automate mientras esté disponible.
- **Historial y retención:** activa el historial de versiones en SharePoint. La empresa define con sus
  responsables contable, legal y de datos cuánto tiempo conserva la información y si necesita
  retención de Microsoft Purview ([stack mínimo](STACK_MINIMO.md)).
- **PDF con clave:** se guardan como llegaron. La clave no se guarda en el registro, salvo que venga
  en un archivo de evidencia, como los datos del correo.
- **Espacio:** la carpeta guarda una copia adicional de cada archivo. Hay que incluirla en el espacio
  disponible y en las copias de seguridad.

«Enviado» significa que el Flujo 2 movió el borrador a `Correos/enviados/`; no confirma que el
destinatario lo recibió.

## Meses anteriores

Cada mes tiene su propia carpeta. El registro empieza la primera vez que se procesa el mes con
esta versión: **no reconstruye cambios anteriores**. Para registrar un mes pasado, procésalo con su
propia Base ([cómo hacerlo](AUTOMATIZACION_O365.md#a-qué-mes-pertenece-cada-entrega)). «Registrado»
tendrá la fecha en que se hizo. Si el motor o las reglas cambiaron, los resultados también pueden
cambiar; la bitácora muestra la versión y los parámetros usados.
