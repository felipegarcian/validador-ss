"""Contrato de datos del tablero y verificador de cifras. Todo con datos ficticios."""
import json
import re
from datetime import date, datetime

import pytest
from openpyxl import load_workbook

from validador import calendario, demo, demo_tablero
from validador.esquema import Estado
from validador.salidas import correos, tablero, verificador, visor

FIJO = datetime(2026, 11, 10, 8, 0, 0)


def _mes(tmp_path):
    demo.generar(tmp_path)
    return demo.correr(tmp_path)


def test_la_demo_escribe_el_tablero(tmp_path):
    _mes(tmp_path)
    datos = json.loads((tmp_path / "2026-10" / "tablero_2026-10.json").read_text(encoding="utf-8"))
    assert datos["version"] == tablero.VERSION and datos["periodo"] == "2026-10"
    assert datos["fecha_limite"] == "2026-11-09"
    assert datos["resumen"] == {"texto": None, "origen": None}


def test_indicadores_cuadran_con_el_excel_maestro(tmp_path):
    mes = _mes(tmp_path)
    datos = tablero.construir(mes, generado=FIJO)
    ind = datos["indicadores"]
    # Oportunidad: 5 de 13; SIN HONORARIOS no cuenta.
    assert (ind["oportunidad"]["cumplen"], ind["oportunidad"]["total"]) == (5, 13)
    assert ind["oportunidad"]["valor"] == round(5 / 13, 4)

    control = load_workbook(tmp_path / "2026-10" / "Control_SS_2026-10.xlsx")["Control"]
    filas = list(control.iter_rows(min_row=2, values_only=True))
    estados_excel: dict[str, int] = {}
    for f in filas:
        estados_excel[f[16]] = estados_excel.get(f[16], 0) + 1
    assert ind["por_estado"] == dict(sorted(estados_excel.items()))
    assert len(datos["casos"]) == len(filas)
    habilitan_excel = sum(1 for f in filas if f[18] == "sí")
    assert ind["habilitados"]["cumplen"] == habilitan_excel
    assert ind["habilitados"]["total"] == 13
    assert ind["por_codigo"].get("L-01") == 1
    assert ind["por_origen"] == {"plantilla": 11}
    assert ind["dias_habiles_al_corte"] == 0       # el 10 de noviembre ya pasó el corte


def test_casos_traen_las_cifras_del_resultado(tmp_path):
    mes = _mes(tmp_path)
    casos = {c["cedula"]: c for c in tablero.construir(mes, generado=FIJO)["casos"]}
    c = casos["1000000004"]
    r = mes.estados["1000000004"]
    assert c["estado"] == "PENDIENTE AJUSTE" and c["habilita"] is False
    assert (c["ibc_requerido"], c["ibc_pagado"], c["diferencia"]) == (r.ibc_requerido, r.ibc_pagado, r.diferencia)
    assert c["explicacion"] is None and c["explicacion_origen"] is None
    assert casos["1000000014"]["indicador"] is None    # sin honorarios
    assert casos["1000000011"]["tardio"] is True


def test_correos_enlazados_a_su_caso_con_sus_cifras(tmp_path):
    mes = _mes(tmp_path)
    datos = tablero.construir(mes, generado=FIJO)
    ids = {c["id"]: c for c in datos["casos"]}
    assert len(datos["correos"]) == len(correos.borradores(mes))
    for m in datos["correos"]:
        assert m["caso"] in ids
        assert verificador.conserva_cifras(m["asunto"] + "\n" + m["cuerpo"], m["cifras"])
    ajuste = next(m for m in datos["correos"] if m["causal"] == "7.3")
    assert ids[ajuste["caso"]]["cedula"] == "1000000004"
    assert any(c.startswith("$") for c in ajuste["cifras"])


def test_sin_identificar_aparece_y_no_habilita():
    mes = _mes_sin_identificar()
    datos = tablero.construir(mes, generado=FIJO)
    caso = next(c for c in datos["casos"] if c["id"] == "s-01")
    assert caso["cedula"] is None and caso["habilita"] is False and caso["codigo_error"] == "L-04"
    assert caso["nombre"] == "SIN IDENTIFICAR: Persona Desconocida"
    pedido = next(m for m in datos["correos"] if m["causal"] == "4.3")
    assert pedido["caso"] == "s-01" and pedido["para"] == "otra@ejemplo.com"
    assert datos["indicadores"]["sin_identificar"] == 1


def _mes_sin_identificar():
    from validador.conciliacion import Mes
    from validador.esquema import Expectativa
    mes = Mes(periodo="2026-10", expectativas={
        "1000000001": Expectativa(cedula="1000000001", nombre="Ana María Gómez Ficticia", base_rtte=5_000_000)})
    mes.recibir_sin_abrir(remitente="Persona Desconocida", correo_remitente="otra@ejemplo.com", archivo="x.pdf")
    return mes


