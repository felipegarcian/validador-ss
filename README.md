<p align="center">
  <img src="docs/imagenes/inspector_pila.png" alt="Inspector Pila" width="560">
</p>

<h1 align="center">Inspector Pila</h1>

<p align="center">
  <strong>Validador de soportes de pago de seguridad social</strong><br>
  Revisa cada planilla PILA, explica el resultado y prepara el correo. Una persona aprueba cada envío.
</p>

<p align="center">
  <a href="https://github.com/felipegarcian/validador-ss/actions/workflows/pruebas.yml"><img src="https://github.com/felipegarcian/validador-ss/actions/workflows/pruebas.yml/badge.svg?branch=main" alt="Estado de las pruebas en main"></a>
</p>

Inspector Pila compara las planillas de seguridad social con la Base mensual. Genera un Excel maestro, una copia diligenciada de la Base, el formato de ajuste, un tablero, un registro de auditoría y borradores de correo para revisión. Hace parte del reto **Validación de soportes de pago de seguridad social** de **Inteligencia artificial**.

- **Las reglas deciden.** El código determinista calcula los estados y las cifras. Claude solo ayuda a leer formatos nuevos; las mismas reglas validan lo que lee.
- **Las personas aprueban.** El motor y el tablero no envían correos: solo preparan borradores.
- **Todo queda registrado.** En cada ejecución del adaptador de carpeta se guardan los cambios y las evidencias, con enlaces para abrirlas. La Base original no se modifica.

