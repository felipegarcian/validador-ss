# Stack tecnológico mínimo

> **La recepción real todavía no se puede activar:** falta conectar el motor con el manifiesto y
> la confirmación del [Flujo 1](AUTOMATIZACION_O365.md#flujo-1--recibir-planillas).

Esto es lo que necesita una empresa para usar Inspector Pila v1. El motor no depende de una
empresa en particular, pero la v1 sí espera un procedimiento y unos archivos compatibles
([requisitos del proceso](#requisitos-del-proceso)).

Los requisitos de Microsoft se consultaron en su documentación el 29 de noviembre de 2026. **TI
debe confirmar las licencias con su contrato antes de implementar**, porque pueden cambiar.

## Qué se necesita según el uso

| Uso | Qué incluye | Qué se necesita |
|---|---|---|
| **Demo** | Ver el proceso con datos ficticios | Un equipo con Python 3.10 o superior |
| **Operación mínima** | Recibir planillas, validarlas, aprobar correos y llevar la auditoría | Todo lo de la siguiente sección |
| **Opcional** | Lectura asistida, retención avanzada o alojamiento en la nube | Lo indicado en [Opcional](#opcional) |

## Operación mínima

### Microsoft 365

| Componente | Mínimo | Para qué |
|---|---|---|
| Plan de Microsoft 365 | Incluye Exchange Online, SharePoint Online, OneDrive y derechos de uso de Power Automate con conectores estándar | Base de la solución |
| Exchange Online | Un buzón compartido. Hasta 50 GB no necesita licencia propia; cada persona que lo usa sí necesita un buzón con licencia [1] | Recibir planillas y enviar correos aprobados |
| SharePoint Online | Una biblioteca con permisos por carpeta e historial de versiones | Guardar entradas, salidas y auditoría |
| OneDrive | Sincronizar la biblioteca en el equipo del motor, con **Mantener siempre en este dispositivo** | Que el motor pueda leer y escribir los archivos |
| Power Automate | Flujos 1 (1A, 1B y 1C) y 2, con conectores estándar de Outlook, SharePoint y Aprobaciones [2] [3] | Recibir planillas, pedir la aprobación y enviar |
| Dataverse para Aprobaciones | En el entorno predeterminado se crea automáticamente. En otro entorno, la primera ejecución la debe hacer un administrador de ese entorno [3] | Guardar las aprobaciones |
| Microsoft Teams | Aplicación Aprobaciones habilitada. También se puede aprobar por correo | Aprobar o rechazar borradores |
| Microsoft Entra ID | Cuentas individuales, grupos por rol y, como recomendación, autenticación multifactor | Controlar el acceso e identificar a quien aprueba |

El diseño de la v1 **no usa conectores prémium**, Power Apps, Microsoft Graph ni una aplicación
registrada en Entra ID. Microsoft recomienda Power Automate Premium para escenarios empresariales
[2]: TI debe decidir si los derechos incluidos en su plan son suficientes. Los flujos deben
pertenecer a una cuenta administrada por la empresa, para que no dependan de una sola persona.

### Equipo donde corre el motor

| Componente | Mínimo |
|---|---|
| Sistema | Una versión de Windows con soporte, compatible con OneDrive y el Programador de tareas |
| Disponibilidad | Encendido y con sesión de OneDrive activa durante la operación. Se sugiere ejecutar cada 10 minutos |
| Cuenta | Cuenta de servicio sin permisos de administrador, solo con acceso a esta biblioteca |
| Python | 3.10 o superior, de 64 bits, en un entorno virtual. Las pruebas automáticas usan 3.12 |
| Dependencias | `pydantic`, `openpyxl`, `holidays`, `pyyaml` y `rapidfuzz`, además de `pdfplumber` para leer PDF. Se instalan con `pip install -e ".[pdf]"` |
| Espacio | Suficiente para sincronizar la biblioteca. `Auditoria/` guarda una copia adicional de cada evidencia |
| Red | Acceso a Microsoft 365. También a PyPI y al repositorio durante la instalación, o a sus copias internas |
| Seguridad | Disco cifrado, antivirus, actualizaciones y copias de seguridad según la política de la empresa |

No hace falta una GPU ni un servidor de base de datos. No hay pruebas de rendimiento con PDF
reales: antes de elegir el equipo, mide una ejecución con el volumen esperado.

### Para consultar

| Persona | Qué necesita |
|---|---|
| Contabilidad y auditoría | Excel u otro programa compatible con `.xlsx`, acceso de lectura y la carpeta del mes sincronizada o descargada completa para abrir los enlaces |
| Gestión Humana | Lo anterior, un navegador actualizado para el tablero local y acceso a Aprobaciones |
| TI | Acceso al equipo, los flujos y `salud.json` |

## Requisitos del proceso

La empresa debe tener:

- [ ] **Base mensual en `.xlsx`**, llamada `Base para SS….xlsx`. Los datos deben estar en la primera
      hoja y los encabezados, en las primeras 10 filas.
- [ ] **Columnas obligatorias:** CÉDULA, ASESOR o NOMBRE, y BASE RTTE con el mes y el año, por ejemplo
      «BASE RTTE OCTUBRE 2026». Sin esa fecha, el sistema no puede comprobar el mes de la Base.
- [ ] **Columnas para el proceso completo:** CORREO, TIPO DE RIESGO (I o II), ESPECIAL, IBC PAGADO,
      NUEVO PENSIÓN, NUEVO SALUD y ESTADO.
- [ ] **Una fila por cédula.** Las cédulas repetidas aparecen en los controles.
- [ ] **Planillas PILA en PDF con texto.** La v1 no lee imágenes ni documentos escaneados (no tiene OCR).
- [ ] **Operadores compatibles:** SuAporte y Compensar ya tienen plantilla. Los demás van a revisión
      manual hasta agregar la suya.
- [ ] **Reglas compatibles:** tipo de cotizante, porcentaje del IBC, SMMLV, tarifas, tolerancia y día de
      corte revisados con la empresa. En la v1 se cambian en `src/validador/esquema.py`, con pruebas.
      **Cambiar solo `config/reglas.yaml` no tiene efecto.** Los parámetros deben revisarse cada año.
- [ ] **Responsables:** quien deja la Base, quien revisa y aprueba los correos, quien revisa el cierre,
      quien firma y quien da soporte.
- [ ] **Políticas:** autorización para tratar los datos, permisos por rol, tiempo de conservación y
      respuesta a incidentes.

Si algún requisito no coincide, hay que adaptar y probar el sistema antes de usarlo con datos reales.

## Opcional

| Componente | Cuándo hace falta |
|---|---|
| Plan de Claude para empresas, con uso de datos aprobado | Para la lectura asistida sin API. Sin Claude, esos casos se quedan en revisión manual |
| Retención de Microsoft Purview | Si la empresa necesita impedir que se eliminen o modifiquen registros. Las etiquetas de registro pueden bloquear cambios [4]; TI debe confirmar la licencia y **probarlas antes con el motor**. No se debe bloquear la carpeta del mes en curso, porque el motor necesita escribir en ella |
| Flujo 3 de Power Automate | Para publicar alertas de `salud.json`. Es muy recomendable; si no se usa, TI debe revisarlo cada día |
| Página del tablero en SharePoint o Power Apps | Para tener vistas por rol. No es parte de la v1 y Power Apps puede requerir otra licencia |
| Azure Functions, Key Vault o Microsoft Graph | Para una versión futura sin un equipo Windows. La conexión todavía no está implementada |

## Lista para decidir si se puede implementar

- [ ] TI confirmó las licencias, los conectores permitidos por sus políticas y el dueño de los flujos.
- [ ] `pip install -e ".[dev,pdf]"`, `pytest -q` y `python -m validador.demo_auditoria` funcionan en el
      equipo de destino.
- [ ] El motor lee el manifiesto y escribe la confirmación. **Todavía no está implementado.**
- [ ] El Flujo 1 pasó todas sus
      [pruebas](AUTOMATIZACION_O365.md#pruebas-antes-de-activarlo): no pierde correos, solo mueve
      los confirmados y avisa de los que faltan.
- [ ] El Flujo 2 registra quién aprueba y quién rechaza, y solo envía los correos aprobados.
- [ ] Solo los roles autorizados pueden abrir `Auditoria/`, y nadie que prepare o apruebe puede
      modificarla.
- [ ] Se restauró una evidencia de prueba y `python -m validador.auditoria` no encontró cambios.
- [ ] Se procesó un mes en paralelo **sin activar el Flujo 2** y Contabilidad comparó los resultados.
- [ ] Se probaron PDF reales de cada operador, con y sin clave, fuera del repositorio.

**No se debe pasar a producción si falta algún punto.**

## Fuentes de Microsoft

1. [Buzones compartidos: licencias y límites](https://learn.microsoft.com/microsoft-365/admin/email/about-shared-mailboxes?view=o365-worldwide)
2. [Licencias de Power Automate incluidas en Office 365](https://learn.microsoft.com/power-platform/admin/power-automate-licensing/faqs#office-365-license-questions)
3. [Aprobaciones: conector estándar, licencias y Dataverse](https://learn.microsoft.com/power-automate/get-started-approvals#prerequisites)
4. [Retención en SharePoint y OneDrive](https://learn.microsoft.com/purview/retention-policies-sharepoint)
