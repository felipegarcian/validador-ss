"""Adaptador «carpeta»: el motor trabaja sobre una biblioteca de SharePoint sincronizada.

Power Automate hace la parte de Office 365 (ver docs/AUTOMATIZACION_O365.md):
  - Flujo 1 guarda cada adjunto del buzón compartido en 01_Entrada/ con un .json al lado
    (remitente, asunto, fecha y hora de recepción).
  - Flujo 2 toma cada borrador de Correos/pendientes/, pide aprobación en Teams y, si se
    aprueba, lo envía desde el buzón compartido.
El motor no necesita permisos sobre el buzón ni registrar una aplicación para arrancar.

Cada ejecución es idempotente: reconstruye el mes desde todo lo recibido (68 planillas son
pocas), así que no hay base de datos ni estado escondido. Si una ejecución falla, la
siguiente deja todo igual.

Mes de cada entrega: lo deciden el periodo de la planilla y la fecha en que llegó (`_es_del_mes`),
no el momento en que se cambia --periodo. Así la misma carpeta sirve para todos los meses. El
mes en que se procesó por primera vez queda en su .json, en `periodo_proceso`.

Cierre: desde el día siguiente a la fecha límite, quien sigue ESPERADO pasa a NO ENVIÓ y se
deja su borrador 7.4. Se aplaza si hay errores, si queda una entrega sin procesar o incompleta, o si
la Base es de otro mes, para no decirle a alguien que no envió sin haber revisado todo.

  <raiz>/
    Base para SS*.xlsx                 la deja Contabilidad (la más reciente manda)
    01_Entrada/<id>.pdf + <id>.json     lo escribe Power Automate
    02_Procesados/                      el motor mueve aquí lo leído
    03_Por_revisar/<id>/                caso sin plantilla: paquete_claude.txt
                                        la analista pega respuesta_claude.txt
    Correos/pendientes/<id>-<causal>.json   borradores para el Flujo 2
    Correos/enviados/ y rechazados/     Power Automate los mueve aquí
    Correos/aprobaciones/               quién decidió y cuándo (lo escribe el Flujo 2)
    Salidas/                            Control, Base diligenciada, Formato de Ajuste,
                                        tablero_AAAA-MM.json (datos del tablero) y
                                        visor_AAAA-MM.html (tablero local)
    Auditoria/AAAA-MM/                  registro continuo: bitácora, evidencias, Excel de consulta
                                        y cierres sellados (auditoria.py, docs/AUDITORIA.md)
    salud.json                          última ejecución, conteos y errores
"""
from __future__ import annotations

import json
import re
import shutil
import traceback
from datetime import date, datetime, timedelta, timezone
from email.utils import parseaddr
from pathlib import Path

from .. import auditoria, calendario
from ..conciliacion import Mes
from ..esquema import Estado, Resultado
from ..expectativas import cargar_base, periodo_de_base, totales_de_base
from ..lectura import carril2_asistido as c2
from ..lectura import plantillas
from ..lectura.claves import abrir_con_clave, candidatos_clave, cedula_en_texto, identificar
from ..salidas import archivos_empresa, correos, excel_maestro, tablero, visor

CARPETAS = ["01_Entrada", "02_Procesados", "03_Por_revisar", "Correos/pendientes", "Correos/enviados",
            "Correos/rechazados", "Correos/aprobaciones", "Salidas", "Auditoria"]
COLOMBIA = timezone(timedelta(hours=-5))  # el corte es por fecha de Colombia, sin importar el equipo


def preparar(raiz: str | Path) -> Path:
    raiz = Path(raiz)
    for c in CARPETAS:
        (raiz / c).mkdir(parents=True, exist_ok=True)
    return raiz


def _remitente(valor: str) -> tuple[str, str]:
    """(nombre, correo). Acepta «Ana Gómez», «ana@x.co» o «Ana Gómez <ana@x.co>»."""
    return parseaddr(valor) if "@" in valor else (valor, "")


def _fecha_recibido(valor: str | None) -> date | None:
    """Fecha en Colombia. El Flujo 1 puede mandar la hora en UTC: las 00:30 del 10 son aún el día 9."""
    if not valor:
        return None
    if len(valor) <= 10:
        return date.fromisoformat(valor)
    zona = re.search(r"(Z|[+-]\d\d:?\d\d)$", valor[19:])
    if not zona:
        return datetime.fromisoformat(valor[:19]).date()
    # Outlook manda 7 decimales de segundo y «Z», que Python 3.10 no acepta en fromisoformat.
    hora = datetime.strptime(valor[:19] + zona[1].replace("Z", "+0000"), "%Y-%m-%dT%H:%M:%S%z")
    return hora.astimezone(COLOMBIA).date()


