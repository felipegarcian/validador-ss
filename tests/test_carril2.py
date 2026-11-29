"""Carril 2 asistido, plantillas YAML y adaptador de carpeta. Datos ficticios."""
import json
from datetime import date
from pathlib import Path

import pytest
from openpyxl import load_workbook

from validador import demo
from validador.adaptadores import carpeta_o365
from validador.esquema import Estado, Expectativa, Reglas
from validador.expectativas import cargar_base, periodo_de_base
from validador.lectura import carril2_asistido as c2
from validador.lectura.plantillas import cargar_plantillas_yaml, plantilla_desde_yaml
from validador.reglas import evaluar

EXP = Expectativa(cedula="1000000001", nombre="Ana María Gómez Prueba", base_rtte=6_000_000)
TEXTO_NUEVO = """OPERADOR NUEVO S.A.S · Planilla Integrada de Aportes
Aportante: ANA MARIA GOMEZ PRUEBA  Documento CC 1000000001
Dirección: Calle Falsa 123  Correo ana@ejemplo.com  Tel 3001234567
Periodo pensión: 2026-10   Estado: PAGADA el 04/11/2026
Tipo planilla I · Cotizante 59
IBC Pensión 2.400.000  IBC Salud 2.400.000  IBC ARL 2.400.000  Tarifa ARL 1,044
Total pagado $ 664.700
"""
RESPUESTA = """Aquí está:
```json
{"es_planilla": true, "pagado": true, "periodo": "2026-10", "tipo_planilla": "I",
 "tipo_empresa": null, "tipo_cotizante": "59", "ibc_pension": 2400000, "ibc_salud": "2.400.000",
 "ibc_riesgos": 2400000, "tarifa_arl": "1,044", "intereses_mora": 0, "fecha_pago": "2026-11-04",
 "operador": "Operador Nuevo", "numero_planilla": null}
```"""


def test_el_paquete_no_lleva_datos_personales_pero_si_los_valores():
    p = c2.generar_paquete(TEXTO_NUEVO, "2026-10", EXP, "C-001")
    for dato in ["1000000001", "ANA", "GOMEZ", "ana@ejemplo.com", "3001234567", "Calle Falsa"]:
        assert dato not in p
    assert "2.400.000" in p and "2026-10" in p and "[CEDULA]" in p and "```json" in p


def test_documento_se_verifica_localmente():
    assert c2.documento_presente(TEXTO_NUEVO, EXP) is True
    assert c2.documento_presente(TEXTO_NUEVO.replace("1000000001", "999"), EXP) is False


def test_respuesta_valida_entra_a_las_mismas_reglas():
    s, problemas = c2.leer_respuesta(RESPUESTA, True, EXP)
    assert problemas == [] and s.origen_lectura == "ia" and s.cedula == EXP.cedula
    assert s.ibc_salud == 2_400_000 and s.tarifa_arl == 1.044
    assert evaluar(s, EXP, "2026-10", Reglas()).estado == Estado.OK


def test_documento_que_no_coincide_termina_en_planilla_incorrecta():
    s, _ = c2.leer_respuesta(RESPUESTA, False, EXP)
    assert evaluar(s, EXP, "2026-10", Reglas()).estado == Estado.PLANILLA_INCORRECTA


def test_problemas_en_lenguaje_simple():
    _, p = c2.leer_respuesta(RESPUESTA.replace('"ibc_salud": "2.400.000"', '"ibc_salud": null'), True, EXP)
    assert any("IBC de salud" in x and "Pídele a Claude" in x for x in p)
    _, p = c2.leer_respuesta("no copié nada", True, EXP)
    assert "bloque de datos" in p[0]
    _, p = c2.leer_respuesta("```json\n{\"periodo\": octubre}\n```", True, EXP)
    assert "formato válido" in p[0]


