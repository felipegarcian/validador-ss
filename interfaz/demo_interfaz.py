"""Escenario de demostración de Inspector Pila: octubre 2026 en curso, visto el 5 de noviembre.

68 prestadores ficticios (nombres y cédulas inventados). Aquí solo se inventan la Base y las
planillas; los estados, las cifras, los correos y los indicadores los calcula el motor
(carpeta_o365.procesar), igual que con correos reales.

Línea de tiempo del demo:
- PREVIOS: llegaron el 3 y 4 de noviembre. Ya están procesados cuando se abre la app.
- EN VIVO: el primer correo que llega mientras se graba (sale la notificación).
- DEL DÍA: llegan en cascada; entre ellos, dos planillas de un formato que ningún operador
  conocido usa (carril 2: las lee Claude) y un ajuste que cambia un estado.
- Al final quedan 19 sin enviar, dentro del plazo (corte: lunes 9 de noviembre).
"""
from __future__ import annotations

import json
import shutil
from datetime import date, datetime
from pathlib import Path

from openpyxl import Workbook

from validador import demo as demo_felipe
from validador.adaptadores import carpeta_o365 as motor
from validador.reglas import Reglas

PERIODO = "2026-10"
HOY = date(2026, 11, 5)
PERSONAS = 68
SIN_HONORARIOS = {22, 59}
ESPECIAL = 33

NOMBRES = ["Andrés", "Camila", "Julián", "Valentina", "Santiago", "Daniela", "Felipe", "Laura", "Mateo", "Natalia",
           "Sebastián", "Carolina", "Juan Pablo", "Paula", "Alejandro", "Mariana", "David", "Sara", "Tomás", "Luisa",
           "Esteban", "Manuela", "Nicolás", "Juliana", "Simón", "Isabela", "Ricardo", "Ana María", "Diego", "Catalina",
           "Martín", "Lina", "Gabriel", "Verónica"]
APELLIDOS = ["Restrepo", "Ochoa", "Gómez", "Zapata", "Arango", "Mejía", "Villegas", "Cardona", "Henao", "Montoya",
             "Uribe", "Posada", "Echeverri", "Toro", "Salazar", "Jaramillo", "Correa", "Londoño", "Álvarez", "Vélez",
             "Giraldo", "Marín", "Osorio", "Duque", "Botero", "Escobar", "Ramírez", "Quintero", "Patiño", "Agudelo",
             "Castaño", "Rendón", "Sierra"]

# Persona -> caso sembrado. Quien no aparece paga exacto y a tiempo.
CASOS = {
    **dict.fromkeys((3, 8, 10, 15, 17, 19, 23, 26, 29, 31, 36, 38, 42, 45, 49, 52, 57, 63, 66), "no_envia"),
    **dict.fromkeys((7, 61, 68), "falta"), **dict.fromkeys((40, 47), "otro_periodo"), 54: "sin_pagar",
    12: "cotizante", **dict.fromkeys((5, 20), "ajustado"),
    **dict.fromkeys((2, 14, 28, 44, 60), "de_mas"), **dict.fromkeys((9, 41), "riesgo"),
    25: "nuevo_ok", 50: "nuevo_falta",
}
EN_VIVO = 1
# Orden de la cascada: el formato nuevo va pronto, para que Claude trabaje mientras llegan los demás.
DEL_DIA = [25, 4, 61, 6, 20, 11, 50, 13, 44, 16, 40, 18, 21, 9, 24, 54, 27]


def nombre(i: int) -> str:
    n = NOMBRES[(i * 7) % len(NOMBRES)]
    a1, a2 = APELLIDOS[(i * 5) % len(APELLIDOS)], APELLIDOS[(i * 7 + 3) % len(APELLIDOS)]
    return f"{n} {a1} {a2 if a2 != a1 else 'Ríos'}"


def correo(i: int) -> str | None:
    if i == 17:
        return None  # sin correo en la Base: el borrador pide completarlo a mano
    partes = nombre(i).lower().split()
    limpio = "".join(c for c in f"{partes[0]}.{partes[-2]}" if c.isalnum() or c == ".")
    return (limpio.translate(str.maketrans("áéíóúñ", "aeioun")) + "@ejemplo.com")


def cedula(i: int) -> str:
    return str(1_000_000_000 + i * 7_919)