def test_el_json_es_estable_entre_ejecuciones(tmp_path):
    mes = _mes(tmp_path)
    a = tablero.escribir(mes, tmp_path / "a.json", generado=FIJO).read_text(encoding="utf-8")
    b = tablero.escribir(mes, tmp_path / "b.json", generado=FIJO).read_text(encoding="utf-8")
    assert a == b
    json.loads(a)


def test_dias_habiles_al_corte():
    # Del miércoles 4 al lunes 9 de noviembre de 2026: jueves 5, viernes 6 y lunes 9.
    assert calendario.dias_habiles_hasta(date(2026, 11, 4), date(2026, 11, 9)) == 3
    assert calendario.dias_habiles_hasta(date(2026, 11, 10), date(2026, 11, 9)) == 0


# --- Verificador de cifras ---

BORRADOR = ("Hola Ana: según tus honorarios de octubre 2026 por $5.000.000, el IBC requerido es $2.000.000. "
            "Tu planilla reporta $1.825.215. Envía la planilla a más tardar el 09/11/2026.")


def test_verificador_reconoce_pesos_porcentajes_y_fechas():
    assert verificador.cifras(BORRADOR) == {"$5.000.000", "$2.000.000", "$1.825.215", "09/11/2026"}
    assert verificador.cifras("tarifa 1,044 % y $ 1.600.000.") == {"1,044%", "$1.600.000"}
    assert verificador.cifras("diferencia $-174.785") == {"$-174.785"}


def test_correo_editado_sin_tocar_cifras_pasa():
    originales = verificador.cifras(BORRADOR)
    editado = BORRADOR.replace("Hola Ana:", "Buen día, Ana.").replace("Envía", "Por favor envía")
    assert verificador.conserva_cifras(editado, originales)


def test_correo_con_cifra_cambiada_o_borrada_no_pasa():
    originales = verificador.cifras(BORRADOR)
    assert not verificador.conserva_cifras(BORRADOR.replace("$2.000.000", "$2.100.000"), originales)
    assert not verificador.conserva_cifras(BORRADOR.replace(" a más tardar el 09/11/2026", ""), originales)


def test_texto_de_ia_con_cifra_inventada_se_detecta():
    permitidas = {"$2.000.000", "$1.825.215", "7", "12"}
    assert verificador.sin_cifras_nuevas("7 de 12 prestadores están habilitados.", permitidas)
    malo = "7 de 12 habilitados; faltan $174.785 y 3 casos."
    assert not verificador.sin_cifras_nuevas(malo, permitidas)
    assert verificador.cifras_nuevas(malo, permitidas) == {"$174.785", "3"}


# --- Contrato v2: lo que el tablero muestra ya viene calculado ---


def _octubre(hoy=date(2026, 11, 5)):
    mes = demo_tablero.construir_mes("2026-10", demo_tablero.OCTUBRE, hoy)
    return mes, tablero.construir(mes, generado=datetime(hoy.year, hoy.month, hoy.day, 8))


def test_la_demo_del_tablero_da_las_cifras_del_prototipo():
    _, datos = _octubre()
    ind = datos["indicadores"]
    assert {g: p["cumplen"] for g, p in ind["grupos"].items()} == {
        "habilitado": 38, "corregir": 6, "revision": 3, "sin_enviar": 19}
    assert {p["total"] for p in ind["grupos"].values()} == {66}
    assert (ind["oportunidad"]["cumplen"], ind["avance"]["cumplen"], ind["sin_honorarios"]) == (34, 47, 2)
    assert ind["plazo"] == {"dia_clave": "2026-11-15", "dias_restantes": 10, "transcurrido": 0.3333,
                            "adelantado": True}
    assert datos["en_curso"] is True and datos["fecha_informe"] == "2026-11-05"


def test_todo_estado_tiene_grupo_y_los_grupos_suman_el_total(tmp_path):
    assert {tablero.grupo(e) for e in Estado} == {*tablero.GRUPOS, "sin_honorarios"}
    for datos in (_octubre()[1], tablero.construir(_mes(tmp_path), generado=FIJO)):
        ind = datos["indicadores"]
        assert sum(p["cumplen"] for p in ind["grupos"].values()) == ind["habilitados"]["total"]
        assert ind["grupos"]["habilitado"] == ind["habilitados"]
        for g, parte in ind["grupos"].items():
            assert sum(c["grupo"] == g for c in datos["casos"]) == parte["cumplen"]


def test_sin_identificar_tiene_su_propio_grupo():
    casos = tablero.construir(_mes_sin_identificar(), generado=FIJO)["casos"]
    assert [c["grupo"] for c in casos if c["id"].startswith("s-")] == ["sin_identificar"]


def test_el_plazo_no_pasa_de_100_por_ciento_y_el_mes_se_cierra():
    _, datos = _octubre(date(2026, 11, 20))
    assert datos["en_curso"] is False
    assert datos["indicadores"]["plazo"]["transcurrido"] == 1
    assert datos["indicadores"]["plazo"]["dias_restantes"] == 0