PLANTILLA = {
    "operador": "Operador Nuevo", "estado": "activa",
    "reconoce": ["OPERADOR NUEVO S.A.S", "Planilla Integrada de Aportes"],
    "campos": {
        "periodo": {"regex": r"Periodo pensi[oó]n:\s*(\d{4}-\d{2})", "tipo": "periodo_iso"},
        "pagado": {"regex": r"Estado:\s*PAGADA", "tipo": "existe"},
        "fecha_pago": {"regex": r"PAGADA el (\d{2}/\d{2}/\d{4})", "tipo": "fecha_dmy"},
        "cedula": {"regex": r"Documento CC (\d+)", "tipo": "texto"},
        "tipo_planilla": {"regex": r"Tipo planilla (\w)", "tipo": "texto"},
        "tipo_cotizante": {"regex": r"Cotizante (\d{2})", "tipo": "texto"},
        "ibc_pension": {"regex": r"IBC Pensi[oó]n ([\d.]+)", "tipo": "pesos"},
        "ibc_salud": {"regex": r"IBC Salud ([\d.]+)", "tipo": "pesos"},
        "ibc_riesgos": {"regex": r"IBC ARL ([\d.]+)", "tipo": "pesos"},
        "tarifa_arl": {"regex": r"Tarifa ARL ([\d,]+)", "tipo": "decimal"},
    },
}


def test_plantilla_yaml_lee_el_formato_nuevo(tmp_path):
    import yaml
    (tmp_path / "nuevo.yaml").write_text(yaml.safe_dump(PLANTILLA, allow_unicode=True), encoding="utf-8")
    borrador = dict(PLANTILLA, estado="borrador")
    (tmp_path / "otro.yaml").write_text(yaml.safe_dump(borrador, allow_unicode=True), encoding="utf-8")
    activas = cargar_plantillas_yaml(str(tmp_path))
    assert len(activas) == 1 and len(cargar_plantillas_yaml(str(tmp_path), incluir_borradores=True)) == 2
    s = activas[0].extraer(TEXTO_NUEVO)
    assert (s.periodo, s.pagado, s.ibc_pagado, s.tarifa_arl, s.cedula) == ("2026-10", True, 2_400_000, 1.044, "1000000001")
    # misma respuesta que Claude: la plantilla puede aprobarse
    ia, _ = c2.leer_respuesta(RESPUESTA, True, EXP)
    assert (s.periodo, s.ibc_pagado, s.tarifa_arl, s.fecha_pago) == (ia.periodo, ia.ibc_pagado, ia.tarifa_arl, ia.fecha_pago)


def test_plantilla_mal_escrita_se_rechaza_con_motivo():
    mala = dict(PLANTILLA, campos={"periodo": {"regex": r"(\d{4})-(\d{2})", "tipo": "periodo_iso"}})
    with pytest.raises(ValueError, match="un grupo"):
        plantilla_desde_yaml(mala)
    with pytest.raises(ValueError, match="desconocido"):
        plantilla_desde_yaml(dict(PLANTILLA, campos={"clave_secreta": {"regex": "(x)"}}))


def _correo(entrada: Path, ident: str, texto: str, remitente: str, recibido="2026-11-04T09:00:00",
            asunto="Seguridad Social octubre"):
    (entrada / f"{ident}.txt").write_text(texto, encoding="utf-8")
    (entrada / f"{ident}.json").write_text(json.dumps({"remitente": remitente, "recibido": recibido,
                                                       "asunto": asunto}), encoding="utf-8")