def _mes_que_tocaba(recibido: date | None) -> str | None:
    """El periodo que se estaba entregando en esa fecha: lo de noviembre es de octubre."""
    return calendario.mes_anterior(recibido.year, recibido.month) if recibido else None


def _es_del_mes(periodo: str, leido: str | None, tocaba: str | None, procesado_en: str | None, nueva: bool) -> bool:
    """¿Esta entrega cuenta para `periodo`? `leido` es el periodo de la planilla, si se pudo leer.

    Una planilla puede contar en dos meses: si en noviembre llega la de noviembre, en octubre es
    OTRO PERIODO y en noviembre es válida.
    """
    if leido == periodo:
        return True
    if leido and leido == tocaba:
        return False                   # es correcta para su mes: aquí sería un 7.1 falso
    if procesado_en:
        return procesado_en == periodo
    if tocaba is None:
        return True
    # Nueva: la toma el mes en proceso, salvo que sea de uno posterior (la tarea no ha cambiado de mes).
    return tocaba <= periodo if nueva else tocaba == periodo


def _texto(archivo: Path, remitente: str, texto_correo: str, exps, cedula: str | None) -> tuple[str | None, str | None]:
    """Texto del adjunto. Devuelve (texto, código de error)."""
    if archivo.suffix.lower() == ".txt":
        return archivo.read_text(encoding="utf-8"), None
    abierto, _clave = abrir_con_clave(str(archivo), candidatos_clave(texto_correo, remitente, exps, cedula))
    if abierto is None:
        # Solo se pide la clave si el PDF está cifrado; si no, el archivo está dañado.
        return None, "L-04" if b"/Encrypt" in archivo.read_bytes() else "L-02"
    try:
        return "\n".join(p.extract_text() or "" for p in abierto.pages), None
    finally:
        abierto.close()


def _entradas(raiz: Path) -> list[tuple[Path, dict]]:
    pares = []
    for carpeta in ("02_Procesados", "01_Entrada"):
        for meta in (raiz / carpeta).glob("*.json"):
            adjunto = next((p for p in meta.parent.glob(meta.stem + ".*") if p.suffix != ".json"), None)
            if adjunto:
                pares.append((adjunto, json.loads(meta.read_text(encoding="utf-8"))))
    return sorted(pares, key=lambda x: x[1].get("recibido", ""))


def _por_que_aplazar(raiz: Path, base: Path, mes: Mes, salud: dict, en_espera: set[str]) -> str | None:
    """Motivo para no cerrar todavía, o None si ya se revisó todo lo recibido."""
    de_base = periodo_de_base(base)
    if de_base and de_base != mes.periodo:
        return f"la Base es de {de_base} y se está procesando {mes.periodo}"
    if salud["errores"]:
        return "hay errores por resolver"
    if any(p.stem not in en_espera for p in _archivos(raiz / "01_Entrada")):
        return "hay archivos sin procesar en 01_Entrada"
    procesados = _archivos(raiz / "02_Procesados")
    datos = {p.stem for p in procesados if p.suffix.lower() == ".json"}
    if datos != {p.stem for p in procesados if p.suffix.lower() != ".json"}:
        return "en 02_Procesados falta el archivo o el .json de una entrega"
    return None


def _archivos(carpeta: Path) -> list[Path]:
    """Solo lo que escribe el Flujo 1; OneDrive puede dejar otros archivos, como desktop.ini."""
    return [p for p in carpeta.iterdir() if p.suffix.lower() in (".pdf", ".txt", ".json")]


def _cerrar(raiz: Path, base: Path, mes: Mes, hoy: date, salud: dict, en_espera: set[str]) -> None:
    if hoy <= mes.fecha_limite:
        salud["cierre"] = "abierto"
        return
    motivo = _por_que_aplazar(raiz, base, mes, salud, en_espera)
    if motivo:
        salud["cierre"] = f"aplazado: {motivo}"
        return
    # Con la fecha límite, no con la de hoy: la Bitácora queda igual en cada ejecución.
    mes.cerrar_corte(mes.fecha_limite)
    salud["cierre"] = "cerrado"