def base_rtte(i: int) -> int:
    if i in SIN_HONORARIOS:
        return 0
    if i == ESPECIAL:
        return 1_050_000
    return 3_700_000 if i == 7 else 4_500_000 + (i * 37 % 23) * 250_000


def escribir_base(destino: Path) -> Path:
    """Base para SS con el formato que lee el motor (hoja OCTUBRE)."""
    libro = Workbook()
    hoja = libro.active
    hoja.title = "OCTUBRE"
    hoja["B1"], hoja["N1"] = "Lo que trae la base inicialmente", "Información que se diligencia despues del analisis"
    hoja.append([None, "ASESOR", "CÉDULA", "CORREO", "tipo de riesgo", "Especial", "BASE RTTE OCTUBRE 2026",
                 "IBC 40%", "PENSION ", "SALUD", "ARL RIESGO II", "TOTAL PAGO SEGURIDAD SOCIAL ", None,
                 "IBC PAGADO", "NUEVO  PENSION ", "NUEVO SALUD", "ESTADO"])
    for i in range(1, PERSONAS + 1):
        b = base_rtte(i)
        ibc = b * 0.4
        hoja.append([None, nombre(i), int(cedula(i)), correo(i), "II", "Especial" if i == ESPECIAL else None, b,
                     ibc, ibc * 0.16, ibc * 0.125, ibc * 0.01044, ibc * 0.29544])
    archivo = destino / f"Base para SS {PERIODO}.xlsx"
    libro.save(archivo)
    return archivo


def _requerido(i: int) -> int:
    return round(base_rtte(i) * 0.4) if i != ESPECIAL else Reglas().smmlv


def _pesos(v: int) -> str:
    return f"{v:,}".replace(",", ".")


def texto_formato_nuevo(i: int, ibc: int) -> str:
    """Una planilla de un operador que ninguna plantilla conoce (ficticio): va al carril 2."""
    return f"""PLANILLAYA S.A.S. · Operador de información ficticio
COMPROBANTE DE LIQUIDACIÓN DE APORTES — MODALIDAD INDEPENDIENTE
Ref. liquidación: PY-2026-{880_000 + i}
Cotizante: {nombre(i).upper()}    Identificación: CC {cedula(i)}
Dirección de correspondencia: Carrera 43A # 1 Sur - 100, Medellín
Correo: {correo(i) or 'sin correo'}   Celular: 3001234567

Mes que se cotiza (pensión): octubre de 2026      Mes de servicio (salud): noviembre de 2026
Clase de planilla: I   Cotizante tipo: 59   Subtipo: 00
Situación del pago: APROBADO Y PAGADO — fecha de recaudo 04/11/2026

Subsistema        Entidad                  Base de cotización     Tarifa    Valor
Pensión           Fondo ficticio Uno       {_pesos(ibc):>18}     16,000 %  {_pesos(round(ibc * .16, -2)):>10}
Salud             EPS ficticia Dos         {_pesos(ibc):>18}     12,500 %  {_pesos(round(ibc * .125, -2)):>10}
Riesgos lab.      ARL ficticia Tres        {_pesos(ibc):>18}      1,044 %  {_pesos(round(ibc * .01044, -2)):>10}
Intereses de mora: 0
VALOR TOTAL RECAUDADO: {_pesos(round(ibc * .16, -2) + round(ibc * .125, -2) + round(ibc * .01044, -2))}
"""


def planillas(i: int) -> list[tuple[str, str]]:
    """(asunto, texto) de cada correo que manda la persona i este mes."""
    caso, req, n = CASOS.get(i), _requerido(i), nombre(i)
    if caso == "no_envia" or i in SIN_HONORARIOS:
        return []
    if caso == "nuevo_ok":
        return [("Seguridad Social octubre", texto_formato_nuevo(i, req))]
    if caso == "nuevo_falta":
        return [("Seguridad Social octubre", texto_formato_nuevo(i, req - 210_000))]
    kw: dict = {"planilla": str(70_000_000 + i)}
    if caso == "falta":
        kw["ibc"] = req - (85_000 if i == 7 else 60_000 + i * 1_000)
    elif caso == "ajustado":
        kw["ibc"] = req - 150_000
    elif caso == "de_mas":
        kw["ibc"] = req + 120_000
    elif caso == "otro_periodo":
        kw["periodo"] = "2026-11"
    elif caso == "sin_pagar":
        kw["pagado"] = None
    elif caso == "cotizante":
        kw.update(tipo_cotizante="03", tarifa="0,000", ibc_salud=0, ibc_riesgos=0)
    elif caso == "riesgo":
        kw["tarifa"] = "0,522"
    kw.setdefault("ibc", req)
    salida = [("Seguridad Social octubre", demo_felipe.texto_suaporte(n, cedula(i), **kw))]
    if caso == "ajustado":
        salida.append(("Ajuste Seguridad Social octubre",
                       demo_felipe.texto_suaporte(n, cedula(i), ibc=150_000, planilla=str(71_000_000 + i))))
    return salida