def test_carpeta_de_punta_a_punta_con_carril_2(tmp_path):
    demo.generar(tmp_path)
    raiz = carpeta_o365.preparar(tmp_path)
    exps = {e.cedula: e for e in __import__("validador.expectativas", fromlist=["x"]).cargar_base(
        tmp_path / "Base para SS 2026-10.xlsx").values()}
    r = Reglas()
    p1, p2 = exps["1000000001"], exps["1000000002"]
    _correo(raiz / "01_Entrada", "a1", demo.texto_suaporte(p1.nombre, p1.cedula, r.ibc_requerido(p1)), p1.nombre)
    ibc2 = r.ibc_requerido(p2)
    texto2 = TEXTO_NUEVO.replace("1000000001", p2.cedula).replace("2.400.000", f"{ibc2:,}".replace(",", "."))
    _correo(raiz / "01_Entrada", "a2", texto2, p2.nombre)

    s = carpeta_o365.procesar(raiz, "2026-10", hoy=date(2026, 11, 5))
    assert s["nuevos"] == 2 and s["por_revisar"] == 1 and not s["errores"]
    paquete = (raiz / "03_Por_revisar" / "a2" / "paquete_claude.txt").read_text(encoding="utf-8")
    assert p2.cedula not in paquete and "```json" in paquete
    assert s["estados"]["OK"] == 1 and s["estados"]["REVISIÓN MANUAL"] == 1
    assert not list((raiz / "01_Entrada").iterdir())

    # La analista pega la respuesta de Claude y el siguiente ciclo la toma
    resp = RESPUESTA.replace("2400000", str(ibc2)).replace('"2.400.000"', str(ibc2))
    (raiz / "03_Por_revisar" / "a2" / "respuesta_claude.txt").write_text(resp, encoding="utf-8")
    s = carpeta_o365.procesar(raiz, "2026-10", hoy=date(2026, 11, 5))
    assert s["leidos_por_ia"] == 1 and s["estados"]["OK"] == 2 and s["nuevos"] == 0
    assert (raiz / "Salidas" / "Control_SS_2026-10.xlsx").exists()
    salud = json.loads((raiz / "salud.json").read_text(encoding="utf-8"))
    assert salud["habilitados"] == 2
    datos = json.loads((raiz / "Salidas" / "tablero_2026-10.json").read_text(encoding="utf-8"))
    assert datos["indicadores"]["habilitados"]["cumplen"] == 2
    assert (raiz / "Salidas" / "visor_2026-10.html").exists()
    assert datos["indicadores"]["por_origen"].get("ia") == 1   # el caso que leyó Claude se ve en el tablero

    # Idempotente: otra corrida no duplica borradores
    antes = len(list((raiz / "Correos" / "pendientes").glob("*.json")))
    carpeta_o365.procesar(raiz, "2026-10", hoy=date(2026, 11, 5))
    assert len(list((raiz / "Correos" / "pendientes").glob("*.json"))) == antes


# --- Cierre del mes: no puede quedar en NO ENVIÓ quien envió algo que se puede asignar ---

LIMITE = date(2026, 11, 9)
DESPUES = date(2026, 11, 10)


def _carpeta(tmp_path):
    demo.generar(tmp_path)
    return carpeta_o365.preparar(tmp_path)


def _casos(raiz):
    datos = json.loads((raiz / "Salidas" / "tablero_2026-10.json").read_text(encoding="utf-8"))
    return {c["cedula"] or c["id"]: c for c in datos["casos"]}


def _borradores(raiz, causal):
    return sorted(p.name for p in (raiz / "Correos" / "pendientes").glob(f"*-{causal}-*.json"))


def _pdf_que_no_abre(raiz, ident, remitente, monkeypatch, contenido):
    monkeypatch.setattr(carpeta_o365, "abrir_con_clave", lambda *_: (None, None))
    _correo(raiz / "01_Entrada", ident, "", remitente)
    (raiz / "01_Entrada" / f"{ident}.txt").unlink()
    (raiz / "01_Entrada" / f"{ident}.pdf").write_bytes(contenido)


