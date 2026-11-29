"""Registro de auditoría: continuo durante el mes, con evidencias y cierres sellados. Datos ficticios."""
import io
import json
import re
import sys
from datetime import date
from pathlib import Path

import pytest
from openpyxl import load_workbook

import validador
from validador import auditoria, demo, demo_auditoria
from validador.adaptadores import carpeta_o365
from validador.esquema import Reglas
from validador.expectativas import cargar_base, totales_de_base
from validador.salidas import excel_maestro

DURANTE, DESPUES = date(2026, 11, 5), date(2026, 11, 10)
BASE = "Base para SS 2026-10.xlsx"


@pytest.fixture
def raiz(tmp_path):
    demo.generar(tmp_path)
    return carpeta_o365.preparar(tmp_path)


def _correo(raiz, ident, texto, remitente="prestador01@ejemplo.com", asunto="Seguridad Social octubre",
            recibido="2026-11-04T09:00:00"):
    (raiz / "01_Entrada" / f"{ident}.txt").write_text(texto, encoding="utf-8")
    (raiz / "01_Entrada" / f"{ident}.json").write_text(json.dumps(
        {"remitente": remitente, "recibido": recibido, "asunto": asunto}), encoding="utf-8")


def _planilla(raiz, ident, n=1, menos=0, **kw):
    p = cargar_base(raiz / BASE)[str(1_000_000_000 + n)]
    _correo(raiz, ident, demo.texto_suaporte(p.nombre, p.cedula, Reglas().ibc_requerido(p) - menos, **kw), p.correo)


def _procesar(raiz, hoy=DURANTE):
    return carpeta_o365.procesar(raiz, "2026-10", hoy=hoy)


def _carpeta(raiz):
    return raiz / "Auditoria" / "2026-10"


def _hechos(raiz, evento=None):
    eventos, problemas = auditoria.leer(_carpeta(raiz) / "bitacora.jsonl")
    assert not problemas
    return [e for e in eventos if evento in (None, e["evento"])]


def _excel(raiz, nombre="Registro_auditoria_2026-10.xlsx"):
    return load_workbook(_carpeta(raiz) / nombre)


def _filas(hoja):
    columnas = [c.value for c in hoja[1]]
    return [dict(zip(columnas, fila)) for fila in hoja.iter_rows(min_row=2)]


def _controles(raiz):
    return {f["Control"].value: (f["Resultado"].value, f["Detalle"].value) for f in _filas(_excel(raiz)["Controles"])}


# --- Durante el mes ---


def test_todo_queda_registrado_desde_el_primer_dia(raiz):
    s = _procesar(raiz)
    assert s["cierre"] == "abierto" and s["auditoria"]["estado"] == "al día" and not s["errores"]
    assert [e["evento"] for e in _hechos(raiz)[:2]] == ["INICIO", "VERSIÓN DEL MOTOR"]
    assert len(_hechos(raiz, "ESTADO")) == 14
    assert not list(_carpeta(raiz).glob("Cierre_*"))

    _planilla(raiz, "a1")
    _procesar(raiz)
    estado = _hechos(raiz, "ESTADO")[-1]
    assert estado["detalle"].startswith("ESPERADO → OK") and estado["cedula"] == "1000000001"
    assert estado["datos"]["evidencias"] == [_hechos(raiz, "ENTREGA")[-1]["datos"]["planilla"]]
    tipos = {e["datos"]["tipo"] for e in _hechos(raiz, "EVIDENCIA")}
    assert tipos == {"Base del mes", "Planilla", "Datos del correo"}


def test_si_nada_cambia_no_agrega_hechos_y_lo_anterior_no_se_reescribe(raiz):
    _planilla(raiz, "a1")
    _procesar(raiz)
    ruta = _carpeta(raiz) / "bitacora.jsonl"
    antes = ruta.read_bytes()
    consulta = _carpeta(raiz) / "Registro_auditoria_2026-10.xlsx"
    fecha = consulta.stat().st_mtime_ns
    _procesar(raiz)
    assert ruta.read_bytes() == antes and consulta.stat().st_mtime_ns == fecha

    _planilla(raiz, "a2", n=2)
    _procesar(raiz)
    assert ruta.read_bytes().startswith(antes) and len(ruta.read_bytes()) > len(antes)