def _soltar(buzon: Path, i: int, k: int, asunto: str, texto: str, recibido: datetime) -> str:
    ident = f"{recibido:%m%d%H%M%S}-{i:02d}{k}"
    entrada = buzon / "01_Entrada"
    (entrada / f"{ident}.txt").write_text(texto, encoding="utf-8")
    (entrada / f"{ident}.json").write_text(json.dumps({
        "remitente": nombre(i), "correo": correo(i) or "", "recibido": recibido.isoformat(timespec="seconds"),
        "asunto": f"{asunto} - {nombre(i)}", "archivo": f"{'Ajuste' if 'Ajuste' in asunto else 'Planilla'} octubre - {nombre(i)}.pdf",
    }, ensure_ascii=False), encoding="utf-8")
    return ident


def previos() -> list[int]:
    vivos = {EN_VIVO, *DEL_DIA}
    return [i for i in range(1, PERSONAS + 1) if planillas(i) and i not in vivos]


def preparar(buzon: Path) -> None:
    """Deja el buzón como estaba el 5 de noviembre a las 8 a. m.: Base + planillas de días anteriores."""
    if buzon.exists():
        shutil.rmtree(buzon)
    motor.preparar(buzon)
    escribir_base(buzon)
    for n, i in enumerate(previos()):
        for k, (asunto, texto) in enumerate(planillas(i)):
            dia = 3 + n % 2
            _soltar(buzon, i, k, asunto, texto, datetime(2026, 11, dia, 8 + n % 9, (n * 13) % 60))
    # Los ajustados mandan su primera planilla antes; el ajuste llega hoy en la cascada.
    for i in DEL_DIA:
        if CASOS.get(i) == "ajustado":
            asunto, texto = planillas(i)[0]
            _soltar(buzon, i, 0, asunto, texto, datetime(2026, 11, 4, 16, 20))


def pendientes_hoy(buzon: Path) -> list[tuple[int, int]]:
    """(persona, nro. de correo) que aún no han llegado hoy, en orden: primero EN_VIVO."""
    llegados = set()
    for carpeta in ("01_Entrada", "02_Procesados"):
        for meta in (buzon / carpeta).glob("*.json"):
            llegados.add(meta.stem.split("-")[-1])
    cola = []
    for i in [EN_VIVO, *DEL_DIA]:
        for k in range(len(planillas(i))):
            if CASOS.get(i) == "ajustado" and k == 0:
                continue
            if f"{i:02d}{k}" not in llegados:
                cola.append((i, k))
    return cola


def llega_uno(buzon: Path, hora: datetime | None = None) -> str | None:
    """Simula lo que hace Power Automate (Flujo 1) cuando entra un correo: deja planilla + ficha."""
    cola = pendientes_hoy(buzon)
    if not cola:
        return None
    i, k = cola[0]
    asunto, texto = planillas(i)[k]
    ahora = hora or datetime.combine(HOY, datetime.now().time()).replace(microsecond=0)
    _soltar(buzon, i, k, asunto, texto, ahora)
    return nombre(i)


APRENDIDO = 66  # alguien que aún no había enviado: manda su planilla en el formato que Claude ya enseñó


def llega_formato_aprendido(buzon: Path) -> str | None:
    """Después de que TI activa la plantilla: llega otra planilla de ese formato y se lee sin Claude."""
    for carpeta in ("01_Entrada", "02_Procesados"):
        if any(p.stem.endswith(f"-{APRENDIDO:02d}0") for p in (buzon / carpeta).glob("*.json")):
            return None
    ahora = datetime.combine(HOY, datetime.now().time()).replace(microsecond=0)
    _soltar(buzon, APRENDIDO, 0, "Seguridad Social octubre", texto_formato_nuevo(APRENDIDO, _requerido(APRENDIDO)), ahora)
    return nombre(APRENDIDO)