def procesar(raiz: str | Path, periodo: str, hoy: date | None = None) -> dict:
    raiz = preparar(raiz)
    hoy = hoy or datetime.now(COLOMBIA).date()
    salud = {"ejecucion": datetime.now().isoformat(timespec="seconds"), "periodo": periodo,
             "procesados": 0, "nuevos": 0, "por_revisar": 0, "leidos_por_ia": 0,
             "sin_asignar": 0, "en_espera": {}, "cierre": "abierto", "errores": []}
    try:
        base = sorted(raiz.glob("Base para SS*.xlsx"), key=lambda p: p.stat().st_mtime)[-1]
    except IndexError:
        salud["errores"].append({"codigo": "I-02", "detalle": "No hay Base para SS en la carpeta."})
        _guardar(raiz / "salud.json", salud)
        return salud
    datos_base = base.read_bytes()  # la evidencia es la Base que se usó, aunque la cambien durante la ejecución
    exps = cargar_base(base)
    info_base = {"periodo": periodo_de_base(base), **totales_de_base(base)}
    mes = Mes(periodo=periodo, expectativas=exps)
    rastro = auditoria.Rastro()
    anterior = calendario.mes_anterior(*map(int, periodo.split("-")))
    en_espera: set[str] = set()  # entregas que esperan a que se procese su mes
    for adjunto, meta in _entradas(raiz):
        try:
            ident = adjunto.stem
            remitente, correo = _remitente(meta.get("remitente") or "")
            de_quien = mes.identificar_remitente(remitente, correo)
            recibido = _fecha_recibido(meta.get("recibido"))
            tocaba, procesado_en = _mes_que_tocaba(recibido), meta.get("periodo_proceso")
            nueva = adjunto.parent.name == "01_Entrada"
            if procesado_en and procesado_en != periodo and tocaba and tocaba < anterior:
                continue  # de otro mes y llegó antes de que empezara este: no hace falta abrirla
            es_ajuste = "ajuste" in meta.get("asunto", "").lower()
            texto, error = _texto(adjunto, remitente, meta.get("cuerpo", ""), exps, de_quien)
            caso = raiz / "03_Por_revisar" / ident

            # 1. Leer, sin cambiar nada todavía: puede ser de otro mes.
            soporte, problemas, esperado = None, None, None
            if texto is not None:
                soporte = plantillas.leer(texto)
                if soporte is None:
                    esperado = exps.get(cedula_en_texto(texto, exps) or de_quien or "")
                    respuesta = caso / "respuesta_claude.txt"
                    if respuesta.exists():
                        soporte, problemas = c2.leer_respuesta(respuesta.read_text(encoding="utf-8"),
                                                               c2.documento_presente(texto, esperado), esperado)
            leido = soporte.periodo if soporte else None
            if not _es_del_mes(periodo, leido, tocaba, procesado_en, nueva):
                # También avisa si ya se había tomado aquí y la respuesta de Claude mostró que es de otro mes.
                if nueva or procesado_en == periodo:
                    en_espera.add(ident)
                    salud["en_espera"][tocaba] = salud["en_espera"].get(tocaba, 0) + 1
                continue

            # 2. Aplicarla a este mes.
            antes = dict(mes.estados)
            if soporte:
                if problemas is not None:  # la leyó Claude y la respuesta pasó las validaciones
                    salud["leidos_por_ia"] += 1
                    (caso / "problemas.txt").unlink(missing_ok=True)
                cedula, resultado = mes.recibir(soporte, recibido, remitente, es_ajuste, correo)
                confirmada = cedula
                if confirmada is None:  # no se sabe de quién es: lo resuelve una persona
                    salud["por_revisar"] += 1
                    caso.mkdir(exist_ok=True)
                    (caso / "motivo.txt").write_text(resultado.motivo, encoding="utf-8")
                elif (caso / "motivo.txt").exists():
                    (caso / "motivo.txt").unlink()  # ya se confirmó; el motivo anterior sigue en la auditoría
            else:
                # Sin leer el documento no hay identidad: el remitente o una cédula suelta no la confirman.
                confirmada = None
                salud["por_revisar"] += 1
                caso.mkdir(exist_ok=True)
                if texto is not None:
                    if problemas is not None:
                        (caso / "problemas.txt").write_text("\n".join(problemas), encoding="utf-8")
                    else:
                        (caso / "paquete_claude.txt").write_text(
                            c2.generar_paquete(texto, periodo, esperado, ident), encoding="utf-8")
                    # REVISIÓN MANUAL L-01, también si la respuesta de Claude tiene problemas
                    cedula, resultado = mes.recibir_texto(texto, recibido, remitente, es_ajuste)
                else:
                    if error == "L-04":
                        cedula, resultado = mes.recibir_sin_abrir(remitente, correo, recibido, adjunto.name)
                    else:
                        cedula, resultado = None, Resultado(
                            estado=Estado.REVISION_MANUAL, codigo_error="L-02",
                            motivo="El PDF no abre. Pide al prestador el archivo original del operador.")
                    (caso / "motivo.txt").write_text(resultado.motivo, encoding="utf-8")
            if confirmada is None:
                salud["sin_asignar"] += 1
                if de_quien:  # envió algo: no puede quedar como NO ENVIÓ, aunque el archivo no sea suyo
                    mes.dejar_en_revision(de_quien, resultado, recibido, adjunto.name)
            salud["procesados"] += 1
            if nueva:
                datos = adjunto.with_suffix(".json")
                shutil.move(str(adjunto), raiz / "02_Procesados" / adjunto.name)
                _guardar(raiz / "02_Procesados" / datos.name, {**meta, "periodo_proceso": periodo})
                datos.unlink()
                salud["nuevos"] += 1
            elif leido == tocaba == periodo != procesado_en:
                _guardar(adjunto.with_suffix(".json"), {**meta, "periodo_proceso": periodo})
            rastro.agregar(auditoria.Entrega(
                id=ident, archivo=raiz / "02_Procesados" / adjunto.name, caso=caso, cedula=confirmada,
                resultado=resultado, recibido=recibido, remitente=meta.get("remitente") or "", soporte=soporte),
                antes, mes)
        except Exception as e:  # un archivo malo no detiene el mes
            salud["errores"].append({"codigo": "L-02", "archivo": adjunto.name, "detalle": str(e),
                                     "traza": traceback.format_exc(limit=2)})
    _cerrar(raiz, base, mes, hoy, salud, en_espera)
    salidas: list[Path] = []
    try:
        salidas = _salidas(raiz, base, mes, salud)
    except PermissionError as e:  # alguien tiene abierto un Excel: el registro sigue y la próxima lo reintenta
        salud["errores"].append({"codigo": "S-02", "detalle": f"No se pudo escribir {Path(e.filename or '').name}: "
                                                              "ciérralo; se reintenta en la próxima ejecución."})
    try:
        auditoria.registrar(raiz, base, datos_base, info_base, mes, rastro, salud, en_espera, salidas,
                            datetime.now(COLOMBIA))
    except Exception as e:  # no detiene el proceso, pero se avisa
        salud["auditoria"] = {"estado": "con error"}
        salud["errores"].append({"codigo": "A-01", "detalle": str(e), "traza": traceback.format_exc(limit=3)})
    _guardar(raiz / "salud.json", salud)
    return salud