def test_contabilidad_cuadra_con_los_casos():
    _, datos = _octubre()
    k = datos["contabilidad"]
    con_honorarios = [c for c in datos["casos"] if c["grupo"] in tablero.GRUPOS]
    assert k["autorizados"] + k["no_autorizados"] == len(con_honorarios) == 66
    assert k["base_autorizada"] == sum(c["base_rtte"] for c in con_honorarios if c["habilita"])
    assert k["base_autorizada"] + k["base_no_autorizada"] == sum(c["base_rtte"] for c in con_honorarios)
    assert k["pago_de_mas"] == 5


def test_el_caso_trae_ajuste_evidencia_e_historial():
    mes, datos = _octubre()
    caso = next(c for c in datos["casos"] if c["nombre"] == "Persona 07")
    assert (caso["ibc_requerido"], caso["ibc_pagado"], caso["diferencia"]) == (1_480_000, 1_395_000, -85_000)
    ibc, *aportes, total = caso["ajuste"]  # la primera fila es el IBC, no un aporte
    assert ibc["ajuste"] == 85_000 and total["concepto"] == "Total"
    assert total["ajuste"] == sum(f["ajuste"] for f in aportes) == 25_112
    assert caso["soporte"]["ibc_pension"] == 1_395_000
    assert len(caso["historial"]) == sum(b["cedula"] == caso["cedula"] for b in mes.bitacora) > 0
    assert all(c["ajuste"] is None for c in datos["casos"] if c["estado"] != "PENDIENTE AJUSTE")


def test_el_tablero_publica_las_reglas_y_plantillas_que_uso_el_motor():
    mes, datos = _octubre()
    assert datos["parametros"] == mes.reglas.model_dump()
    assert {p["causal"] for p in datos["plantillas"]} == set(correos.PLANTILLAS)


# --- Visor local ---


def _incrustado(pagina):
    return json.loads(re.search(r'<script id="datos" type="application/json">(.*?)</script>', pagina, re.S).group(1))


def test_el_visor_incrusta_el_tablero_y_funciona_sin_conexion(tmp_path):
    _mes(tmp_path)
    ruta = tmp_path / "2026-10" / "visor_2026-10.html"
    pagina = ruta.read_text(encoding="utf-8")  # la demo lo deja junto al JSON
    original = json.loads((tmp_path / "2026-10" / "tablero_2026-10.json").read_text(encoding="utf-8"))
    assert _incrustado(pagina) == {"meses": [original]}
    assert "https://" not in pagina and "http://" not in pagina
    assert "default-src 'none'" in pagina
    assert pagina.count("data:image/png;base64,iVBOR") == 2  # logo e icono incrustados
    assert "__LOGO__" not in pagina and "__DATOS__" not in pagina


def test_el_visor_solo_escribe_texto_y_no_guarda_nada_en_el_navegador():
    plantilla = (visor.RECURSOS / "visor.html").read_text(encoding="utf-8")
    codigo = re.sub(r"//.*", "", plantilla.rsplit("<script>", 1)[1])
    for prohibido in ("innerHTML", "insertAdjacentHTML", "document.write", "eval(", "localStorage",
                      "sessionStorage", "fetch(", "XMLHttpRequest", "mailto:"):
        assert prohibido not in codigo


def test_el_visor_usa_el_mismo_patron_de_cifras_que_el_verificador():
    plantilla = (visor.RECURSOS / "visor.html").read_text(encoding="utf-8")
    patron = re.search(r"^const CIFRA = /(.+)/g;$", plantilla, re.M).group(1)
    assert patron.replace("\\/", "/") == verificador.CIFRA.pattern


def test_ningun_dato_puede_cerrar_el_script_ni_tocar_la_plantilla():
    meses = [{"nombre": "</script><script>alert(1)</script><!-- __LOGO__ __DATOS__ \\1"}]
    pagina = visor.html(meses)
    assert _incrustado(pagina) == {"meses": meses}
    assert "<script>alert(1)" not in pagina and "<!--" not in pagina


def test_el_visor_suma_los_otros_meses_de_la_carpeta(tmp_path):
    pagina = demo_tablero.generar(tmp_path).read_text(encoding="utf-8")
    assert [m["periodo"] for m in _incrustado(pagina)["meses"]] == ["2026-10", "2026-09", "2026-08"]
    solo = visor.escribir(tmp_path / "tablero_2026-09.json", historico=False)
    assert [m["periodo"] for m in _incrustado(solo.read_text(encoding="utf-8"))["meses"]] == ["2026-09"]


def test_el_visor_omite_meses_danados_o_de_otra_version_y_avisa(tmp_path):
    demo_tablero.generar(tmp_path)
    (tmp_path / "tablero_2026-08.json").write_text("{", encoding="utf-8")
    (tmp_path / "tablero_2026-09.json").write_text('{"version": 1}', encoding="utf-8")
    meses, avisos = visor.cargar(tmp_path / "tablero_2026-10.json")
    assert [m["periodo"] for m in meses] == ["2026-10"]
    assert len(avisos) == 2 and "contrato v1" in avisos[0]
    with pytest.raises(ValueError, match="contrato v1"):
        visor.cargar(tmp_path / "tablero_2026-09.json")