def test_el_excel_abre_la_evidencia_de_cada_persona(raiz):
    _planilla(raiz, "a1")
    _procesar(raiz)
    excel = _excel(raiz)
    assert excel.sheetnames == ["Inicio", "Controles", "Personas", "Bitácora", "Evidencias", "Correos",
                                "Parámetros", "Cierres"]
    persona = next(f for f in _filas(excel["Personas"]) if f["Cédula"].value == "1000000001")
    copia = _carpeta(raiz) / persona["Abrir planilla"].hyperlink.target
    assert copia.read_bytes() == (raiz / "02_Procesados" / "a1.txt").read_bytes()
    assert excel["Personas"].auto_filter.ref and excel["Bitácora"].freeze_panes == "A2"
    for hoja in excel:
        for fila in hoja.iter_rows():
            for celda in fila:
                if celda.hyperlink:
                    assert (_carpeta(raiz) / celda.hyperlink.target).is_file()


def test_la_evidencia_sobrevive_si_cambian_la_base_o_el_archivo_original(raiz):
    _planilla(raiz, "a1")
    _procesar(raiz)
    original = (raiz / BASE).read_bytes()
    libro = load_workbook(raiz / BASE)
    libro.worksheets[0]["G3"] = 9_000_000
    libro.save(raiz / BASE)
    _procesar(raiz)
    bases = [e["datos"] for e in _hechos(raiz, "EVIDENCIA") if e["datos"]["tipo"] == "Base del mes"]
    assert len(bases) == 2 and (_carpeta(raiz) / bases[0]["ruta"]).read_bytes() == original
    assert _hechos(raiz, "ESTADO")[-1]["detalle"].startswith("OK → PENDIENTE AJUSTE")
    assert auditoria.verificar(_carpeta(raiz))[1:] == ([], [])


def test_un_pdf_danado_sin_dueno_tambien_queda(raiz, monkeypatch):
    monkeypatch.setattr(carpeta_o365, "abrir_con_clave", lambda *_: (None, None))
    _correo(raiz, "a1", "", "desconocido@otro.example")
    (raiz / "01_Entrada" / "a1.txt").unlink()
    (raiz / "01_Entrada" / "a1.pdf").write_bytes(b"archivo cortado")
    _procesar(raiz)
    entrega = _hechos(raiz, "ENTREGA")[0]
    assert entrega["datos"]["codigo_error"] == "L-02" and "No se sabe de quién es" in entrega["detalle"]
    fila = next(f for f in _filas(_excel(raiz)["Evidencias"]) if f["Tipo"].value == "Planilla")
    assert fila["Remitente"].value == "desconocido@otro.example"
    assert _controles(raiz)["Todas las entregas tienen dueño"][0] == "REVISAR"


def test_el_paso_por_claude_deja_el_paquete_y_la_respuesta(raiz):
    _correo(raiz, "a1", "formato nuevo\nDocumento CC 1000000001")
    _procesar(raiz)
    (raiz / "03_Por_revisar" / "a1" / "respuesta_claude.txt").write_text("no copié nada", encoding="utf-8")
    _procesar(raiz)
    nombres = {e["datos"]["nombre"] for e in _hechos(raiz, "EVIDENCIA") if e["datos"]["tipo"] == "Lectura asistida"}
    assert nombres == {"a1/paquete_claude.txt", "a1/respuesta_claude.txt", "a1/problemas.txt"}


def test_una_entrega_que_desaparece_queda_como_retirada_y_se_conserva_su_copia(raiz):
    _planilla(raiz, "a1")
    _procesar(raiz)
    for p in (raiz / "02_Procesados").glob("a1.*"):
        p.unlink()
    _procesar(raiz)
    retirada = _hechos(raiz, "ENTREGA RETIRADA")[0]["datos"]
    ruta = next(e["datos"]["ruta"] for e in _hechos(raiz, "EVIDENCIA") if e["datos"]["id"] == retirada["planilla"])
    assert (_carpeta(raiz) / ruta).is_file()
    assert _hechos(raiz, "ESTADO")[-1]["detalle"].startswith("OK → ESPERADO")


def test_un_error_queda_como_incidencia_y_no_retira_la_entrega(raiz, monkeypatch):
    _planilla(raiz, "a1")
    _procesar(raiz)

    def falla(*_):
        raise OSError("archivo ocupado")

    with monkeypatch.context() as m:
        m.setattr(carpeta_o365, "_texto", falla)
        _procesar(raiz)
    assert "archivo ocupado" in _hechos(raiz, "INCIDENCIA")[0]["detalle"]
    assert not _hechos(raiz, "ENTREGA RETIRADA")
    _procesar(raiz)
    assert _hechos(raiz, "INCIDENCIA")[-1]["datos"] == []


