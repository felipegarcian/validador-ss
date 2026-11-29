# Instrucciones para Claude Code en este repositorio

## Qué es

Validador de planillas de seguridad social, sin datos de ninguna empresa en particular. Implementa
un procedimiento de referencia y está diseñado para el stack de `docs/STACK_MINIMO.md`; los demás no
están incluidos. El núcleo es Python puro y no conoce Office 365:
recibe la Base para SS del mes y textos de planillas, y produce estados, el indicador de
oportunidad, borradores de correo (causales 7.1 a 7.5), una copia diligenciada de la Base y el formato de ajuste.

Regla central: IBC pagado (el menor entre pensión, salud y riesgos) frente a IBC requerido
(BASE RTTE × 40 %, al peso; Especial: mínimo el SMMLV). Hasta $1.000 por debajo = OK;
cualquier peso por encima = PAGO DE MÁS; más de $1.000 por debajo = PENDIENTE AJUSTE.
Los estados se escriben exactamente como en `esquema.Estado`.

## Reglas que no se rompen

- Nunca escribas ni pidas datos reales de personas. Usa solo los ficticios de `validador.demo` y
  `tests/fixtures`. Los insumos reales viven en `datos_reales/` (ignorada por git) y se prueban con
  `python -I scripts/probar_insumos.py datos_reales/AAAA-MM --periodo AAAA-MM`.
- Nunca se sobrescribe la Base original: se escribe una copia diligenciada.
- La validación es código determinista en `reglas.py`. Ninguna IA decide un estado ni calcula una cifra.
- Nunca se adivina de quién es un documento. Solo se asigna por la cédula confirmada en él, y nunca si
  el remitente figura como otra persona. Ante la duda, va a revisión (I-01 o I-03) sin cédula en la
  evidencia. El cruce por nombre solo se usa con Bases anonimizadas (`validar_documento=False`).
- La bitácora de auditoría (`Auditoria/AAAA-MM/bitacora.jsonl`) solo recibe líneas nuevas. Nunca se
  editan ni se borran sus líneas, las evidencias ni los cierres sellados. Los controles avisan; no
  cambian estados ni certifican. Ver `docs/AUDITORIA.md`.
- No menciones en el repositorio el nombre, la infraestructura, las cifras ni otros datos que
  identifiquen a una empresa donde se implementa, tampoco en commits o ramas. Documenta solo el stack
  compatible. No digas que un componente está listo si falta conectarlo o probarlo.
- Los correos salen de plantillas; las cifras salen del `Resultado`. Nada se envía sin aprobación humana.
- Todo cambio debe dejar `pytest -q` y `python -m validador.demo` funcionando.
- Las credenciales van en variables de entorno. No las escribas en código ni en pruebas.

## Tareas frecuentes

**Agregar la plantilla de un operador.** Sigue `plantillas_operador/README.md`: agrega una
`Plantilla` en `src/validador/lectura/plantillas.py` y una prueba con un texto ficticio que
imite el formato. No guardes el PDF real en el repositorio.

**Diagnosticar un error.** Pide el código de error (L-01, L-03, I-01, I-03, R-01, R-02, R-03, S-01, A-02...) y busca su significado
en `docs/OPERACION.md`. Reproduce con un soporte ficticio antes de cambiar código.

**Cambiar una regla.** Los valores están en `config/reglas.yaml`. Si cambia la lógica, edita
`reglas.py` y agrega la prueba del caso nuevo en `tests/test_reglas.py`.

**Trabajar en el tablero o en la capa de Claude.** Sigue `docs/TABLERO.md`, fase por fase. El tablero
solo lee el contrato `tablero_AAAA-MM.json`; Claude solo explica o resume, con datos seudonimizados,
pasa por el verificador de cifras y siempre tiene texto de respaldo. Las pruebas usan un cliente
falso: nunca llaman a la API.

## Comandos

```bash
pip install -e ".[dev]"
pytest -q
python -m validador.demo
python -m validador.demo_auditoria
```