def test_el_dia_limite_sigue_abierto_y_al_dia_siguiente_se_cierra(tmp_path):
    raiz = _carpeta(tmp_path)
    s = carpeta_o365.procesar(raiz, "2026-10", hoy=LIMITE)
    assert s["cierre"] == "abierto" and s["estados"]["ESPERADO"] == 13 and not _borradores(raiz, "7_4")

    s = carpeta_o365.procesar(raiz, "2026-10", hoy=DESPUES)
    assert s["cierre"] == "cerrado" and s["estados"] == {"NO ENVIÓ": 13, "SIN HONORARIOS": 1}
    assert len(_borradores(raiz, "7_4")) == 13
    assert json.loads((raiz / "salud.json").read_text(encoding="utf-8"))["cierre"] == "cerrado"
    antes = _casos(raiz)

    # Otro día no duplica borradores ni cambia el historial.
    carpeta_o365.procesar(raiz, "2026-10", hoy=date(2026, 11, 20))
    assert len(_borradores(raiz, "7_4")) == 13
    assert _casos(raiz) == antes
    assert antes["1000000001"]["historial"][-1]["fecha"] == "2026-11-09"


def test_una_planilla_que_llega_despues_del_cierre_se_valida(tmp_path):
    raiz = _carpeta(tmp_path)
    carpeta_o365.procesar(raiz, "2026-10", hoy=DESPUES)
    p = cargar_base(tmp_path / "Base para SS 2026-10.xlsx")["1000000001"]
    _correo(raiz / "01_Entrada", "a1", demo.texto_suaporte(p.nombre, p.cedula, Reglas().ibc_requerido(p)),
            p.nombre, recibido="2026-11-11T09:00:00")
    carpeta_o365.procesar(raiz, "2026-10", hoy=date(2026, 11, 11))
    caso = _casos(raiz)["1000000001"]
    assert caso["estado"] == "OK" and caso["tardio"] is True


@pytest.mark.parametrize("remitente", ["prestador01@ejemplo.com", "Otro Nombre <PRESTADOR01@ejemplo.com>"])
def test_formato_sin_cedula_no_se_asigna_pero_el_remitente_no_queda_como_no_envio(tmp_path, remitente):
    raiz = _carpeta(tmp_path)
    _correo(raiz / "01_Entrada", "a1", "formato nuevo sin documento", remitente)
    s = carpeta_o365.procesar(raiz, "2026-10", hoy=DESPUES)
    caso = _casos(raiz)["1000000001"]
    assert (caso["estado"], caso["codigo_error"]) == ("REVISIÓN MANUAL", "L-01")
    assert s["estados"]["NO ENVIÓ"] == 12 and s["sin_asignar"] == 1
    assert "1000000001-7_4-2026-10.json" not in _borradores(raiz, "7_4")


def test_una_entrega_sin_dueno_se_cuenta_y_no_se_asigna_a_nadie(tmp_path):
    raiz = _carpeta(tmp_path)
    _correo(raiz / "01_Entrada", "a1", "formato nuevo sin documento", "desconocido@otro.example")
    s = carpeta_o365.procesar(raiz, "2026-10", hoy=DESPUES)
    assert s["sin_asignar"] == 1 and s["cierre"] == "cerrado" and s["estados"]["NO ENVIÓ"] == 13


def test_respuesta_de_claude_con_problemas_sigue_en_revision(tmp_path):
    raiz = _carpeta(tmp_path)
    _correo(raiz / "01_Entrada", "a1", TEXTO_NUEVO, "Prestador01 Ficticio Prueba")
    caso = raiz / "03_Por_revisar" / "a1"
    caso.mkdir()
    (caso / "respuesta_claude.txt").write_text("no copié nada", encoding="utf-8")
    s = carpeta_o365.procesar(raiz, "2026-10", hoy=DESPUES)
    assert (caso / "problemas.txt").exists() and s["por_revisar"] == 1
    assert _casos(raiz)["1000000001"]["estado"] == "REVISIÓN MANUAL"


def test_pdf_con_clave_queda_en_revision_y_pide_la_clave(tmp_path, monkeypatch):
    raiz = _carpeta(tmp_path)
    _pdf_que_no_abre(raiz, "a1", "prestador01@ejemplo.com", monkeypatch, b"%PDF-1.7 /Encrypt 5 0 R")
    carpeta_o365.procesar(raiz, "2026-10", hoy=DESPUES)
    assert _casos(raiz)["1000000001"]["codigo_error"] == "L-04"
    assert _borradores(raiz, "4_3") == ["1000000001-4_3-2026-10.json"]
    assert len(_borradores(raiz, "7_4")) == 12