def test_si_una_salida_esta_abierta_el_registro_sigue(raiz, monkeypatch):
    def abierto(_, ruta):
        raise PermissionError(13, "ocupado", str(ruta))

    _planilla(raiz, "a1")
    monkeypatch.setattr(excel_maestro, "escribir", abierto)
    s = _procesar(raiz, DESPUES)
    assert [e["codigo"] for e in s["errores"]] == ["S-02"] and s["habilitados"] == 1
    assert _hechos(raiz, "ENTREGA") and not _hechos(raiz, "CIERRE SELLADO")  # no se sella sin las salidas


def test_si_el_excel_de_consulta_esta_abierto_se_actualiza_despues(raiz, monkeypatch):
    _procesar(raiz)
    escribir = auditoria.escribir_seguro

    def abierto(ruta, datos):
        if ruta.name.startswith("Registro_"):
            raise PermissionError(13, "ocupado", str(ruta))
        escribir(ruta, datos)

    _planilla(raiz, "a1")
    with monkeypatch.context() as m:
        m.setattr(auditoria, "escribir_seguro", abierto)
        s = _procesar(raiz)
    assert "se actualizará después" in s["auditoria"]["estado"] and _hechos(raiz, "ENTREGA")
    _procesar(raiz)  # sin hechos nuevos, pero el Excel quedó atrasado
    assert _filas(_excel(raiz)["Personas"])[0]["Estado"].value == "OK"


def test_lo_que_escribe_un_tercero_no_rompe_ni_se_ejecuta(raiz):
    _correo(raiz, "a1", "formato nuevo", '=HYPERLINK("http://x.example") \x07\ud83d')
    for _ in range(2):
        assert not _procesar(raiz)["errores"]
    excel = _excel(raiz)
    assert not [c for h in excel for f in h.iter_rows() for c in f if c.data_type == "f"]
    remitentes = [f["Remitente"].value or "" for f in _filas(excel["Evidencias"])]
    assert any(r.startswith("=HYPERLINK") for r in remitentes)


def test_la_cedula_de_un_correo_no_define_la_ruta(raiz):
    (raiz / "Correos" / "pendientes" / "x-7_4-2026-10.json").write_text(
        json.dumps({"cedula": "../../../fuera", "causal": "7.4"}), encoding="utf-8")
    assert not _procesar(raiz)["errores"]
    ruta = next(e["datos"]["ruta"] for e in _hechos(raiz, "EVIDENCIA") if e["datos"]["tipo"] == "Correo")
    assert re.fullmatch(r"evidencias/correos/x-7_4-2026-10_[0-9a-f]{12}\.json", ruta)


def test_cada_mes_tiene_su_registro(raiz):
    _procesar(raiz)
    antes = (_carpeta(raiz) / "bitacora.jsonl").read_bytes()
    carpeta_o365.procesar(raiz, "2026-11", hoy=date(2026, 12, 2))
    assert (raiz / "Auditoria" / "2026-11" / "bitacora.jsonl").exists()
    assert (_carpeta(raiz) / "bitacora.jsonl").read_bytes() == antes


# --- Controles ---


REPETIDAS = "Ninguna planilla sustenta dos pagos ni se suma dos veces"


def test_reenviar_la_misma_planilla_no_la_suma_y_guarda_las_dos_entregas(raiz):
    _planilla(raiz, "a1", menos=200_000)
    _procesar(raiz)
    _planilla(raiz, "a2", menos=200_000)
    for _ in range(2):
        _procesar(raiz)
    estados = [e["datos"] for e in _hechos(raiz, "ESTADO") if e["cedula"] == "1000000001"]
    assert [e["estado"] for e in estados] == ["PENDIENTE AJUSTE"]
    assert len(estados[0]["evidencias"]) == 1 and not estados[0]["habilita"]
    primera, segunda = _hechos(raiz, "ENTREGA")
    assert "repetida" in segunda["datos"]["motivo"] and "repetida" not in primera["datos"]["motivo"]
    assert primera["datos"]["planilla"] != segunda["datos"]["planilla"]
    assert (_carpeta(raiz) / "evidencias" / "planillas").is_dir()
    assert len(list((_carpeta(raiz) / "evidencias" / "planillas").iterdir())) == 2
    assert _controles(raiz)[REPETIDAS][0] == "CUMPLE"