> **Estado del proyecto (v1.0.0):** el motor, los borradores, el tablero local, el cierre de mes y el registro de auditoría funcionan con datos ficticios. La lectura con Claude (carril 2) funciona sin API, copiando y pegando con una guía. **Se puede instalar y probar hoy con el [stack compatible](#stack-compatible), pero todavía no puede recibir correos reales.** Falta conectar el Flujo 1, montar y probar los flujos de Power Automate, probar con PDF reales y crear la página de SharePoint.

## Tabla de contenido

- [El tablero](#el-tablero)
- [Registro de auditoría](#registro-de-auditoría)
- [Equipo](#equipo)
- [Flujo general](#flujo-general)
- [Funcionalidades y estado](#funcionalidades-y-estado)
- [Stack compatible](#stack-compatible)
- [Instalación y uso](#instalación-y-uso)
- [Configuración](#configuración)
- [Identidad visual](#identidad-visual)
- [Estructura del proyecto](#estructura-del-proyecto)
- [Privacidad y seguridad de datos](#privacidad-y-seguridad-de-datos)
- [Contribuir](#contribuir)
- [Versiones y cambios](#versiones-y-cambios)
- [Licencia](#licencia)
- [Documentación](#documentación)

## El tablero

Funciona en un solo archivo HTML, sin conexión, en modo claro y oscuro, y se adapta al celular. Las capturas muestran personas y cifras ficticias.

**Dirección:** el avance del mes y lo que falta por atender.

![Vista de Dirección con 38 habilitados, 6 por corregir, 3 en revisión y 19 sin enviar, de 66 prestadores](docs/imagenes/tablero_direccion.png)

**Gestión Humana:** cada caso con su motivo, el cálculo del ajuste y los datos de la planilla. Más abajo está el borrador del correo; si al editarlo cambia una cifra, no se puede marcar como revisado ni copiar con el botón.

![Vista de Gestión Humana con un caso pendiente de ajuste: IBC pagado y requerido, cálculo del ajuste y datos de la planilla](docs/imagenes/tablero_gestion.png)

También tiene las vistas **Contabilidad** (quién puede cobrar, con exportación a CSV) y **Reglas y plantillas** (los valores que usó el motor). Después de la [instalación](#instalación-y-uso), ábrelo con la demo:

```bash
python -m validador.demo_tablero --abrir
```

> El tablero no envía correos ni guarda las ediciones. Con datos reales incluye datos personales y **sus pestañas no son permisos**: quien abre el archivo ve todo. Más detalles en [docs/TABLERO.md](docs/TABLERO.md).

## Registro de auditoría

El registro se actualiza **durante todo el mes**, no solo al cierre. `Registro_auditoria_AAAA-MM.xlsx` permite buscar por persona, fecha o archivo y abrir la evidencia:

| Durante el mes | Al cierre | Para comprobarlo |
|---|---|---|
| Se anotan las entregas, los cambios de estado, los correos, los cambios de la Base y los errores, con una copia de cada evidencia | Se sella una versión con 12 controles y el acta para firmar. Si algo cambia, se crea otra | Un comando detecta cambios en la bitácora, las evidencias o los cierres |

Para verlo con datos ficticios, después de la instalación:

```bash
python -m validador.demo_auditoria
```

> Facilita la auditoría contable y la revisión de cuentas claras, pero **no las certifica**: lo hacen las personas que revisan y firman. Las huellas detectan cambios, pero no los impiden. También hacen falta permisos, retención y guardar aparte el acta firmada. Guía completa en [docs/AUDITORIA.md](docs/AUDITORIA.md).

## Equipo

- **Equipo:** E-8ZN8 HTTPS 200 SOLUTIONS
- **Integrantes:**
  - Angelica Yelixce Villamil Carvajal — [@angieVilla](https://github.com/angieVilla)
  - Tomas Vargas Muneton — [@Tomy1714](https://github.com/Tomy1714)
  - Simon Vargas Muneton
  - Luis Felipe Garcia Naranjo — [@felipegarcian](https://github.com/felipegarcian)
  - Manuela Villa Rojas — [@Manuelavilla](https://github.com/Manuelavilla)
  - Rafael Angel Gonzalez Reyes — [@Rafagnlz](https://github.com/Rafagnlz) (Rafiki)
  - Santiago Duque Torres

## Flujo general

El diagrama resume el proceso previsto. El motor, los borradores y el tablero local ya funcionan con datos ficticios. Los flujos de Power Automate, incluidos la recepción, la aprobación y el envío de correos, están documentados, pero falta montarlos y probarlos. El Flujo 1 todavía no se puede activar.

```mermaid
flowchart TD
    BASE["Contabilidad deja la Base del mes"] --> EXPECT["IBC requerido por prestador"]
    MAIL["El prestador envía su planilla"] --> READ{"¿Se puede leer y validar?"}
    EXPECT --> READ
    EXPECT -- "No envió al cierre" --> NONE["NO ENVIÓ"]
    READ -- "No, o el caso es especial" --> REVIEW["REVISIÓN MANUAL<br>Claude ayuda a leer formatos nuevos"]
    READ -- "Sí" --> VALID{"¿Es del periodo, está pagada y es de la persona?"}
    VALID -- "No" --> RETURN["OTRO PERIODO o PLANILLA INCORRECTA"]
    VALID -- "Sí" --> CHECK{"IBC pagado frente al requerido"}
    CHECK -- "Más de $1.000 por debajo" --> ADJUST["PENDIENTE AJUSTE"]
    CHECK -- "Cumple" --> OK["OK o PAGO DE MÁS"]
    ADJUST -- "Planilla de ajuste que completa el IBC" --> DONE["AJUSTADO"]
    NONE --> DRAFT["Borrador de correo"]
    RETURN --> DRAFT
    ADJUST --> DRAFT
    REVIEW -. "PDF con clave" .-> DRAFT
    OK -. "Aviso de riesgo ARL" .-> DRAFT
    DONE -. "Aviso de riesgo ARL" .-> DRAFT
    DRAFT --> APPROVE{"¿Gestión Humana lo aprueba en Teams?"}
    APPROVE -- "Sí" --> SEND["Power Automate lo envía"]
    APPROVE -- "No" --> KEEP["No se envía"]

    classDef marca fill:#16181d,stroke:#11c9ee,color:#f2f3f7
    classDef bien fill:#e8f7c7,stroke:#5a860a,color:#16181d
    classDef corregir fill:#fcebe9,stroke:#b3261e,color:#16181d
    classDef revisar fill:#fef0e1,stroke:#d9620d,color:#16181d
    class BASE,EXPECT,MAIL,DRAFT,SEND,KEEP marca
    class OK,DONE bien
    class RETURN,ADJUST,NONE corregir
    class REVIEW revisar
```

Lo que se lee con ayuda de Claude (carril 2) vuelve a pasar por las mismas reglas. Todos los estados se registran en el Excel maestro, la copia diligenciada de la Base y el tablero, según corresponda. Quienes no tuvieron honorarios quedan como SIN HONORARIOS. El cierre espera si hay errores, entregas por procesar o incompletas, o una Base identificada como de otro mes ([detalles](docs/AUTOMATIZACION_O365.md#cierre-del-mes)).

## Funcionalidades y estado

| Componente | Estado |
|---|---|
| Esquema de datos, reglas y estados de validación | Implementado y probado |
| Cálculo de días hábiles y festivos de Colombia | Implementado y probado |
| Lectura de planillas mediante plantillas | SuAporte y Compensar en Python; nuevas plantillas en YAML (`plantillas_operador/`) que Claude propone y TI prueba con `scripts/probar_plantilla.py` |
| Apertura de PDF con contraseña y orden de claves | Implementado; el orden de claves tiene pruebas automáticas y falta la prueba con PDF reales en el adaptador de carpeta |
| Excel maestro y borradores de correo | Funcionan en local |
| Inspección asistida por Claude (carril 2) | Implementada sin API: paquete con datos personales tapados para un plan de Claude para organizaciones ([guía](docs/CARRIL2_CLAUDE.md)) |
| Cierre y cambio de mes en el adaptador de carpeta | Implementado y probado con datos ficticios: NO ENVIÓ, borradores 7.4 y control de entregas de otro mes ([guía](docs/AUTOMATIZACION_O365.md#cierre-del-mes)) |
| Registro de auditoría, controles y cierres sellados | Implementado y probado con datos ficticios en el adaptador de carpeta ([guía](docs/AUDITORIA.md)). Falta registrar las aprobaciones con el Flujo 2 y revisar los archivos en Excel |
| Identidad del documento | Implementado y probado con datos ficticios: si el remitente figura como otra persona o no se confirma la cédula, la entrega queda sin asignar y en revisión (I-01 o I-03). Falta comparar el nombre del documento y reforzar la identidad en el carril 2 |
| Planillas reenviadas | Implementado y probado con datos ficticios: una repetida no se suma y las dudas pasan a revisión manual (R-03) ([detalles](docs/AUDITORIA.md#planillas-reenviadas)). Falta comprobar con PDF reales que cada ajuste trae su propio número |
| Integración con Office 365 | Adaptador de carpeta implementado; flujos de Power Automate documentados, pendientes de montar y probar. El Flujo 1 aún no se puede activar ([guía](docs/AUTOMATIZACION_O365.md)) |
| Datos del tablero (`tablero_AAAA-MM.json`) y verificador de cifras | Implementado y probado; el adaptador de carpeta lo deja en `Salidas/` |
| Tablero local Inspector Pila (`visor_AAAA-MM.html`, sin conexión) | Implementado: Dirección, Gestión Humana, Contabilidad y Reglas. Para verlo: `python -m validador.demo_tablero --abrir`. La página de SharePoint sigue pendiente |
| Aprobación de correos | Se hará en Teams (Flujo 2, por montar); el tablero local sirve para revisar los borradores y no envía; estrategia y paso a paso en [docs/TABLERO.md](docs/TABLERO.md) |

La validación se realiza con reglas deterministas. Para saber qué valores usó el motor, consulta la vista «Reglas y plantillas» del tablero.

## Stack compatible

Inspector Pila está diseñado para empresas que ya tienen este stack. El motor se puede instalar y probar hoy con datos ficticios, **pero la recepción de correos reales aún no se puede activar** ([estado de cada componente](docs/STACK_MINIMO.md#qué-se-puede-instalar-hoy)).

| Componente | Stack compatible |
|---|---|
| Correo y archivos | Microsoft 365 con Exchange Online (buzón compartido), SharePoint Online y OneDrive |
| Automatización | Power Automate con conectores estándar, y Aprobaciones en Teams o por correo |
| Accesos | Microsoft Entra ID, con cuentas individuales y grupos por rol |
| Motor | Un equipo Windows con Python 3.10 o superior y OneDrive sincronizado |
| Consulta | Excel u otro programa compatible con `.xlsx`, y un navegador actualizado |
| Proceso | Base mensual compatible, planillas PDF con texto, reglas revisadas y responsables definidos |

El diseño no usa conectores prémium, servidor de base de datos, Azure ni la API de Claude.

**Otros stacks no están incluidos.** Se puede evaluar una adaptación para Google Workspace, servidores propios, otra nube u otros sistemas, pero sería un proyecto aparte, con su propio desarrollo, pruebas y soporte. La lista completa, las licencias y los requisitos están en [docs/STACK_MINIMO.md](docs/STACK_MINIMO.md).

Para **probarlo en tu equipo**:

- Python 3.10 o superior
- `pip`
- Git (para clonar el repositorio)

La dependencia opcional `pdf` instala herramientas de lectura de PDF. No es necesaria para ejecutar las pruebas ni la demostración básica.

## Instalación y uso

Clona el repositorio y entra a su carpeta:

```bash
git clone https://github.com/felipegarcian/validador-ss.git
cd validador-ss
```

### Windows (PowerShell)

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
pytest -q
python -m validador.demo
```

### Linux o macOS

```bash
python -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
pytest -q
python -m validador.demo
```

`validador.demo` usa 14 prestadores ficticios con distintos casos. Crea en `demo_salida/` la Base de ejemplo, el Excel maestro, los datos y el tablero. `validador.demo_tablero` crea tres meses con datos ficticios. Git excluye la carpeta de salida.

Para instalar también las dependencias opcionales de lectura de PDF:

```bash
pip install -e ".[dev,pdf]"
```

## Configuración

> **Pendiente:** cambiar `config/reglas.yaml` todavía no afecta los cálculos. La demo y el adaptador usan los valores por defecto de `Reglas`, en `src/validador/esquema.py`. Al cambiar una regla, actualiza ambos archivos y agrega una prueba.

El archivo `.env.example` documenta variables previstas para integraciones todavía no implementadas. No se requieren para ejecutar localmente las pruebas y la demostración. Nunca incluyas credenciales en el código ni compartas el archivo `.env`.

## Identidad visual

El nombre viene de **PILA**, la Planilla Integrada de Liquidación de Aportes. El personaje usa una lupa y lleva una marca de verificación: revisa cada planilla antes de dar un resultado.

| Color | Código | Uso principal |
|---|---|---|
| Tinta | `#16181D` | Fondo del logo y del encabezado |
| Papel | `#F2F3F7` | Fondo claro y texto sobre tinta |
| Verde | `#7FC200` | «Pila», pestaña activa y habilitados |
| Cian | `#11C9EE` | Borde del ícono y foco sobre fondo oscuro |
| Naranja | `#FF7C1A` | Gorro del personaje |

- **Logo:** [`docs/imagenes/inspector_pila.png`](docs/imagenes/inspector_pila.png). Incluye su fondo tinta, así que se ve bien en modo claro y oscuro. No cambies sus colores ni sus proporciones.
- **Estados:** usan tonos propios en los gráficos (por ejemplo, el naranja de revisión es `#F08A24`), elegidos para distinguirse con daltonismo. El color nunca es la única señal: siempre hay también texto, y los estados llevan un ícono.
- **En el tablero:** los colores están al inicio de [`visor.html`](src/validador/salidas/recursos/visor.html), y la versión recortada del logo y el ícono están en la misma carpeta.

## Estructura del proyecto

```text
src/validador/
  esquema.py          Modelos, estados y resultados
  reglas.py           Validación determinista de soportes
  calendario.py       Días hábiles y festivos de Colombia
  expectativas.py     Carga de la liquidación del mes
  conciliacion.py     Estado mensual, bitácora y corte
  auditoria.py        Registro continuo, evidencias, controles y cierres sellados
  lectura/            Lectura por plantillas, claves de PDF e inspección
  adaptadores/        Adaptadores locales y previstos para Office 365
  salidas/            Excel maestro y de auditoría, borradores, tablero y verificador de cifras
    recursos/         Pantalla del tablero, logo e ícono
  demo.py             Demo con un caso de cada tipo
  demo_tablero.py     Demo del tablero con tres meses
  demo_auditoria.py   Demo del registro de auditoría y sus cierres
config/               Parámetros del proceso (todavía no se aplican)
plantillas_operador/  Guía para agregar plantillas de operadores
docs/                 Guías de stack, instalación, auditoría, pruebas, operación y tablero
  imagenes/           Logo y capturas con datos ficticios
tests/                Pruebas automáticas con datos ficticios
```

## Privacidad y seguridad de datos

- No agregues datos reales de personas ni soportes reales al repositorio.
- `datos_reales/`, los archivos PDF y `.env` están excluidos de Git.
- Usa exclusivamente datos ficticios de `validador.demo` y `tests/fixtures` para desarrollar y probar.
- La Base para SS original no se sobrescribe: el proceso genera una copia diligenciada.
- El tablero generado con datos reales incluye nombres, cédulas, correos y honorarios. No lo publiques y limita el acceso a `Salidas/`.
- `Auditoria/` guarda copias de las planillas y otros datos personales. Necesita sus propios permisos ([guía](docs/AUDITORIA.md#permisos-y-conservación)).
- El repositorio no debe incluir el nombre ni otros datos que identifiquen a una empresa donde se implementa, incluida su infraestructura.
- Las capturas de la documentación deben usar solo datos de las demos.
- Los correos son borradores. Power Automate solo los enviará después de la aprobación humana.

## Contribuir

Lee la [guía de contribución](CONTRIBUTING.md) antes de proponer cambios. En resumen, usa datos ficticios, agrega pruebas para cambios de comportamiento y abre una solicitud de cambios con las comprobaciones locales en verde.

## Versiones y cambios

El proyecto sigue [Semantic Versioning 2.0.0](https://semver.org/): la versión se mantiene en `pyproject.toml` y `src/validador/__init__.py`, y los cambios publicados se documentan en [CHANGELOG.md](CHANGELOG.md), siguiendo [Keep a Changelog 1.1.0](https://keepachangelog.com/en/1.1.0/). Los mensajes de commit siguen [Conventional Commits 1.0.0](https://www.conventionalcommits.org/en/v1.0.0/). La guía de contribución detalla cómo aplicar esta política, incluido el estado previo a la versión 1.0.0.

## Licencia

Este proyecto se distribuye bajo la licencia [MIT](LICENSE).

## Documentación

- [Stack compatible](docs/STACK_MINIMO.md)
- [Registro de auditoría](docs/AUDITORIA.md)
- [Instalación en el stack compatible](docs/INSTALACION.md)
- [Plan de pruebas](docs/PRUEBAS.md)
- [Operación y soporte](docs/OPERACION.md)
- [Carril 2 con Claude, sin API](docs/CARRIL2_CLAUDE.md)
- [Disparadores automáticos con Power Automate](docs/AUTOMATIZACION_O365.md)
- [Guía para plantillas de operadores](plantillas_operador/README.md)
- [Tablero y Claude: estrategia e implementación](docs/TABLERO.md)