def test_pdf_danado_queda_en_revision_sin_pedir_una_clave_que_no_existe(tmp_path, monkeypatch):
    raiz = _carpeta(tmp_path)
    _pdf_que_no_abre(raiz, "a1", "prestador01@ejemplo.com", monkeypatch, b"archivo cortado")
    s = carpeta_o365.procesar(raiz, "2026-10", hoy=DESPUES)
    assert _casos(raiz)["1000000001"]["codigo_error"] == "L-02" and s["cierre"] == "cerrado"
    assert not _borradores(raiz, "4_3") and len(_borradores(raiz, "7_4")) == 12


def test_la_cedula_del_remitente_se_prueba_primero_como_clave(tmp_path, monkeypatch):
    raiz = _carpeta(tmp_path)
    _pdf_que_no_abre(raiz, "a1", "prestador09@ejemplo.com", monkeypatch, b"%PDF /Encrypt")
    probadas = []
    monkeypatch.setattr(carpeta_o365, "abrir_con_clave", lambda _, claves: probadas.extend(claves) or (None, None))
    carpeta_o365.procesar(raiz, "2026-10", hoy=LIMITE)
    assert probadas[0] == "1000000009" and len(probadas) == 14  # y después, las demás de la Base


def test_cada_remitente_sin_identificar_tiene_su_borrador(tmp_path, monkeypatch):
    raiz = _carpeta(tmp_path)
    for i in ("uno", "dos"):
        _pdf_que_no_abre(raiz, i, f"{i}@otro.example", monkeypatch, b"%PDF /Encrypt")
    s = carpeta_o365.procesar(raiz, "2026-10", hoy=LIMITE)
    assert s["sin_asignar"] == 2
    assert _borradores(raiz, "4_3") == ["dos@otro.example-4_3-2026-10.json", "uno@otro.example-4_3-2026-10.json"]


@pytest.mark.parametrize("carpeta, archivo", [("01_Entrada", "a1.pdf"), ("01_Entrada", "a1.json"),
                                              ("02_Procesados", "a1.pdf"), ("02_Procesados", "a1.json")])
def test_una_entrega_incompleta_aplaza_el_cierre(tmp_path, carpeta, archivo):
    raiz = _carpeta(tmp_path)
    (raiz / carpeta / archivo).write_text("{}", encoding="utf-8")
    (raiz / carpeta / "desktop.ini").write_text("", encoding="utf-8")  # OneDrive lo crea; no cuenta
    s = carpeta_o365.procesar(raiz, "2026-10", hoy=DESPUES)
    assert s["cierre"].startswith("aplazado") and carpeta in s["cierre"]
    assert "NO ENVIÓ" not in s["estados"] and not _borradores(raiz, "7_4")

    (raiz / carpeta / archivo).unlink()
    assert carpeta_o365.procesar(raiz, "2026-10", hoy=DESPUES)["cierre"] == "cerrado"


def test_un_error_de_lectura_aplaza_el_cierre(tmp_path, monkeypatch):
    raiz = _carpeta(tmp_path)
    _correo(raiz / "01_Entrada", "a1", "x", "Alguien")

    def falla(*_):
        raise OSError("archivo ocupado")

    monkeypatch.setattr(carpeta_o365, "_texto", falla)
    s = carpeta_o365.procesar(raiz, "2026-10", hoy=DESPUES)
    assert s["errores"] and s["cierre"] == "aplazado: hay errores por resolver"
    assert not _borradores(raiz, "7_4")


