"""Excel del registro de auditoría: la consulta al día y la copia sellada de cada cierre.

Todo sale de la bitácora (`auditoria.Libro`). Los enlaces son relativos: funcionan mientras el Excel
esté en la misma carpeta que `evidencias/`.
"""
from __future__ import annotations

import io
from typing import NamedTuple

from openpyxl import Workbook
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from .. import auditoria
from ..conciliacion import Mes
from ..esquema import Estado
from .correos import nombre_mes

TINTA, PAPEL = "16181D", "F2F3F7"
COLOR_RESULTADO = {"CUMPLE": "E8F7C7", "REVISAR": "FEF0E1"}
PESOS = '"$"#,##0'


class Enlace(NamedTuple):
    texto: str
    ruta: str


def _poner(celda, valor) -> None:
    ruta = valor.ruta if isinstance(valor, Enlace) else None
    if ruta:
        valor = valor.texto
    if isinstance(valor, (list, tuple)):
        valor = ", ".join(str(v) for v in valor)
    if isinstance(valor, bool):
        valor = "sí" if valor else "no"
    if valor is not None and not isinstance(valor, (int, float)):
        texto = str(valor).encode("utf-8", "replace").decode("utf-8")
        celda.value = ILLEGAL_CHARACTERS_RE.sub("", texto)[:32_000]
        # El asunto y el remitente los escribe un tercero: nunca se interpretan como fórmula.
        celda.data_type = "s"
    else:
        celda.value = valor
    if ruta:
        celda.hyperlink = ruta
        celda.font = Font(color="0563C1", underline="single")


def _tabla(libro: Workbook, titulo: str, columnas: list[tuple[str, int]], filas: list[list],
           montos: tuple[str, ...] = ()) -> None:
    hoja = libro.create_sheet(titulo)
    for c, (nombre, ancho) in enumerate(columnas, start=1):
        celda = hoja.cell(1, c, nombre)
        celda.font = Font(bold=True, color=PAPEL)
        celda.fill = PatternFill("solid", fgColor=TINTA)
        celda.alignment = Alignment(vertical="center", wrap_text=True)
        hoja.column_dimensions[get_column_letter(c)].width = ancho
    for f, fila in enumerate(filas, start=2):
        for c, valor in enumerate(fila, start=1):
            celda = hoja.cell(f, c)
            _poner(celda, valor)
            celda.alignment = Alignment(vertical="top", wrap_text=True)
            if columnas[c - 1][0] in montos:
                celda.number_format = PESOS
            if isinstance(valor, str) and valor in COLOR_RESULTADO:
                celda.fill = PatternFill("solid", fgColor=COLOR_RESULTADO[valor])
    hoja.freeze_panes = "A2"
    hoja.auto_filter.ref = f"A1:{get_column_letter(len(columnas))}{len(filas) + 1}"
    hoja.page_setup.orientation = "landscape"
    hoja.page_setup.fitToHeight = 0
    hoja.sheet_properties.pageSetUpPr.fitToPage = True
    hoja.print_title_rows = "1:1"


