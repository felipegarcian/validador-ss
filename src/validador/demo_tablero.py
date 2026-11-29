"""Demo del tablero con volumen realista:  python -m validador.demo_tablero [carpeta] [--abrir]

Tres meses ficticios de 68 prestadores: agosto y septiembre cerrados, y octubre en curso, visto
el 5 de noviembre. Aquí solo se inventan las planillas; los estados, las cifras, los correos y
los indicadores los calcula el motor. Ningún nombre, cédula ni valor es de una persona real.
"""
from __future__ import annotations

import argparse
import webbrowser
from datetime import date, datetime
from pathlib import Path

from . import calendario
from .conciliacion import Mes
from .esquema import Expectativa, Soporte
from .salidas import tablero, visor

PERSONAS = 68
SIN_HONORARIOS = {22, 59}
ESPECIAL = 33

# Persona -> caso sembrado. Quien no aparece paga exacto y a tiempo.
OCTUBRE = {
    **dict.fromkeys((3, 8, 10, 15, 17, 19, 23, 26, 29, 31, 36, 38, 42, 45, 49, 52, 57, 63, 66), "no_envia"),
    **dict.fromkeys((7, 61, 68), "falta"), **dict.fromkeys((40, 47), "otro_periodo"), 54: "sin_pagar",
    12: "cotizante", 25: "clave", **dict.fromkeys((5, 20, 34, 50), "ajustado"),
    **dict.fromkeys((2, 14, 28, 44, 60), "de_mas"), **dict.fromkeys((9, 41), "riesgo"),
}
SEPTIEMBRE = {
    **dict.fromkeys((10, 31, 57), "no_envia"), **dict.fromkeys((7, 40), "falta"), 54: "otro_periodo",
    12: "cotizante", **dict.fromkeys((5, 20, 61), "ajustado"), **dict.fromkeys((2, 14, 28, 60), "de_mas"),
    **dict.fromkeys((8, 17, 23, 36, 45, 63), "tarde"), 9: "riesgo",
}
AGOSTO = {
    **dict.fromkeys((3, 10, 31, 42, 57), "no_envia"), **dict.fromkeys((7, 47, 61), "falta"), 40: "otro_periodo",
    54: "sin_pagar", 12: "cotizante", **dict.fromkeys((5, 34), "ajustado"), **dict.fromkeys((2, 28, 44), "de_mas"),
    **dict.fromkeys((8, 15, 17, 19, 23, 26, 36, 45, 63, 66), "tarde"), 9: "riesgo",
}


def _base(i: int) -> int:
    if i in SIN_HONORARIOS:
        return 0
    if i == ESPECIAL:
        return 1_050_000
    return 3_700_000 if i == 7 else 4_500_000 + (i * 37 % 23) * 250_000


def _personas() -> dict[str, Expectativa]:
    personas = {}
    for i in range(1, PERSONAS + 1):
        cedula = str(1_000_000_000 + i)
        personas[cedula] = Expectativa(
            cedula=cedula, nombre=f"Persona {i:02d}", base_rtte=_base(i), riesgo="II", especial=i == ESPECIAL,
            correo=None if i == 17 else f"persona{i:02d}@ejemplo.com")
    return personas


def construir_mes(periodo: str, casos: dict[int, str], hoy: date) -> Mes:
    mes = Mes(periodo=periodo, expectativas=_personas())
    anio, numero = calendario.mes_siguiente(periodo)
    for i, (cedula, exp) in enumerate(mes.expectativas.items(), start=1):
        caso = casos.get(i)
        requerido = mes.reglas.ibc_requerido(exp)
        if requerido is None or caso == "no_envia":
            continue
        recibido = date(anio, numero, 15) if caso == "tarde" else date(anio, numero, 3 + i % 3)
        if caso == "clave":
            mes.recibir_sin_abrir(exp.nombre, exp.correo or "", recibido, f"planilla_{i:02d}.pdf")
            continue
        ibc = {"falta": requerido - (85_000 if i == 7 else 60_000 + i * 1_000),
               "ajustado": requerido - 150_000, "de_mas": requerido + 120_000}.get(caso, requerido)
        soporte = Soporte(
            cedula=cedula, nombre=exp.nombre, pagado=caso != "sin_pagar", tipo_planilla="I",
            periodo=f"{anio}-{numero:02d}" if caso == "otro_periodo" else periodo,
            tipo_empresa="INDEPENDIENTE", tipo_cotizante="03" if caso == "cotizante" else "59",
            ibc_pension=ibc, ibc_salud=ibc, ibc_riesgos=ibc, tarifa_arl=0.522 if caso == "riesgo" else 1.044,
            fecha_pago=date(anio, numero, 2), operador="SuAporte" if i % 4 else "Compensar",
            numero_planilla=str(70_000_000 + i), origen_lectura="ia" if i % 16 == 0 else "plantilla")
        mes.recibir(soporte, recibido, exp.nombre)
        if caso == "ajustado":
            resto = soporte.model_copy(update={  # otra planilla, con su propio número
                "ibc_pension": 150_000, "ibc_salud": 150_000, "ibc_riesgos": 150_000,
                "numero_planilla": str(71_000_000 + i)})
            mes.recibir(resto, date(anio, numero, 5), exp.nombre, es_ajuste=True)
    if hoy > mes.fecha_limite:
        mes.cerrar_corte(mes.fecha_limite)
    return mes


def generar(raiz: str | Path) -> Path:
    """Escribe los tres JSON y el visor con los tres meses. Devuelve la ruta del visor."""
    raiz = Path(raiz)
    for periodo, casos, hoy in (("2026-08", AGOSTO, date(2026, 9, 30)), ("2026-09", SEPTIEMBRE, date(2026, 10, 30)),
                                ("2026-10", OCTUBRE, date(2026, 11, 5))):
        ultimo = tablero.escribir(construir_mes(periodo, casos, hoy), raiz / f"tablero_{periodo}.json",
                                  generado=datetime(hoy.year, hoy.month, hoy.day, 8))
    return visor.escribir(ultimo)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Demo del tablero Inspector Pila con datos ficticios.")
    p.add_argument("carpeta", nargs="?", default="demo_salida/tablero")
    p.add_argument("--abrir", action="store_true", help="abrir el tablero en el navegador")
    a = p.parse_args(argv)
    destino = generar(a.carpeta)
    print(f"Tablero en: {destino}")
    if a.abrir:
        webbrowser.open(destino.resolve().as_uri())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