def test_la_base_de_otro_mes_aplaza_el_cierre(tmp_path):
    raiz = _carpeta(tmp_path)  # la Base dice OCTUBRE 2026
    s = carpeta_o365.procesar(raiz, "2026-09", hoy=DESPUES)
    assert s["cierre"] == "aplazado: la Base es de 2026-10 y se está procesando 2026-09"
    assert not _borradores(raiz, "7_4")


def test_periodo_de_base_sale_del_encabezado(tmp_path):
    ruta = demo.generar(tmp_path)
    assert periodo_de_base(ruta) == "2026-10"
    libro = load_workbook(ruta)
    libro.worksheets[0]["G2"] = "BASE RTTE"
    libro.save(ruta)
    assert periodo_de_base(ruta) is None
    assert carpeta_o365.procesar(tmp_path, "2026-10", hoy=DESPUES)["cierre"] == "cerrado"


# --- Cambio de mes: la misma carpeta sirve para todos los meses, sin 7.1 falsos ---


def _cambiar_base(raiz, titulo="BASE RTTE NOVIEMBRE 2026"):
    """Contabilidad deja la Base de otro mes, con las mismas personas y honorarios."""
    ruta = raiz / "Base para SS 2026-10.xlsx"
    libro = load_workbook(ruta)
    libro.worksheets[0]["G2"] = titulo
    libro.save(ruta)


def _planilla(raiz, ident, periodo, recibido, n=1):
    p = cargar_base(raiz / "Base para SS 2026-10.xlsx")[str(1_000_000_000 + n)]
    _correo(raiz / "01_Entrada", ident, demo.texto_suaporte(p.nombre, p.cedula, Reglas().ibc_requerido(p), periodo),
            p.correo, recibido=recibido)


def _estado(raiz, periodo, n=1):
    datos = json.loads((raiz / "Salidas" / f"tablero_{periodo}.json").read_text(encoding="utf-8"))
    return next(c["estado"] for c in datos["casos"] if c["cedula"] == str(1_000_000_000 + n))


def test_cambiar_de_mes_no_vuelve_a_evaluar_lo_del_mes_anterior(tmp_path):
    raiz = _carpeta(tmp_path)
    _planilla(raiz, "oct", "2026-10", "2026-11-04T09:00:00")
    _correo(raiz / "01_Entrada", "raro", "formato nuevo", "prestador02@ejemplo.com")
    carpeta_o365.procesar(raiz, "2026-10", hoy=DESPUES)
    octubre = (_estado(raiz, "2026-10"), _estado(raiz, "2026-10", 2))
    assert octubre == ("OK", "REVISIÓN MANUAL")
    assert json.loads((raiz / "02_Procesados" / "oct.json").read_text(encoding="utf-8")) == {
        "remitente": "prestador01@ejemplo.com", "recibido": "2026-11-04T09:00:00",
        "asunto": "Seguridad Social octubre", "periodo_proceso": "2026-10"}

    _cambiar_base(raiz)
    s = carpeta_o365.procesar(raiz, "2026-11", hoy=date(2026, 12, 2))
    assert s["estados"] == {"ESPERADO": 13, "SIN HONORARIOS": 1} and s["procesados"] == 0
    assert not _borradores(raiz, "7_1")

    _planilla(raiz, "nov", "2026-11", "2026-12-03T09:00:00")
    s = carpeta_o365.procesar(raiz, "2026-11", hoy=date(2026, 12, 20))
    assert _estado(raiz, "2026-11") == "OK" and s["cierre"] == "cerrado" and s["estados"]["NO ENVIÓ"] == 12

    # Se puede volver a procesar octubre: queda igual y sin lo de noviembre.
    _cambiar_base(raiz, "BASE RTTE OCTUBRE 2026")
    carpeta_o365.procesar(raiz, "2026-10", hoy=date(2026, 12, 20))
    assert (_estado(raiz, "2026-10"), _estado(raiz, "2026-10", 2)) == octubre
    assert not _borradores(raiz, "7_1")


