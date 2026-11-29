"""De quién es cada documento: nunca se adivina. Datos ficticios."""
import json
from datetime import date
from pathlib import Path

import pytest

from validador import auditoria, demo
from validador.adaptadores import carpeta_o365
from validador.conciliacion import Mes
from validador.esquema import Estado, Expectativa, Reglas, Soporte
from validador.expectativas import cargar_base

UNO, DOS, FUERA = "1000000001", "1000000002", "1999999999"
DURANTE, DESPUES = date(2026, 11, 5), date(2026, 11, 10)


@pytest.fixture
def raiz(tmp_path):
    demo.generar(tmp_path)
    return carpeta_o365.preparar(tmp_path)


def _base(raiz):
    return cargar_base(raiz / f"Base para SS {demo.PERIODO}.xlsx")


def _enviar(raiz, ident, cedula, remitente, texto=None, menos=0, **kw):
    """Planilla con esa cédula en el documento, pagada por el IBC de la persona 2 (o la dueña)."""
    base = _base(raiz)
    p = base.get(cedula) or base[DOS]
    texto = texto or demo.texto_suaporte(p.nombre, cedula, Reglas().ibc_requerido(p) - menos, **kw)
    (raiz / "01_Entrada" / f"{ident}.txt").write_text(texto, encoding="utf-8")
    (raiz / "01_Entrada" / f"{ident}.json").write_text(json.dumps(
        {"remitente": remitente, "recibido": "2026-11-04T09:00:00", "asunto": "Documentos"}), encoding="utf-8")


def _procesar(raiz, hoy=DURANTE):
    salud = carpeta_o365.procesar(raiz, demo.PERIODO, hoy=hoy)
    assert not salud["errores"]
    return salud


def _hechos(raiz, evento):
    eventos, problemas = auditoria.leer(raiz / "Auditoria" / demo.PERIODO / "bitacora.jsonl")
    assert not problemas
    return [e for e in eventos if e["evento"] == evento]


def _estado(raiz, cedula):
    return [e["datos"] for e in _hechos(raiz, "ESTADO") if e["cedula"] == cedula][-1]


def _sin_cedula(raiz, ident):
    """La entrega y todas sus evidencias quedan sin cédula, también en el nombre del archivo."""
    entrega = [e for e in _hechos(raiz, "ENTREGA") if e["clave"] == f"entrega/{ident}"][-1]
    evidencias = [e for e in _hechos(raiz, "EVIDENCIA") if e["datos"]["entrega"] == ident]
    assert evidencias
    return not entrega["cedula"] and all(
        not e["cedula"] and not any(c in e["datos"]["ruta"] for c in (UNO, DOS, FUERA)) for e in evidencias)


# --- El remitente figura como otra persona ---


def test_el_documento_de_otra_persona_no_habilita_el_pago(raiz):
    _enviar(raiz, "a1", DOS, _base(raiz)[UNO].correo)
    salud = _procesar(raiz)
    for cedula in (UNO, DOS):
        estado = _estado(raiz, cedula)
        assert (estado["estado"], estado["codigo_error"], estado["habilita"]) == ("REVISIÓN MANUAL", "I-03", False)
    assert _sin_cedula(raiz, "a1")
    assert salud["sin_asignar"] == salud["por_revisar"] == 1
    assert "remitente" in (raiz / "03_Por_revisar" / "a1" / "motivo.txt").read_text(encoding="utf-8")


def test_al_cerrar_ni_el_dueno_ni_el_remitente_reciben_un_correo(raiz):
    _enviar(raiz, "a1", DOS, _base(raiz)[UNO].correo)
    _procesar(raiz, DESPUES)
    pendientes = [p.name for p in (raiz / "Correos" / "pendientes").glob("*.json")]
    assert pendientes and not any(p.startswith((UNO, DOS)) for p in pendientes)


def test_si_el_dueno_lo_envia_despues_se_valida(raiz):
    _enviar(raiz, "a1", DOS, _base(raiz)[UNO].correo)
    _procesar(raiz)
    _enviar(raiz, "a2", DOS, _base(raiz)[DOS].correo)
    _procesar(raiz)
    assert _estado(raiz, DOS)["estado"] == "OK"
    assert _sin_cedula(raiz, "a1") and not _sin_cedula(raiz, "a2")


def test_un_tercero_no_cambia_un_ok_ni_suma_un_ajuste(raiz):
    base = _base(raiz)
    _enviar(raiz, "a1", UNO, base[UNO].correo)
    _enviar(raiz, "a2", DOS, base[DOS].correo, menos=200_000, planilla="70000001")
    _enviar(raiz, "a3", DOS, base[UNO].correo, planilla="70000002")
    _procesar(raiz)
    assert _estado(raiz, UNO)["estado"] == "OK"
    dos = _estado(raiz, DOS)
    assert dos["estado"] == "PENDIENTE AJUSTE" and not dos["habilita"] and len(dos["evidencias"]) == 1
    assert _sin_cedula(raiz, "a3")


def test_el_carril_2_tambien_compara_el_remitente(raiz):
    base = _base(raiz)
    _enviar(raiz, "a1", DOS, base[UNO].correo, texto=f"Formato nuevo. Documento CC {DOS}. Pagada.")
    _procesar(raiz)
    assert _sin_cedula(raiz, "a1")
    ibc = Reglas().ibc_requerido(base[DOS])
    (raiz / "03_Por_revisar" / "a1" / "respuesta_claude.txt").write_text(json.dumps({
        "es_planilla": True, "pagado": True, "periodo": demo.PERIODO, "tipo_planilla": "I", "tipo_cotizante": "59",
        "ibc_pension": ibc, "ibc_salud": ibc, "ibc_riesgos": ibc, "tarifa_arl": 1.044,
        "fecha_pago": "2026-11-04", "operador": "Operador ficticio"}), encoding="utf-8")
    assert _procesar(raiz)["leidos_por_ia"] == 1
    assert _estado(raiz, DOS)["codigo_error"] == "I-03" and not _estado(raiz, DOS)["habilita"]
    assert _sin_cedula(raiz, "a1")


