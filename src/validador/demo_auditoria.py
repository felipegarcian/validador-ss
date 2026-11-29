"""Demo del registro de auditoría con datos ficticios:  python -m validador.demo_auditoria [carpeta]

Recorre octubre de 2026 con el adaptador de carpeta: planillas durante el mes, cierre, decisiones
sobre los correos y una planilla tardía. Se puede repetir: si nada cambió, no agrega hechos.
"""
from __future__ import annotations

import json
import sys
from datetime import date
from pathlib import Path

from . import auditoria, demo
from .adaptadores import carpeta_o365
from .esquema import Reglas
from .expectativas import cargar_base

APROBADOR = "Analista Ficticia <analista@ejemplo.com>"


def _recibir(raiz: Path, ident: str, texto: str, remitente: str, recibido: str) -> None:
    entrada = raiz / "01_Entrada"
    (entrada / f"{ident}.txt").write_text(texto, encoding="utf-8")
    (entrada / f"{ident}.json").write_text(json.dumps(
        {"remitente": remitente, "recibido": recibido, "asunto": "Seguridad Social octubre"}), encoding="utf-8")


def _decidir(raiz: Path) -> None:
    """Hace lo del Flujo 2: registra la decisión y mueve el borrador. No envía nada."""
    correos = raiz / "Correos"
    for borrador in sorted((correos / "pendientes").glob("*.json")):
        (correos / "aprobaciones" / borrador.name).write_text(json.dumps(
            {"decision": "Aprobado", "responsable": APROBADOR, "fecha": "2026-11-10T15:00:00-05:00",
             "comentarios": "Revisado con la planilla."}, ensure_ascii=False), encoding="utf-8")
        borrador.replace(correos / "enviados" / borrador.name)


def correr(raiz: Path) -> Path:
    raiz = carpeta_o365.preparar(raiz)
    carpeta = raiz / "Auditoria" / demo.PERIODO
    if (carpeta / "bitacora.jsonl").exists():
        carpeta_o365.procesar(raiz, demo.PERIODO, hoy=date(2026, 11, 12))
        return carpeta
    base = raiz / f"Base para SS {demo.PERIODO}.xlsx"
    if not base.exists():
        demo.generar(raiz)
    for c in json.loads((raiz / "buzon" / "correos.json").read_text(encoding="utf-8")):
        _recibir(raiz, Path(c["archivo"]).stem, (raiz / "buzon" / c["archivo"]).read_text(encoding="utf-8"),
                 c["remitente"], c["recibido"])
    carpeta_o365.procesar(raiz, demo.PERIODO, hoy=date(2026, 11, 5))     # durante el mes
    carpeta_o365.procesar(raiz, demo.PERIODO, hoy=date(2026, 11, 10))    # cierre v01
    _decidir(raiz)
    carpeta_o365.procesar(raiz, demo.PERIODO, hoy=date(2026, 11, 10))    # v02: todos los correos tienen decisión
    persona = cargar_base(base)["1000000012"]
    _recibir(raiz, "correo_tardio", demo.texto_suaporte(
        persona.nombre, persona.cedula, Reglas().ibc_requerido(persona), planilla="70000012"),
        persona.correo or persona.nombre, "2026-11-12T09:00:00")
    carpeta_o365.procesar(raiz, demo.PERIODO, hoy=date(2026, 11, 12))    # v03: NO ENVIÓ → OK
    return carpeta


def main() -> None:
    carpeta = correr(Path(sys.argv[1] if len(sys.argv) > 1 else "demo_salida/auditoria"))
    eventos, cadena, archivos = auditoria.verificar(carpeta)
    cierres = [e["datos"]["ruta"] for e in eventos if e["evento"] == "CIERRE SELLADO"]
    print(f"Hechos registrados: {len(eventos)}")
    print(f"Evidencias: {sum(e['evento'] == 'EVIDENCIA' for e in eventos)}")
    print(f"Cierres sellados: {', '.join(cierres)}")
    print(f"Comprobación: {'; '.join(cadena + archivos) or 'sin cambios'}")
    print(f"Consulta: {carpeta / f'Registro_auditoria_{demo.PERIODO}.xlsx'}")


if __name__ == "__main__":
    main()