def test_en_r03_quedan_todas_las_planillas_para_compararlas(raiz):
    _planilla(raiz, "a1", menos=200_000)
    _planilla(raiz, "a2", menos=100_000)  # mismo número, otro valor
    _procesar(raiz)
    estado = [e["datos"] for e in _hechos(raiz, "ESTADO") if e["cedula"] == "1000000001"][-1]
    assert (estado["estado"], estado["codigo_error"], estado["habilita"]) == ("REVISIÓN MANUAL", "R-03", False)
    assert estado["evidencias"] == [e["datos"]["planilla"] for e in _hechos(raiz, "ENTREGA")]
    assert _controles(raiz)["No hay casos en revisión manual"][0] == "REVISAR"


def test_la_misma_planilla_para_dos_personas_se_marca_para_revisar(raiz):
    _planilla(raiz, "a1", n=1)
    _planilla(raiz, "a2", n=2)  # otra persona, con el mismo número de planilla
    _procesar(raiz)
    resultado, detalle = _controles(raiz)[REPETIDAS]
    assert resultado == "REVISAR" and "1000000001" in detalle and "1000000002" in detalle


def test_un_ajuste_real_guarda_las_dos_planillas_sin_aviso(raiz):
    _planilla(raiz, "a1", menos=200_000, planilla="70000001")
    p = cargar_base(raiz / BASE)["1000000001"]
    _correo(raiz, "a2", demo.texto_suaporte(p.nombre, p.cedula, 200_000, planilla="70000002"), p.correo)
    _procesar(raiz)
    estado = next(e["datos"] for e in _hechos(raiz, "ESTADO") if e["cedula"] == "1000000001")
    assert estado["estado"] == "AJUSTADO" and len(estado["evidencias"]) == 2
    assert _controles(raiz)[REPETIDAS][0] == "CUMPLE"


def test_una_cedula_repetida_en_la_base_no_cuadra(raiz):
    libro = load_workbook(raiz / BASE)
    hoja = libro.worksheets[0]
    hoja.append([c.value for c in hoja[3]])
    libro.save(raiz / BASE)
    assert totales_de_base(raiz / BASE)["filas"] == 15
    _procesar(raiz)
    c = _controles(raiz)
    assert c["Todas las filas de la Base están en el registro"][0] == "REVISAR"
    assert c["Los honorarios del registro suman lo mismo que la Base"][0] == "REVISAR"


@pytest.mark.parametrize("decision, resultado", [("Aprobado", "CUMPLE"), ("Rechazado", "REVISAR"), (None, "REVISAR")])
def test_un_correo_enviado_necesita_una_aprobacion_con_responsable(raiz, decision, resultado):
    _planilla(raiz, "a1", menos=200_000)
    _procesar(raiz)
    nombre = "1000000001-7_3-2026-10.json"
    if decision:
        (raiz / "Correos" / "aprobaciones" / nombre).write_text(json.dumps(
            {"decision": decision, "responsable": "Analista Ficticia", "fecha": "2026-11-06"}), encoding="utf-8")
    (raiz / "Correos" / "pendientes" / nombre).replace(raiz / "Correos" / "enviados" / nombre)
    _procesar(raiz)
    assert _hechos(raiz, "CORREO")[-1]["datos"]["estado"] == "enviados"
    nombre_control = "Cada correo enviado o rechazado tiene su decisión, responsable y fecha"
    assert _controles(raiz)[nombre_control][0] == resultado


# --- Cierre ---


def test_el_cierre_se_sella_una_vez_y_una_planilla_tardia_crea_otra_version(raiz):
    _procesar(raiz, DESPUES)
    v1 = (_carpeta(raiz) / "Cierre_2026-10_v01.xlsx").read_bytes()
    _procesar(raiz, date(2026, 11, 20))
    assert len(_hechos(raiz, "CIERRE SELLADO")) == 1

    _planilla(raiz, "a1")
    _procesar(raiz, date(2026, 11, 20))
    sellos = _hechos(raiz, "CIERRE SELLADO")
    assert [s["datos"]["version"] for s in sellos] == [1, 2]
    assert (_carpeta(raiz) / "Cierre_2026-10_v01.xlsx").read_bytes() == v1
    acta = load_workbook(io.BytesIO(v1))["Acta de cierre"]
    textos = [c.value for f in acta.iter_rows() for c in f if c.value]
    assert sellos[0]["datos"]["huella_acta"] in textos and "Revisó: Contabilidad" in textos
    salidas = {e["datos"]["nombre"] for e in _hechos(raiz, "EVIDENCIA") if e["datos"]["tipo"] == "Salida del cierre"}
    assert salidas == {"Control_SS_2026-10.xlsx", "Base para SS 2026-10 (diligenciada).xlsx"}


