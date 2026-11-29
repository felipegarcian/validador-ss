"""Contrato de datos del tablero: tablero_AAAA-MM.json (docs/TABLERO.md, Fase 1).

El tablero solo muestra lo que trae este archivo; no calcula estados ni cifras: por eso aquí
vienen también los grupos, los porcentajes, el plazo, la tabla de ajuste y los totales de
Contabilidad. La versión 2 agregó esos campos. Todo sale del estado del mes (`conciliacion.Mes`) y de los borradores de `correos.py`, igual que el Excel
maestro. Los campos `explicacion` y `resumen` quedan vacíos hasta que exista la capa de IA
(Fase 3); entonces se llenan con su origen.

Los identificadores son estables dentro del mes: c-NN para cada fila de la Base, s-NN para los
soportes sin identificar y m-NN para los correos, en el orden en que los produce el motor.
"""
from __future__ import annotations

import json
from datetime import date, datetime
from pathlib import Path

from .. import calendario
from ..conciliacion import Mes
from ..esquema import HABILITAN, Estado
from ..reglas import calcular_ajuste
from . import correos, verificador

VERSION = 2

# Grupos del tablero. Son excluyentes y suman el total de prestadores con honorarios.
GRUPOS = ("habilitado", "corregir", "revision", "sin_enviar")


def grupo(estado: Estado) -> str:
    """El grupo del tablero al que pertenece un estado del procedimiento."""
    if estado in HABILITAN:
        return "habilitado"
    if estado in (Estado.ESPERADO, Estado.NO_ENVIO):
        return "sin_enviar"
    if estado == Estado.REVISION_MANUAL:
        return "revision"
    if estado == Estado.SIN_HONORARIOS:
        return "sin_honorarios"
    return "corregir"


# Lo que la analista compara contra el PDF.
CAMPOS_SOPORTE = {"pagado", "periodo", "fecha_pago", "tipo_planilla", "tipo_cotizante", "ibc_pension",
                  "ibc_salud", "ibc_riesgos", "tarifa_arl", "intereses_mora"}


def _parte(n: int, total: int) -> dict:
    return {"cumplen": n, "total": total, "valor": round(n / total, 4) if total else None}


def _plazo(mes: Mes, hoy: date, avance: float | None) -> dict:
    """Días hacia el «día clave» del mes siguiente. Es informativo: no cambia ningún estado."""
    anio, numero = calendario.mes_siguiente(mes.periodo)
    dia = mes.reglas.dia_clave
    clave = date(anio, numero, dia)
    transcurrido = round(min(max((hoy - date(anio, numero, 1)).days + 1, 0) / dia, 1), 4)
    return {"dia_clave": clave.isoformat(), "dias_restantes": max((clave - hoy).days, 0),
            "transcurrido": transcurrido, "adelantado": None if avance is None else avance >= transcurrido}


def _contabilidad(mes: Mes) -> dict:
    filas = [(mes.expectativas[c], r) for c, r in mes.estados.items() if r.estado != Estado.SIN_HONORARIOS]
    return {"autorizados": sum(r.habilita for _, r in filas),
            "no_autorizados": sum(not r.habilita for _, r in filas),
            "base_autorizada": sum(e.base_rtte or 0 for e, r in filas if r.habilita),
            "base_no_autorizada": sum(e.base_rtte or 0 for e, r in filas if not r.habilita),
            "pago_de_mas": sum(r.estado == Estado.PAGO_DE_MAS for _, r in filas)}


def _indicadores(mes: Mes, hoy: date) -> dict:
    resultados = list(mes.estados.values())
    con_indicador = [r.indicador for r in resultados if r.indicador is not None]
    con_honorarios = [r for r in resultados if r.estado != Estado.SIN_HONORARIOS]
    habilitados = sum(r.habilita for r in con_honorarios)
    total = len(con_honorarios)
    grupos = {g: _parte(sum(grupo(r.estado) == g for r in con_honorarios), total) for g in GRUPOS}
    avance = _parte(total - grupos["sin_enviar"]["cumplen"], total)
    por_estado: dict[str, int] = {}
    por_codigo: dict[str, int] = {}
    for r in resultados + [c["resultado"] for c in mes.sin_identificar]:
        por_estado[r.estado.value] = por_estado.get(r.estado.value, 0) + 1
        if r.codigo_error:
            por_codigo[r.codigo_error] = por_codigo.get(r.codigo_error, 0) + 1
    por_origen: dict[str, int] = {}
    for lista in mes.soportes.values():
        if lista:
            origen = lista[-1].origen_lectura
            por_origen[origen] = por_origen.get(origen, 0) + 1
    return {
        "oportunidad": _parte(sum(con_indicador), len(con_indicador)),
        "habilitados": _parte(habilitados, total),
        "grupos": grupos,
        "avance": avance,
        "sin_honorarios": len(resultados) - total,
        "plazo": _plazo(mes, hoy, avance["valor"]),
        "por_estado": dict(sorted(por_estado.items())),
        "por_codigo": dict(sorted(por_codigo.items())),
        "por_origen": dict(sorted(por_origen.items())),
        "sin_identificar": len(mes.sin_identificar),
        "dias_habiles_al_corte": calendario.dias_habiles_hasta(hoy, mes.fecha_limite),
    }