@pytest.mark.parametrize("remitente", ["personal@otro.example", "Alguien Distinto <personal@otro.example>",
                                       "PRESTADOR02@ejemplo.com", "Prestador01 Ficticio <prestador02@ejemplo.com>"])
def test_un_remitente_desconocido_o_propio_no_bloquea(raiz, remitente):
    """La dirección exacta manda sobre el nombre visible."""
    _enviar(raiz, "a1", DOS, remitente)
    assert _procesar(raiz)["sin_asignar"] == 0
    assert _estado(raiz, DOS)["estado"] == "OK" and not _sin_cedula(raiz, "a1")


def test_una_direccion_compartida_sirve_para_cada_una_de_sus_personas():
    exps = {c: Expectativa(cedula=c, nombre=n, base_rtte=5_000_000, correo="equipo@ejemplo.com")
            for c, n in ((UNO, "Ana Ficticia"), (DOS, "Luis Inventado"))}
    mes = Mes(periodo=demo.PERIODO, expectativas=exps)
    for cedula in exps:
        s = Soporte(cedula=cedula, periodo=demo.PERIODO, pagado=True, ibc_pension=2_000_000, ibc_salud=2_000_000,
                    ibc_riesgos=2_000_000, origen_lectura="plantilla")
        assert mes.recibir(s, date(2026, 11, 4), correo_remitente="Equipo@ejemplo.com")[0] == cedula
        assert mes.estados[cedula].estado == Estado.OK


# --- No hay una cédula confirmada ---


def test_una_cedula_fuera_de_la_base_no_se_reemplaza_por_la_del_remitente(raiz):
    _enviar(raiz, "a1", FUERA, _base(raiz)[UNO].correo)
    assert _procesar(raiz)["sin_asignar"] == 1
    assert _sin_cedula(raiz, "a1")
    assert _estado(raiz, UNO)["codigo_error"] == "I-01"  # no pasa a NO ENVIÓ, pero el documento no es suyo
    assert _estado(raiz, DOS)["estado"] == "ESPERADO"    # su nombre está en el documento, pero no basta


@pytest.mark.parametrize("cedula,codigo", [(None, "I-03"), ("DOCUMENTO-NO-COINCIDE", "I-03"), (FUERA, "I-01")])
def test_el_parecido_de_nombre_no_identifica(cedula, codigo):
    mes = Mes(periodo=demo.PERIODO, expectativas={
        UNO: Expectativa(cedula=UNO, nombre="Ana Ficticia Prueba", base_rtte=5_000_000)})
    s = Soporte(cedula=cedula, nombre="Ana Ficticia Prueba", periodo=demo.PERIODO, pagado=True,
                ibc_pension=2_000_000, ibc_salud=2_000_000, ibc_riesgos=2_000_000, origen_lectura="plantilla")
    quien, r = mes.recibir(s, date(2026, 11, 4), "Ana Ficticia Prueba")
    assert quien is None and (r.estado, r.codigo_error) == (Estado.REVISION_MANUAL, codigo)
    assert not mes.estados[UNO].habilita and not mes.soportes


@pytest.mark.parametrize("texto", ["formato nuevo sin documento", f"formato nuevo. Referencia {DOS}"])
def test_sin_plantilla_la_evidencia_no_lleva_cedula(raiz, texto):
    """Ni el remitente ni una cédula suelta en el texto confirman de quién es."""
    _enviar(raiz, "a1", DOS, _base(raiz)[UNO].correo, texto=texto)
    assert _procesar(raiz)["sin_asignar"] == 1
    assert _sin_cedula(raiz, "a1")


@pytest.mark.parametrize("contenido,codigo", [(b"%PDF /Encrypt", "L-04"), (b"archivo cortado", "L-02")])
def test_un_pdf_que_no_abre_no_lleva_la_cedula_del_remitente(raiz, monkeypatch, contenido, codigo):
    monkeypatch.setattr(carpeta_o365, "abrir_con_clave", lambda *_: (None, None))
    _enviar(raiz, "a1", UNO, _base(raiz)[UNO].correo)
    Path(raiz / "01_Entrada" / "a1.txt").unlink()
    (raiz / "01_Entrada" / "a1.pdf").write_bytes(contenido)
    assert _procesar(raiz)["sin_asignar"] == 1
    assert _estado(raiz, UNO)["codigo_error"] == codigo  # sigue protegido de quedar como NO ENVIÓ
    assert _sin_cedula(raiz, "a1")


def test_con_base_anonimizada_se_conserva_el_cruce_por_nombre():
    """Solo para pruebas locales: las cédulas de esa Base no son las de los documentos."""
    mes = Mes(periodo=demo.PERIODO, validar_documento=False, expectativas={
        UNO: Expectativa(cedula=UNO, nombre="Ana Ficticia Prueba", base_rtte=5_000_000)})
    s = Soporte(cedula=FUERA, periodo=demo.PERIODO, pagado=True, ibc_pension=2_000_000, ibc_salud=2_000_000,
                ibc_riesgos=2_000_000, origen_lectura="plantilla")
    assert mes.recibir(s, date(2026, 11, 4), "Ana Ficticia")[0] == UNO