def test_si_la_tarea_cambia_tarde_lo_del_mes_nuevo_espera(tmp_path):
    raiz = _carpeta(tmp_path)
    _planilla(raiz, "oct", "2026-10", "2026-11-04T09:00:00")
    carpeta_o365.procesar(raiz, "2026-10", hoy=date(2026, 11, 5))
    _planilla(raiz, "nov", "2026-11", "2026-12-01T09:00:00")
    _correo(raiz / "01_Entrada", "raro", "formato nuevo", "prestador02@ejemplo.com", recibido="2026-12-01T10:00:00")
    s = carpeta_o365.procesar(raiz, "2026-10", hoy=date(2026, 12, 1))
    assert s["en_espera"] == {"2026-11": 2} and s["cierre"] == "cerrado"  # lo que espera no frena el cierre
    assert _estado(raiz, "2026-10") == "OK" and not _borradores(raiz, "7_1")
    assert (raiz / "01_Entrada" / "nov.txt").exists()
    assert not (raiz / "03_Por_revisar" / "raro").exists()  # todavía no se toca

    _cambiar_base(raiz)
    s = carpeta_o365.procesar(raiz, "2026-11", hoy=date(2026, 12, 2))
    assert s["en_espera"] == {} and s["nuevos"] == 2
    assert (_estado(raiz, "2026-11"), _estado(raiz, "2026-11", 2)) == ("OK", "REVISIÓN MANUAL")


def test_si_la_tarea_cambia_temprano_lo_del_mes_anterior_no_recibe_un_7_1(tmp_path):
    raiz = _carpeta(tmp_path)
    _planilla(raiz, "oct", "2026-10", "2026-11-25T09:00:00")
    s = carpeta_o365.procesar(raiz, "2026-11", hoy=date(2026, 11, 25))
    assert s["en_espera"] == {"2026-10": 1} and not _borradores(raiz, "7_1")
    carpeta_o365.procesar(raiz, "2026-10", hoy=date(2026, 11, 26))
    assert _estado(raiz, "2026-10") == "OK"


@pytest.mark.parametrize("periodo", ["2026-09", "2026-11"])
def test_una_planilla_de_otro_periodo_si_recibe_su_7_1(tmp_path, periodo):
    raiz = _carpeta(tmp_path)
    _planilla(raiz, "mala", periodo, "2026-11-04T09:00:00")
    for _ in range(2):  # y sigue igual en la siguiente ejecución
        carpeta_o365.procesar(raiz, "2026-10", hoy=date(2026, 11, 5))
        assert _estado(raiz, "2026-10") == "OTRO PERIODO"
    assert _borradores(raiz, "7_1") == ["1000000001-7_1-2026-10.json"]


def test_la_planilla_anticipada_no_anula_la_de_este_mes_y_sirve_para_el_siguiente(tmp_path):
    raiz = _carpeta(tmp_path)
    _planilla(raiz, "oct", "2026-10", "2026-11-04T09:00:00")
    _planilla(raiz, "nov", "2026-11", "2026-11-28T09:00:00")
    carpeta_o365.procesar(raiz, "2026-10", hoy=date(2026, 11, 28))
    assert _estado(raiz, "2026-10") == "OK" and not _borradores(raiz, "7_1")
    _cambiar_base(raiz)
    s = carpeta_o365.procesar(raiz, "2026-11", hoy=date(2026, 12, 9))
    assert _estado(raiz, "2026-11") == "OK" and s["procesados"] == 1