def _inicio(hoja, libro, mes: Mes, lista: list[dict], version: int | None) -> None:
    hoja.title = "Acta de cierre" if version else "Inicio"
    hoja.sheet_view.showGridLines = False
    hoja.column_dimensions["A"].width = 34
    for columna in "BCD":
        hoja.column_dimensions[columna].width = 26
    estados = libro.con("estado/")
    con_honorarios = [e for e in estados.values() if e["estado"] != Estado.SIN_HONORARIOS.value]
    habilitados = [e for e in con_honorarios if e["habilita"]]
    no_habilitados = [e for e in con_honorarios if not e["habilita"]]
    por_revisar = sum(c["resultado"] == "REVISAR" for c in lista)
    fila = 1

    def linea(texto, valor=None, *, titulo=False, formato=None) -> None:
        nonlocal fila
        a = hoja.cell(fila, 1)
        _poner(a, texto)
        if titulo:
            for c in range(1, 5):
                hoja.cell(fila, c).fill = PatternFill("solid", fgColor=TINTA)
            a.font = Font(bold=True, color=PAPEL, size=14 if fila == 1 else 11)
        elif valor is None:
            hoja.merge_cells(start_row=fila, end_row=fila, start_column=1, end_column=4)
            a.alignment = Alignment(wrap_text=True, vertical="top")
            hoja.row_dimensions[fila].height = 15 * (len(texto) // 95 + 1)
        else:
            a.font = Font(bold=True)
            b = hoja.cell(fila, 2)
            _poner(b, valor)
            hoja.merge_cells(start_row=fila, end_row=fila, start_column=2, end_column=4)
            b.alignment = Alignment(horizontal="left", wrap_text=True, vertical="top")
            if formato:
                b.number_format = formato
        fila += 1

    linea("Inspector Pila · " + ("Acta de cierre" if version else "Registro de auditoría"), titulo=True)
    linea("Periodo", nombre_mes(mes.periodo))
    if version:
        linea("Versión del cierre", f"v{version:02d}")
    linea("Actualizado", libro.eventos[-1]["registrado"])
    linea("Estado del mes", libro.actual["cierre"])
    linea("Fecha límite", mes.fecha_limite.strftime("%d/%m/%Y"))
    linea("Versión del motor", libro.actual["motor"])
    linea("Huella del registro (SHA-256)", libro.huella)
    fila += 1
    linea("Resumen", titulo=True)
    linea("Personas con honorarios", len(con_honorarios))
    linea("Pagos habilitados", len(habilitados))
    linea("Pagos no habilitados", len(no_habilitados))
    linea("Honorarios habilitados", sum(e["base_rtte"] or 0 for e in habilitados), formato=PESOS)
    linea("Honorarios no habilitados", sum(e["base_rtte"] or 0 for e in no_habilitados), formato=PESOS)
    linea("Evidencias guardadas", len(libro.con("evidencia/")))
    linea("Controles", f"{len(lista) - por_revisar} cumplen y {por_revisar} por revisar")
    fila += 1
    if not version:
        linea("Cómo encontrar una evidencia", titulo=True)
        for texto in ("Por persona: en «Personas», filtra por cédula o nombre y abre la planilla o el correo.",
                      "Por fecha o hecho: en «Bitácora» está todo lo que pasó, en orden, con su evidencia.",
                      "Por archivo: en «Evidencias» están todos los archivos, incluidas las entregas sin dueño.",
                      "Este Excel se regenera: no escribas aquí. Para firmar, usa el acta del último cierre."):
            linea(texto)
        return
    linea("Revisión y firma", titulo=True)
    linea("Este documento reúne la evidencia y los controles automáticos. No certifica las cuentas: lo hacen "
          "quienes firman, después de revisar los controles y los casos abiertos.")
    linea("Imprímelo o guárdalo como PDF para firmar. No lo modifiques: cambiaría su huella.")
    fila += 1
    borde = Border(*[Side(style="thin")] * 4)
    for c, texto in enumerate(("Responsable", "Nombre y cargo", "Fecha", "Firma"), start=1):
        celda = hoja.cell(fila, c, texto)
        celda.font, celda.border = Font(bold=True), borde
    for rol in ("Preparó: Gestión Humana", "Revisó: Contabilidad", "Aprobó: responsable autorizado"):
        fila += 1
        hoja.row_dimensions[fila].height = 36
        for c in range(1, 5):
            hoja.cell(fila, c, rol if c == 1 else None).border = borde
    hoja.print_area = f"A1:D{fila}"
    hoja.page_setup.fitToHeight = 1
    hoja.sheet_properties.pageSetUpPr.fitToPage = True


def libro(registro: "auditoria.Libro", mes: Mes, sin_asignar: int, version: int | None = None) -> bytes:
    """El Excel completo. Con `version`, la primera hoja es el acta de ese cierre."""
    por_codigo = {e["id"]: e for e in registro.con("evidencia/").values()}
    estados, entregas, correos = registro.con("estado/"), registro.con("entrega/"), registro.con("correo/")
    # También sirve para quien ya no está en la Base.
    nombres = {e["cedula"]: e["datos"]["nombre"] for e in registro.eventos if e["evento"] == "ESTADO"}

    def abrir(codigos: list[str], posicion: int = 0):
        if not -len(codigos) <= posicion < len(codigos):
            return None
        return Enlace(codigos[posicion], por_codigo[codigos[posicion]]["ruta"])

    lista = auditoria.controles(registro, mes, sin_asignar)
    excel = Workbook()
    _inicio(excel.active, registro, mes, lista, version)
    _tabla(excel, "Controles", [("Control", 46), ("Resultado", 12), ("Detalle", 90)],
           [[c["control"], c["resultado"], c["detalle"]] for c in lista])

    filas = []
    por_planilla = {e["planilla"]: e for e in entregas.values()}
    for cedula, e in estados.items():
        sustento = e["evidencias"]
        entrega = por_planilla.get(sustento[-1], {}) if sustento else {}
        suyos = [c for c in correos.values() if c["cedula"] == cedula]
        todas = [x for o in (*entregas.values(), *correos.values()) if o["cedula"] == cedula for x in o["evidencias"]]
        filas.append([
            cedula, e["nombre"], e["estado"], e["habilita"], e["base_rtte"], e["ibc_requerido"], e["ibc_pagado"],
            e["diferencia"], " ".join([e["motivo"], *e["observaciones"]]), entrega.get("recibido"),
            entrega.get("operador"), entrega.get("numero_planilla"), entrega.get("origen_lectura"),
            abrir(sustento), abrir(sustento, -1) if len(sustento) > 1 else None,
            "; ".join(f"{c['causal']}: {c['estado']}" for c in suyos),
            abrir(suyos[-1]["evidencias"]) if suyos else None, sorted(set(todas))])
    _tabla(excel, "Personas", [
        ("Cédula", 14), ("Nombre", 30), ("Estado", 20), ("Habilita pago", 10), ("Honorarios", 14),
        ("IBC requerido", 14), ("IBC pagado", 14), ("Diferencia", 13), ("Motivo", 44), ("Recibido", 12),
        ("Operador", 16), ("Planilla No.", 14), ("Lectura", 11), ("Abrir planilla", 12),
        ("Abrir último ajuste", 12), ("Correos", 22), ("Abrir correo", 12), ("Todas sus evidencias", 34)], filas,
        montos=("Honorarios", "IBC requerido", "IBC pagado", "Diferencia"))

    filas = []
    for h in registro.eventos:
        d = h["datos"] if isinstance(h["datos"], dict) else {}
        codigos = [d["id"]] if h["evento"] == "EVIDENCIA" else d.get("evidencias") or []
        filas.append([h["n"], h["registrado"].replace("T", " ")[:19], h["fecha"], h["cedula"],
                      nombres.get(h["cedula"], ""), h["evento"], h["detalle"], abrir(codigos), codigos[1:]])
    _tabla(excel, "Bitácora", [
        ("No.", 7), ("Registrado", 19), ("Fecha del hecho", 14), ("Cédula", 14), ("Nombre", 30), ("Evento", 20),
        ("Detalle", 80), ("Abrir evidencia", 12), ("Otras evidencias", 26)], filas)

    filas = []
    sustentan = {codigo for e in estados.values() for codigo in e["evidencias"]}
    for codigo, e in por_codigo.items():
        entrega = entregas.get(e["entrega"], {})
        cedula = entrega.get("cedula") or e["cedula"]
        filas.append([Enlace(codigo, e["ruta"]), e["tipo"], cedula, nombres.get(cedula, ""), entrega.get("recibido"),
                      entrega.get("remitente"), entrega.get("resultado"),
                      ("sí" if codigo in sustentan else "no") if e["tipo"] == "Planilla" else None,
                      "Ya no cuenta para este mes" if entrega and not entrega["cuenta"] else None,
                      e["nombre"], e["sha256"]])
    _tabla(excel, "Evidencias", [
        ("Abrir", 10), ("Tipo", 18), ("Cédula", 14), ("Nombre", 30), ("Recibido", 12), ("Remitente", 30),
        ("Resultado de la entrega", 20), ("Sustenta el estado actual", 12), ("Nota", 18), ("Archivo original", 40),
        ("SHA-256", 68)], filas)

    _tabla(excel, "Correos", [
        ("Cédula", 14), ("Nombre", 30), ("Causal", 8), ("Para", 30), ("Asunto", 44), ("Estado", 14), ("Decisión", 12),
        ("Responsable", 28), ("Fecha de la decisión", 22), ("Comentarios", 30), ("Abrir correo", 12),
        ("Abrir aprobación", 12)],
        [[c["cedula"], nombres.get(c["cedula"], ""), c["causal"], c["para"], c["asunto"], c["estado"], c["decision"],
          c["responsable"], c["fecha"], c["comentarios"], abrir(c["evidencias"]), abrir(c["evidencias"], 1)]
         for c in correos.values()])
    _tabla(excel, "Parámetros", [("Parámetro", 28), ("Valor", 40)],
           [[k, str(v)] for k, v in registro.actual["parametros"].items()])
    _tabla(excel, "Cierres", [("Versión", 9), ("Registrado", 20), ("Controles por revisar", 14),
                              ("Huella del acta", 68), ("Abrir", 28)],
           [[f"v{h['datos']['version']:02d}", h["registrado"].replace("T", " ")[:19], h["datos"]["por_revisar"],
             h["datos"]["huella_acta"], Enlace(h["datos"]["ruta"], h["datos"]["ruta"])]
            for h in registro.eventos if h["evento"] == "CIERRE SELLADO"])
    salida = io.BytesIO()
    excel.save(salida)
    return salida.getvalue()