def _salidas(raiz: Path, base: Path, mes: Mes, salud: dict) -> list[Path]:
    """Escribe las salidas y devuelve los Excel de esta ejecución."""
    salud["estados"] = mes.resumen()
    salud["habilitados"] = sum(1 for r in mes.estados.values() if r.habilita)
    sal = raiz / "Salidas"
    libros = [
        excel_maestro.escribir(mes, sal / f"Control_SS_{mes.periodo}.xlsx"),
        archivos_empresa.escribir_base(base, mes, sal / f"{base.stem} (diligenciada).xlsx"),
        # Sin pendientes no se escribe: el que quede de antes ya no es de este estado.
        archivos_empresa.escribir_formato_ajuste(mes, sal / f"Formato Ajuste Seguridad social {mes.periodo}.xlsx")]
    ruta_tablero = tablero.escribir(mes, sal / f"tablero_{mes.periodo}.json")  # docs/TABLERO.md
    ya = {p.stem for p in (raiz / "Correos").rglob("*.json")}
    for b in correos.borradores(mes):
        # Sin cédula (sin identificar) se usa el remitente: si no, un borrador taparía a los demás.
        quien = b["cedula"] or re.sub(r"[^\w.@-]", "_", b["para"]) or "sin_remitente"
        nombre = f"{quien}-{b['causal'].replace('.', '_')}-{mes.periodo}"
        if nombre not in ya:
            _guardar(raiz / "Correos" / "pendientes" / f"{nombre}.json", b)
    visor.escribir(ruta_tablero)  # al final: si falla, los borradores ya quedaron
    return [p for p in libros if p]


def _guardar(ruta: Path, datos: dict) -> None:
    # Un asunto puede traer un emoji cortado, que no existe en UTF-8: se reemplaza por «?».
    ruta.write_text(json.dumps(datos, ensure_ascii=False, indent=1, default=str), encoding="utf-8", errors="replace")


def main() -> None:
    import argparse
    ap = argparse.ArgumentParser(description="Procesa la carpeta sincronizada de Seguridad Social.")
    ap.add_argument("raiz")
    ap.add_argument("--periodo", required=True, help="AAAA-MM del periodo de cotización")
    a = ap.parse_args()
    s = procesar(a.raiz, a.periodo)
    print(json.dumps({k: v for k, v in s.items() if k != "errores"}, ensure_ascii=False, default=str))
    for e in s["errores"]:
        print(f"[{e['codigo']}] {e.get('archivo', '')} {e['detalle']}")


if __name__ == "__main__":
    main()