def test_un_cierre_aplazado_queda_en_la_bitacora_pero_no_se_sella(raiz):
    (raiz / "01_Entrada" / "a1.pdf").write_text("x", encoding="utf-8")
    _procesar(raiz, DESPUES)
    assert _hechos(raiz, "CIERRE")[-1]["datos"].startswith("aplazado")
    assert not _hechos(raiz, "CIERRE SELLADO")


def test_las_decisiones_crean_una_sola_version_cuando_ya_estan_todas(tmp_path):
    carpeta = demo_auditoria.correr(tmp_path)
    assert [p.name[-8:-5] for p in sorted(carpeta.glob("Cierre_*.xlsx"))] == ["v01", "v02", "v03"]
    antes = (carpeta / "bitacora.jsonl").read_bytes()
    demo_auditoria.correr(tmp_path)  # se puede repetir
    assert (carpeta / "bitacora.jsonl").read_bytes() == antes
    assert auditoria.verificar(carpeta)[1:] == ([], [])


# --- Comprobación ---


def _cambiar_linea(ruta):
    lineas = ruta.read_bytes().split(b"\n")
    lineas[3] = lineas[3].replace(b"2026", b"2025", 1)
    ruta.write_bytes(b"\n".join(lineas))


def _quitar_linea(ruta):
    lineas = ruta.read_bytes().split(b"\n")
    ruta.write_bytes(b"\n".join(lineas[:3] + lineas[4:]))


@pytest.mark.parametrize("alterar", [_cambiar_linea, _quitar_linea, lambda r: r.write_bytes(r.read_bytes()[:-5]),
                                     lambda r: r.write_bytes(b""), lambda r: r.unlink()])
def test_si_la_bitacora_cambia_se_avisa_y_no_se_toca(raiz, alterar):
    _procesar(raiz)
    ruta = _carpeta(raiz) / "bitacora.jsonl"
    alterar(ruta)
    alterada = ruta.read_bytes() if ruta.exists() else None
    _planilla(raiz, "a1")
    s = _procesar(raiz, DESPUES)
    assert s["errores"][0]["codigo"] == "A-02" and s["auditoria"]["estado"].startswith("detenida")
    assert (ruta.read_bytes() if ruta.exists() else None) == alterada
    assert s["estados"]["OK"] == 1  # el proceso del mes sigue


@pytest.mark.parametrize("borrar", [True, False])
def test_si_una_evidencia_cambia_se_avisa_se_anota_y_no_se_sella(raiz, borrar):
    _planilla(raiz, "a1")
    _procesar(raiz)
    copia = next((_carpeta(raiz) / "evidencias" / "planillas").iterdir())
    if borrar:
        copia.unlink()
    else:
        copia.write_text("otra cosa", encoding="utf-8")
    s = _procesar(raiz, DESPUES)
    assert [e["codigo"] for e in s["errores"]] == ["A-02"]
    assert "A-02" in _hechos(raiz, "INCIDENCIA")[-1]["detalle"] and not _hechos(raiz, "CIERRE SELLADO")


def test_el_comando_comprueba_la_carpeta_y_la_huella_del_acta(raiz, monkeypatch, capsys):
    _procesar(raiz, DESPUES)
    huella = _hechos(raiz, "CIERRE SELLADO")[0]["datos"]["huella_acta"]

    def comando(*args):
        monkeypatch.setattr(sys, "argv", ["auditoria", *map(str, args)])
        return auditoria.main(), capsys.readouterr().out

    codigo, texto = comando(_carpeta(raiz), "--huella", huella)
    assert codigo == 0 and "cierre v01" in texto and "Sin cambios" in texto
    assert comando(_carpeta(raiz), "--huella", "0" * 64)[0] == 1
    assert comando(raiz / "no_existe")[0] == 1
    with (_carpeta(raiz) / "Cierre_2026-10_v01.xlsx").open("ab") as f:
        f.write(b"x")
    codigo, texto = comando(_carpeta(raiz))
    assert codigo == 1 and "Cierre v01: cambió" in texto


def test_la_version_del_motor_es_la_del_paquete():
    proyecto = (Path(__file__).parents[1] / "pyproject.toml").read_text(encoding="utf-8")
    assert re.search(r'^version = "(.+)"$', proyecto, re.M)[1] == validador.__version__