def _caso(id_: str, resultado, **extra) -> dict:
    caso = {"id": id_, "estado": resultado.estado.value, "grupo": grupo(resultado.estado),
            "motivo": resultado.motivo, "ajuste": None, "soporte": None, "historial": [],
            "codigo_error": resultado.codigo_error, "ibc_requerido": resultado.ibc_requerido,
            "ibc_pagado": resultado.ibc_pagado, "diferencia": resultado.diferencia, "tardio": resultado.tardio,
            "indicador": resultado.indicador, "habilita": resultado.habilita,
            "aviso_riesgo": resultado.aviso_riesgo, "observaciones": list(resultado.observaciones),
            "explicacion": None, "explicacion_origen": None}
    caso.update(extra)
    return caso


def construir(mes: Mes, generado: datetime | None = None, hoy: date | None = None) -> dict:
    """El contenido completo del tablero para el mes. `generado` y `hoy` se fijan en las pruebas."""
    generado = generado or datetime.now().replace(microsecond=0)
    hoy = hoy or generado.date()

    casos, id_por_cedula = [], {}
    for i, (cedula, exp) in enumerate(mes.expectativas.items(), start=1):
        r = mes.estados[cedula]
        s = (mes.soportes.get(cedula) or [None])[-1]
        id_por_cedula[cedula] = f"c-{i:02d}"
        recibido = mes.recibidos.get(cedula)
        ajuste = None
        if r.estado == Estado.PENDIENTE_AJUSTE and r.ibc_requerido and r.ibc_pagado is not None:
            tabla = calcular_ajuste(r.ibc_requerido, r.ibc_pagado, exp.riesgo, mes.reglas)
            ajuste = [{"concepto": k, **v} for k, v in tabla.items()]
        casos.append(_caso(
            f"c-{i:02d}", r, ajuste=ajuste,
            soporte=s.model_dump(mode="json", include=CAMPOS_SOPORTE) if s else None,
            historial=[{k: b[k] for k in ("fecha", "evento", "detalle")}
                       for b in mes.bitacora if b["cedula"] == cedula],
            cedula=cedula, nombre=exp.nombre, correo=exp.correo or mes.remitentes.get(cedula),
            riesgo=exp.riesgo, especial=exp.especial, base_rtte=exp.base_rtte,
            fecha_recibido=recibido.isoformat() if recibido else None,
            periodo_soporte=s.periodo if s else None, operador=s.operador if s else None,
            numero_planilla=s.numero_planilla if s else None, origen_lectura=s.origen_lectura if s else None))

    # Sin identificar: no tienen fila en la Base. Los que llevan correo se enlazan en orden.
    ids_sin_identificar_con_correo = []
    for j, caso in enumerate(mes.sin_identificar, start=1):
        r = caso["resultado"]
        casos.append(_caso(
            f"s-{j:02d}", r, grupo="sin_identificar", cedula=None, nombre=f"SIN IDENTIFICAR: {caso['remitente'] or caso['correo'] or '?'}",
            correo=caso["correo"] or None, riesgo=None, especial=False, base_rtte=None,
            fecha_recibido=caso["fecha"], periodo_soporte=None, operador=None, numero_planilla=None,
            origen_lectura=None, archivo=caso["archivo"]))
        if correos.causal_de(r):
            ids_sin_identificar_con_correo.append(f"s-{j:02d}")

    lista_correos = []
    pendientes_sin_identificar = iter(ids_sin_identificar_con_correo)
    for k, b in enumerate(correos.borradores(mes), start=1):
        caso_id = id_por_cedula.get(b["cedula"]) if b["cedula"] else next(pendientes_sin_identificar, None)
        lista_correos.append({
            "id": f"m-{k:02d}", "caso": caso_id, "para": b["para"], "causal": b["causal"],
            "asunto": b["asunto"], "cuerpo": b["cuerpo"],
            "cifras": sorted(verificador.cifras(b["asunto"] + "\n" + b["cuerpo"])),
        })

    return {
        "version": VERSION,
        "periodo": mes.periodo,
        "generado": generado.isoformat(),
        "fecha_informe": hoy.isoformat(),
        "fecha_limite": mes.fecha_limite.isoformat(),
        # En curso mientras alguien siga ESPERADO; hasta entonces los indicadores son parciales.
        "en_curso": any(r.estado == Estado.ESPERADO for r in mes.estados.values()),
        "indicadores": _indicadores(mes, hoy),
        "contabilidad": _contabilidad(mes),
        "parametros": mes.reglas.model_dump(),
        "plantillas": [{"causal": k, "asunto": a, "cuerpo": c} for k, (a, c) in correos.PLANTILLAS.items()],
        "casos": casos,
        "correos": lista_correos,
        "resumen": {"texto": None, "origen": None},
    }


def escribir(mes: Mes, ruta: str | Path, generado: datetime | None = None, hoy: date | None = None) -> Path:
    ruta = Path(ruta)
    ruta.parent.mkdir(parents=True, exist_ok=True)
    datos = construir(mes, generado, hoy)
    ruta.write_text(json.dumps(datos, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    return ruta
