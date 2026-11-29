# Operación y soporte

## Niveles

| Nivel | Quién | Qué resuelve | Meta propuesta |
|---|---|---|---|
| 0 | El sistema | Detecta, clasifica y deja rastro en la bitácora | Inmediato |
| 1 | Gestión Humana con Claude | Casos de negocio y revisión manual | El mismo día |
| 2 | TI con Claude Code | Errores de lectura o de sistema que se repiten | 2 días hábiles |
| 3 | Consultores | Cambios de reglas o adaptaciones a otro stack ([no incluidas](STACK_MINIMO.md#otros-stacks-no-incluidos)) | Según acuerdo |

## Catálogo de errores

| Código | Significa | Primer paso |
|---|---|---|
| L-01 | Ninguna plantilla reconoce el formato | Registrar el caso a mano; pedir la plantilla a TI |
| L-02 | PDF sin texto legible o que no abre | Pedir al prestador el PDF original del operador |
| L-03 | Faltan campos obligatorios | Abrir el PDF y comparar con la fila |
| L-04 | PDF con contraseña que no abre con ninguna cédula de la Base ni del correo (procedimiento 4.3) | Revisar y aprobar el borrador que pide la contraseña. Si el remitente no está en la Base, aparece al final de la hoja Control como «SIN IDENTIFICAR» y el borrador va a su dirección; si no hay dirección, completarla a mano |
| I-01 | La cédula del documento no está en la Base del mes. La entrega no se asigna a nadie | Confirmar de quién es. Si falta en la Base, agregar una línea al final (procedimiento 4.4) |
| I-03 | No se pudo confirmar de quién es el documento: no se comprobó su cédula o el remitente figura como otra persona. No cambia un estado ya validado, no suma ni habilita el pago | Leer `03_Por_revisar/<id>/motivo.txt` y revisar el documento. Si la columna CORREO de la Base está mal, corregirla: se aplica en la siguiente ejecución. Si no, pedirle a la persona que lo envíe desde su propio correo |
| R-01 | Tipo de cotizante distinto de 59 | La analista revisa; puede ser válido según la tabla de parámetros |
| R-02 | Prestador Especial | La analista confirma el estado calculado (regla del SMMLV) |
| R-03 | No se sabe si la planilla es un ajuste o una que ya se contó. No se suma ni habilita el pago | La analista compara los PDF ([cómo encontrarlos](AUDITORIA.md#planillas-reenviadas)) y documenta su decisión. El motor mantiene R-03 aunque lleguen más planillas. Si fue un error de lectura, TI lo corrige y se vuelve a procesar |
| S-01 | Sin acceso al buzón, a SharePoint o a la carpeta compartida | TI revisa permisos y credencial |
| S-02 | Un archivo de `Salidas/` está abierto o bloqueado | Cerrarlo; se reintenta en la siguiente ejecución. El registro de auditoría sigue, pero el cierre no se sella hasta que se resuelva |
| A-01 | No se pudo completar el registro de auditoría | Revisar el detalle en `salud.json`. Lo ya anotado se conserva |
| A-02 | Cambió o falta la bitácora, una evidencia o un cierre | No borrar nada. Avisar al responsable del control y seguir [estos pasos](AUDITORIA.md#cómo-comprobar-que-nada-cambió) |

## Qué vigila TI

- Resumen diario: última ejecución, soportes procesados, casos en revisión, errores.
- Cierre del mes: `cierre`, `sin_asignar` y `en_espera` en `salud.json` ([qué hacer](AUTOMATIZACION_O365.md#cierre-del-mes)).
- Registro de auditoría: `auditoria.estado` debe decir «al día» ([guía](AUDITORIA.md)).
- Alertas: A-01 o A-02; cierre aplazado; más de un día sin ejecución; falla de permisos; más de 10 casos en revisión.
- Vencimiento de las conexiones de Power Automate y de la cuenta de servicio.

## Cómo pedir ayuda a Claude sin exponer datos

Compartir el código de error y el texto del motivo. No compartir el PDF ni la fila del
prestador, salvo que tu empresa lo haya aprobado para su plan de Claude.

## Agregar un operador nuevo

Ver `plantillas_operador/README.md`. Ningún cambio se instala si `pytest -q` falla.