def test_la_respuesta_de_claude_lleva_la_planilla_a_su_mes(tmp_path):
    raiz = _carpeta(tmp_path)
    # La tarea ya pasó a noviembre: un formato sin plantilla entra allí mientras no se sepa su periodo.
    _correo(raiz / "01_Entrada", "a1", TEXTO_NUEVO, "prestador01@ejemplo.com", recibido="2026-11-25T09:00:00")
    carpeta_o365.procesar(raiz, "2026-11", hoy=date(2026, 11, 25))
    assert _estado(raiz, "2026-11") == "REVISIÓN MANUAL"
    (raiz / "03_Por_revisar" / "a1" / "respuesta_claude.txt").write_text(RESPUESTA, encoding="utf-8")
    s = carpeta_o365.procesar(raiz, "2026-11", hoy=date(2026, 11, 25))
    assert _estado(raiz, "2026-11") == "ESPERADO" and s["leidos_por_ia"] == 0 and not _borradores(raiz, "7_1")
    assert s["en_espera"] == {"2026-10": 1}  # avisa que hay que procesar octubre
    assert carpeta_o365.procesar(raiz, "2026-10", hoy=date(2026, 11, 25))["leidos_por_ia"] == 1
    assert carpeta_o365.procesar(raiz, "2026-11", hoy=date(2026, 11, 25))["en_espera"] == {}


def test_lo_procesado_antes_de_anotar_el_mes_se_ubica_por_la_fecha(tmp_path):
    raiz = _carpeta(tmp_path)
    _correo(raiz / "02_Procesados", "viejo", "formato nuevo", "prestador01@ejemplo.com")  # sin periodo_proceso
    carpeta_o365.procesar(raiz, "2026-10", hoy=date(2026, 11, 5))
    assert _estado(raiz, "2026-10") == "REVISIÓN MANUAL"
    carpeta_o365.procesar(raiz, "2026-11", hoy=date(2026, 12, 2))
    assert _estado(raiz, "2026-11") == "ESPERADO"


def test_no_abre_lo_de_meses_viejos(tmp_path, monkeypatch):
    raiz = _carpeta(tmp_path)
    _planilla(raiz, "oct", "2026-10", "2026-11-04T09:00:00")
    carpeta_o365.procesar(raiz, "2026-10", hoy=date(2026, 11, 5))
    monkeypatch.setattr(carpeta_o365, "_texto", lambda *_: pytest.fail("abrió una entrega de octubre"))
    s = carpeta_o365.procesar(raiz, "2026-12", hoy=date(2027, 1, 5))
    assert s["procesados"] == 0 and not s["errores"]


def test_enero_entrega_diciembre(tmp_path):
    raiz = _carpeta(tmp_path)
    _correo(raiz / "01_Entrada", "a1", "formato nuevo", "prestador01@ejemplo.com", recibido="2027-01-04T09:00:00")
    assert carpeta_o365.procesar(raiz, "2026-11", hoy=date(2027, 1, 4))["en_espera"] == {"2026-12": 1}
    assert carpeta_o365.procesar(raiz, "2026-12", hoy=date(2027, 1, 4))["nuevos"] == 1


@pytest.mark.parametrize("valor, esperada", [
    ("2026-11-10T00:30:00Z", date(2026, 11, 9)),                  # 7:30 p. m. del 9 en Colombia
    ("2026-11-10T00:30:00.0000000Z", date(2026, 11, 9)),
    ("2026-11-10T00:30:00+00:00", date(2026, 11, 9)),
    ("2026-11-10T05:00:00Z", date(2026, 11, 10)),
    ("2026-11-09T23:30:00-05:00", date(2026, 11, 9)),
    ("2026-11-10T00:30:00", date(2026, 11, 10)),                  # sin zona: ya es hora local
    ("2026-11-10", date(2026, 11, 10)),
    ("", None), (None, None)])
def test_la_fecha_de_recibido_es_la_de_colombia(valor, esperada):
    assert carpeta_o365._fecha_recibido(valor) == esperada


def test_lo_que_llega_de_noche_el_dia_limite_no_es_tardio(tmp_path):
    raiz = _carpeta(tmp_path)
    _planilla(raiz, "oct", "2026-10", "2026-11-10T00:30:00+00:00")
    carpeta_o365.procesar(raiz, "2026-10", hoy=DESPUES)
    caso = _casos(raiz)["1000000001"]
    assert (caso["estado"], caso["tardio"], caso["indicador"]) == ("OK", False, 1)
