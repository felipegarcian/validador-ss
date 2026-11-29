# Registro de cambios

Este archivo sigue [Keep a Changelog 1.1.0](https://keepachangelog.com/en/1.1.0/) y el proyecto usa [Semantic Versioning 2.0.0](https://semver.org/).

## [Unreleased]

### Added

- Licencia MIT, guía de contribución y política de versionado.
- Diagrama Mermaid del flujo funcional objetivo en el README.
- Carril 2 sin API: paquete con datos personales tapados para pegar en el Claude de AZA; la respuesta se valida con las mismas reglas y avisa en lenguaje simple qué falta.
- Plantillas de operador en YAML y `scripts/probar_plantilla.py` para probarlas antes de activarlas.
- Adaptador de carpeta (`python -m validador.adaptadores.carpeta_o365`) para trabajar sobre SharePoint sincronizado con Power Automate, con `salud.json` por ejecución.
- Guías `docs/CARRIL2_CLAUDE.md` y `docs/AUTOMATIZACION_O365.md`.
- Estrategia del tablero con Claude y paso a paso de implementación en `docs/TABLERO.md`: contrato de datos, roles, indicadores, usos C1 a C4 y barandas.
- Datos del tablero en `tablero_AAAA-MM.json` (`salidas/tablero.py`): indicadores, casos y correos enlazados a su caso. Lo escriben la demo y el adaptador de carpeta en `Salidas/`.
- Verificador de cifras (`salidas/verificador.py`) para comprobar que un correo editado o un texto de IA no cambie ni invente cifras.
- `calendario.dias_habiles_hasta` para los días hábiles que faltan al corte.
- Tablero local Inspector Pila (`python -m validador.salidas.visor`): página HTML sin conexión con la marca, modo claro y oscuro, e histórico de los meses de la carpeta. Tiene las vistas Dirección, Gestión Humana (edición del borrador con control de cifras, sin envío), Contabilidad (con exportación a CSV) y Reglas y plantillas. La demo y el adaptador de carpeta dejan `visor_AAAA-MM.html` junto al JSON.
- `python -m validador.demo_tablero`: tres meses con 68 prestadores ficticios para ver el tablero con un volumen realista.
- Parámetro `dia_clave` (15, por confirmar con AZA): solo muestra el avance del plazo en el tablero.

### Changed

- README con la identidad de Inspector Pila: logo, capturas del tablero con datos ficticios, guía de colores y diagrama alineado con los estados del motor. Aclara que `config/reglas.yaml` todavía no se aplica.
- El contrato del tablero pasa a la versión 2: agrega grupos, avance, plazo, totales de Contabilidad, parámetros, plantillas y, por caso, ajuste, evidencia e historial. Los campos de la versión 1 se conservan, pero el tablero local solo lee la 2: hay que volver a procesar los meses anteriores.
- README actualizado con los créditos del equipo y los perfiles de GitHub proporcionados.
- La persona se identifica primero por una cédula de la Base presente en el PDF y después por el nombre del remitente.

### Fixed

- El adaptador de carpeta cierra el mes desde el día siguiente a la fecha límite: quien no envió pasa a NO ENVIÓ y se crea su borrador 7.4. Se aplaza, con el motivo en `salud.json`, si hay errores, entregas sin procesar o incompletas, o si la Base es de otro mes.
- Ya no vuelven a ESPERADO, y por eso no reciben un 7.4 falso, quienes enviaron un PDF con clave (L-04, con borrador 4.3), un PDF dañado (L-02) o un caso cuya respuesta de Claude tiene problemas (L-01).
- El adaptador busca al remitente por su dirección de correo, como la entrega el Flujo 1. Para abrir un PDF prueba primero su cédula y después todas las demás de la Base, no solo cinco.
- Cada remitente sin identificar tiene su propio borrador; antes uno tapaba a los demás.
- Al cambiar de mes en la misma carpeta ya no se vuelven a evaluar las planillas del mes anterior, que generaban correos 7.1 falsos. El mes de cada entrega sale del periodo de la planilla y la fecha en que llegó; el mes en que se procesó queda en `periodo_proceso`, en su `.json`.
- Una planilla de otro periodo ya no anula una planilla validada del mes.
- La fecha de recibido se convierte a hora de Colombia: lo que llega la noche del día límite ya no cuenta como tardío.
- `salud.json` agrega `cierre`, `sin_asignar` y `en_espera`.
