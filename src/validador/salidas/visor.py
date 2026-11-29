"""Tablero local Inspector Pila: una página HTML que muestra los tablero_AAAA-MM.json sin Office 365.

Sirve para revisar el tablero en un equipo antes de montar SharePoint (docs/TABLERO.md, Fase 2).
Como el tablero de verdad, solo muestra: no calcula estados ni cifras del proceso; da formato a
lo que trae el JSON y compara las cifras de un borrador editado con las del original. No envía
correos ni guarda los cambios.

La página es un solo archivo, sin conexión a internet: los datos y el logo van incrustados. La
interfaz está en recursos/visor.html. Trae nombres y cédulas, y sus pestañas no son permisos:
se guarda con los mismos cuidados que el JSON y no se comparte.

Uso:  python -m validador.salidas.visor <tablero_AAAA-MM.json> [--salida visor.html] [--abrir]

Los demás tablero_*.json de la misma carpeta se incluyen como histórico (--solo los omite).
"""
from __future__ import annotations

import argparse
import base64
import json
import re
import webbrowser
from pathlib import Path

from .tablero import VERSION

RECURSOS = Path(__file__).with_name("recursos")


def html(meses: list[dict]) -> str:
    """La página con los meses incrustados, en el orden recibido; el primero es el que se abre.

    Se escapa todo `<` para que ningún dato pueda cerrar el <script> ni abrir un comentario.
    """
    def imagen(nombre: str) -> str:
        return base64.b64encode((RECURSOS / nombre).read_bytes()).decode("ascii")

    partes = {"__LOGO__": imagen("inspector_pila.png"), "__ICONO__": imagen("icono.png"),
              "__DATOS__": json.dumps({"meses": meses}, ensure_ascii=False).replace("<", "\\u003c")}
    plantilla = (RECURSOS / "visor.html").read_text(encoding="utf-8")
    # Una sola pasada: si un dato trae el texto de un marcador, no se reemplaza.
    return re.sub("|".join(partes), lambda m: partes[m.group()], plantilla)


def _leer(ruta: Path) -> dict:
    datos = json.loads(ruta.read_text(encoding="utf-8"))
    version = datos.get("version") if isinstance(datos, dict) else None
    if version != VERSION:
        raise ValueError(f"{ruta.name} usa el contrato v{version} y el visor necesita el v{VERSION}. "
                         "Vuelve a procesar ese mes con el motor.")
    return datos


def cargar(ruta_json: str | Path, historico: bool = True) -> tuple[list[dict], list[str]]:
    """El mes pedido y, después, los otros de su carpeta del más reciente al más antiguo.

    Si un mes del histórico no se puede leer, se omite y se devuelve el aviso; el pedido es obligatorio.
    """
    ruta_json = Path(ruta_json)
    meses, avisos = [_leer(ruta_json)], []
    if historico:
        for otra in sorted(ruta_json.parent.glob("tablero_*.json"), reverse=True):
            if otra.resolve() == ruta_json.resolve():
                continue
            try:
                datos = _leer(otra)
            except (OSError, ValueError) as e:  # JSONDecodeError y UnicodeDecodeError son ValueError
                avisos.append(f"Se omitió {otra.name}: {e}")
                continue
            if all(datos["periodo"] != m["periodo"] for m in meses):
                meses.append(datos)
    return meses, avisos


def _guardar(meses: list[dict], ruta_json: Path, ruta_html: str | Path | None) -> Path:
    destino = Path(ruta_html) if ruta_html else ruta_json.with_name(f"visor_{meses[0]['periodo']}.html")
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_text(html(meses), encoding="utf-8")
    return destino


def escribir(ruta_json: str | Path, ruta_html: str | Path | None = None, historico: bool = True) -> Path:
    """Deja el visor junto al JSON (visor_AAAA-MM.html) o en `ruta_html`."""
    return _guardar(cargar(ruta_json, historico)[0], Path(ruta_json), ruta_html)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Tablero local Inspector Pila (HTML sin conexión).")
    p.add_argument("json", help="ruta a tablero_AAAA-MM.json")
    p.add_argument("--salida", help="ruta del HTML (por defecto, visor_AAAA-MM.html junto al JSON)")
    p.add_argument("--solo", action="store_true", help="no incluir los otros meses de la carpeta")
    p.add_argument("--abrir", action="store_true", help="abrir el visor en el navegador")
    a = p.parse_args(argv)
    try:
        meses, avisos = cargar(a.json, historico=not a.solo)
    except (OSError, ValueError) as e:
        p.error(str(e))
    destino = _guardar(meses, Path(a.json), a.salida)
    for aviso in avisos:
        print(aviso)
    print(f"Visor en: {destino}")
    if a.abrir:
        webbrowser.open(destino.resolve().as_uri())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
