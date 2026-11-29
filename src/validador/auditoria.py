"""Registro de auditoría del mes: se actualiza en cada ejecución, no solo al cierre.

  Auditoria/AAAA-MM/
    Registro_auditoria_AAAA-MM.xlsx   consulta al día, con filtros y enlaces (se regenera)
    bitacora.jsonl                    fuente: un hecho por línea; solo se agregan líneas
    evidencias/                       copia de cada archivo, guardada la primera vez que se procesa
    Cierre_AAAA-MM_vNN.xlsx           copia sellada del registro al cerrar, con el acta para firmar

Cada línea de la bitácora lleva la huella (SHA-256) de la anterior y cada evidencia, la de su
contenido: si algo cambia, `verificar` lo detecta. Eso no impide que alguien con permiso de
escritura reemplace la carpeta completa; por eso la huella del acta firmada se guarda aparte y la
carpeta necesita permisos y retención (docs/AUDITORIA.md).

El estado del mes se reconstruye en cada ejecución, pero la bitácora no: se compara con lo último
anotado de cada clave (una persona, una entrega, un correo...) y solo se agrega lo que cambió.
El sistema reúne evidencia y hace controles; la certificación es de quien firma.

Comprobar un mes:  python -m validador.auditoria <raiz>/Auditoria/AAAA-MM [--huella <la del acta>]
"""
from __future__ import annotations

import hashlib
import json
import os
import re
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path

from . import __version__
from .conciliacion import Mes
from .esquema import Estado, Resultado, Soporte

FORMATO = 1
# tipo de evidencia -> subcarpeta
CARPETAS = {"Base del mes": "base", "Planilla": "planillas", "Datos del correo": "recibidos",
            "Lectura asistida": "lectura_asistida", "Correo": "correos", "Aprobación": "aprobaciones",
            "Salida del cierre": "salidas"}
ARCHIVOS_CASO = ("paquete_claude.txt", "respuesta_claude.txt", "problemas.txt", "motivo.txt")
# carpeta del correo -> decisión que debe haber registrado el Flujo 2
DECISION = {"enviados": "Aprobado", "rechazados": "Rechazado"}
_NUEVO = object()


def sha256(datos: bytes) -> str:
    return hashlib.sha256(datos).hexdigest()


def _canonico(valor) -> bytes:
    """Siempre los mismos bytes para el mismo valor, en ASCII.

    Un asunto puede traer caracteres que parten la línea o que no existen en UTF-8; así quedan escapados.
    """
    return json.dumps(valor, sort_keys=True, separators=(",", ":"), default=str).encode("ascii")


def _huella(evento: dict) -> str:
    return sha256(_canonico({k: v for k, v in evento.items() if k != "huella"}))


def escribir_seguro(ruta: Path, datos: bytes) -> None:
    """Escribe en un temporal y lo reemplaza de una vez: un corte no deja el archivo a medias."""
    ruta.parent.mkdir(parents=True, exist_ok=True)
    temporal = ruta.with_name(ruta.name + ".tmp")
    with open(temporal, "wb") as f:
        f.write(datos)
        f.flush()
        os.fsync(f.fileno())
    os.replace(temporal, ruta)


@dataclass
class Entrega:
    """Un adjunto recibido y lo que el motor concluyó de él."""

    id: str
    archivo: Path
    caso: Path
    cedula: str | None  # solo si se confirmó con el documento; nunca la del remitente
    resultado: Resultado
    recibido: date | None
    remitente: str
    soporte: Soporte | None


@dataclass
class Rastro:
    """Une cada entrega con el estado que produjo. Lo llena el adaptador mientras procesa."""

    entregas: list[Entrega] = field(default_factory=list)
    sustento: dict[str, list[str]] = field(default_factory=dict)  # cédula -> entregas que explican su estado

    def agregar(self, entrega: Entrega, antes: dict[str, Resultado], mes: Mes) -> None:
        """`antes` es una copia de `mes.estados` tomada justo antes de aplicar la entrega."""
        self.entregas.append(entrega)
        for cedula, nuevo in mes.estados.items():
            previo = antes[cedula]
            if nuevo is previo:
                continue
            # Procedimiento 4.8: la planilla de ajuste se suma a la original; las dos sustentan el estado.
            # En R-03 no se suman, pero la analista necesita todas para compararlas.
            suma = nuevo.codigo_error == "R-03" or (
                previo.estado == Estado.PENDIENTE_AJUSTE
                and nuevo.estado in (Estado.PENDIENTE_AJUSTE, Estado.AJUSTADO))
            self.sustento[cedula] = (self.sustento.get(cedula, []) if suma else []) + [entrega.id]


def leer(ruta: Path) -> tuple[list[dict], list[str]]:
    """(hechos, problemas de la cadena). Con problemas no se debe agregar nada."""
    eventos: list[dict] = []
    anterior = ""
    try:
        texto = ruta.read_bytes().decode("ascii")
    except UnicodeDecodeError:
        return [], ["La bitácora no se puede leer."]
    if not texto.endswith("\n"):
        return [], ["La bitácora está vacía o le falta el final."]
    lineas = texto[:-1].split("\n")
    for n, linea in enumerate(lineas, start=1):
        try:
            evento = json.loads(linea)
            valido = (evento["n"] == n and evento["anterior"] == anterior
                      and evento["huella"] == _huella(evento))
        except (ValueError, KeyError, TypeError):
            valido = False
        if not valido:
            return eventos, [f"La bitácora cambió o está incompleta desde la línea {n}."]
        eventos.append(evento)
        anterior = evento["huella"]
    return eventos, []


def verificar(carpeta: str | Path) -> tuple[list[dict], list[str], list[str]]:
    """(hechos, problemas de la bitácora, problemas de los archivos)."""
    carpeta = Path(carpeta)
    ruta = carpeta / "bitacora.jsonl"
    if not ruta.exists():
        hay_rastro = (carpeta / "evidencias").exists() or any(carpeta.glob("Cierre_*.xlsx"))
        return [], (["Falta bitacora.jsonl, pero hay evidencias o cierres."] if hay_rastro else []), []
    eventos, cadena = leer(ruta)
    archivos: list[str] = []
    for e in eventos:
        if e["evento"] not in ("EVIDENCIA", "CIERRE SELLADO"):
            continue
        d = e["datos"]
        nombre = d["id"] if e["evento"] == "EVIDENCIA" else f"Cierre v{d['version']:02d}"
        destino = carpeta / d["ruta"]
        if not destino.resolve().is_relative_to(carpeta.resolve()):
            archivos.append(f"{nombre}: la ruta sale de la carpeta.")
        elif not destino.is_file():
            archivos.append(f"{nombre}: falta {d['ruta']}.")
        elif sha256(destino.read_bytes()) != d["sha256"]:
            archivos.append(f"{nombre}: cambió {d['ruta']}.")
    return eventos, cadena, archivos


class Libro:
    """La bitácora de un mes. `anotar` agrega un hecho solo si cambió lo último de su clave."""

    def __init__(self, carpeta: Path, momento: datetime, eventos: list[dict] | None = None):
        self.carpeta, self.momento = Path(carpeta), momento
        self.ruta = self.carpeta / "bitacora.jsonl"
        self.eventos = list(eventos or [])
        self._guardados = len(self.eventos)
        self.actual = {e["clave"]: e["datos"] for e in self.eventos}

    def con(self, prefijo: str) -> dict[str, dict]:
        """Lo vigente de las claves con ese prefijo, sin el prefijo."""
        return {k[len(prefijo):]: v for k, v in self.actual.items() if k.startswith(prefijo) and v is not None}

    @property
    def huella(self) -> str:
        return self.eventos[-1]["huella"] if self.eventos else ""

    def anotar(self, evento: str, clave: str, datos, detalle: str, cedula: str = "", fecha=None) -> bool:
        datos = json.loads(_canonico(datos))
        if self.actual.get(clave, _NUEVO) == datos:
            return False
        hecho = {"n": len(self.eventos) + 1, "registrado": self.momento.isoformat(timespec="seconds"),
                 "fecha": str(fecha) if fecha else None, "evento": evento, "cedula": cedula or "",
                 "detalle": detalle, "clave": clave, "datos": datos, "anterior": self.huella}
        hecho["huella"] = _huella(hecho)
        self.eventos.append(hecho)
        self.actual[clave] = datos
        return True

    def guardar(self) -> bool:
        """Agrega las líneas nuevas. Nunca toca las que ya estaban."""
        nuevos = self.eventos[self._guardados:]
        if not nuevos:
            return False
        previo = self.ruta.read_bytes() if self.ruta.exists() else b""
        lineas = b"".join(_canonico(e) + b"\n" for e in nuevos)
        escribir_seguro(self.ruta, previo + lineas)
        self._guardados = len(self.eventos)
        return True

    def evidencia(self, tipo: str, nombre: str, datos: bytes, cedula: str = "", entrega: str = "",
                  fecha=None) -> str:
        """Guarda una copia del archivo, si es nuevo, y devuelve su código (EV-0001)."""
        huella = sha256(datos)
        clave = f"evidencia/{tipo}/{nombre}/{huella}"
        if clave in self.actual:
            return self.actual[clave]["id"]
        codigo = f"EV-{len(self.con('evidencia/')) + 1:04d}"
        origen = Path(nombre)
        limpio = re.sub(r"[^A-Za-z0-9._-]", "_", origen.stem)[:40]
        sufijo = re.sub(r"[^A-Za-z0-9.]", "", origen.suffix)[:10]
        solo_numeros = re.sub(r"[^0-9]", "", cedula)  # la cédula puede venir de un .json: no define la ruta
        quien = f"{solo_numeros}_" if solo_numeros and not limpio.startswith(solo_numeros) else ""
        ruta = f"evidencias/{CARPETAS[tipo]}/{quien}{limpio}_{huella[:12]}{sufijo}"
        destino = self.carpeta / ruta
        if not destino.exists():
            escribir_seguro(destino, datos)
        if sha256(destino.read_bytes()) != huella:
            raise OSError(f"La copia {ruta} no coincide con el original.")
        self.anotar("EVIDENCIA", clave, {"id": codigo, "tipo": tipo, "nombre": nombre, "entrega": entrega,
                                         "cedula": cedula, "ruta": ruta, "sha256": huella, "bytes": len(datos)},
                    f"{codigo}: se guardó {tipo.lower()} «{nombre}».", cedula, fecha)
        return codigo


# --- Qué se anota ---


def _anotar_base(libro: Libro, mes: Mes, base: str, datos: bytes, info: dict) -> None:
    codigo = libro.evidencia("Base del mes", base, datos)
    libro.anotar("BASE DEL MES", "base", {"archivo": base, "sha256": sha256(datos), "evidencias": [codigo], **info},
                 f"Se usa «{base}»: {info['filas']} filas.")
    libro.anotar("PARÁMETROS", "parametros", {**mes.reglas.model_dump(mode="json"),
                                              "fecha_limite": mes.fecha_limite.isoformat()},
                 f"Parámetros del motor; la fecha límite es {mes.fecha_limite}.")


def _anotar_entregas(libro: Libro, rastro: Rastro, con_error: set[str]) -> None:
    for e in rastro.entregas:
        cedula, r, s = e.cedula or "", e.resultado, e.soporte
        comun = dict(cedula=cedula, entrega=e.id, fecha=e.recibido)
        planilla = libro.evidencia("Planilla", e.archivo.name, e.archivo.read_bytes(), **comun)
        datos_correo = e.archivo.with_suffix(".json")
        evidencias = [planilla, libro.evidencia("Datos del correo", datos_correo.name,
                                                datos_correo.read_bytes(), **comun)]
        for nombre in ARCHIVOS_CASO:
            if (e.caso / nombre).is_file():
                evidencias.append(libro.evidencia("Lectura asistida", f"{e.id}/{nombre}",
                                                  (e.caso / nombre).read_bytes(), **comun))
        datos = {"cedula": cedula, "recibido": str(e.recibido) if e.recibido else None, "remitente": e.remitente,
                 "resultado": r.estado.value, "codigo_error": r.codigo_error, "motivo": r.motivo,
                 "periodo": s.periodo if s else None, "operador": s.operador if s else None,
                 "numero_planilla": s.numero_planilla if s else None,
                 "origen_lectura": s.origen_lectura if s else None,
                 "planilla": planilla, "evidencias": evidencias, "cuenta": True}
        quien = "" if cedula else " No se sabe de quién es."
        libro.anotar("ENTREGA", f"entrega/{e.id}", datos,
                     f"{e.archivo.name}: {r.estado.value}. {r.motivo}{quien}", cedula, e.recibido)
    vigentes = {e.id for e in rastro.entregas} | con_error
    for ident, datos in libro.con("entrega/").items():
        if datos["cuenta"] and ident not in vigentes:
            libro.anotar("ENTREGA RETIRADA", f"entrega/{ident}", {**datos, "cuenta": False},
                         f"{ident}: ya no cuenta para este mes (pasó a otro o no está en la carpeta).",
                         datos["cedula"])


def _anotar_estados(libro: Libro, mes: Mes, rastro: Rastro) -> None:
    entregas = libro.con("entrega/")
    for cedula, r in mes.estados.items():
        exp, clave = mes.expectativas[cedula], f"estado/{cedula}"
        sustento = [entregas[i]["planilla"] for i in rastro.sustento.get(cedula, []) if i in entregas]
        datos = {**r.model_dump(mode="json"), "habilita": r.habilita, "indicador": r.indicador,
                 "nombre": exp.nombre, "base_rtte": exp.base_rtte, "riesgo": exp.riesgo,
                 "especial": exp.especial, "evidencias": sustento}
        previo = libro.actual.get(clave)
        if previo is None:
            detalle = f"{r.estado.value}. {r.motivo}"
        elif previo["estado"] != r.estado.value:
            detalle = f"{previo['estado']} → {r.estado.value}. {r.motivo}"
        else:
            nuevos = json.loads(_canonico(datos))
            cambios = ", ".join(k for k in nuevos if previo.get(k) != nuevos[k])
            detalle = f"Sigue en {r.estado.value}; cambió: {cambios}."
        libro.anotar("ESTADO", clave, datos, detalle, cedula, mes.recibidos.get(cedula))
    for cedula in libro.con("estado/"):
        if cedula not in mes.estados:
            libro.anotar("RETIRADO DE LA BASE", f"estado/{cedula}", None,
                         "La persona ya no está en la Base del mes.", cedula)


def _json(datos: bytes) -> dict:
    try:
        valor = json.loads(datos.decode("utf-8-sig"))
    except ValueError:
        return {}
    return valor if isinstance(valor, dict) else {}


def _anotar_correos(libro: Libro, raiz: Path, periodo: str) -> None:
    hallados: dict[str, Path] = {}
    # Si OneDrive muestra el archivo en dos carpetas mientras lo mueve, vale la decisión final.
    for carpeta in ("pendientes", "rechazados", "enviados"):
        for ruta in sorted((raiz / "Correos" / carpeta).glob(f"*-{periodo}.json")):
            hallados[ruta.stem] = ruta
    for ident, ruta in sorted(hallados.items()):
        contenido = ruta.read_bytes()
        b = _json(contenido)
        cedula = str(b.get("cedula") or "")
        evidencias = [libro.evidencia("Correo", ruta.name, contenido, cedula)]
        decision: dict = {}
        aprobacion = raiz / "Correos" / "aprobaciones" / ruta.name
        if aprobacion.is_file():
            contenido = aprobacion.read_bytes()
            decision = _json(contenido)
            evidencias.append(libro.evidencia("Aprobación", aprobacion.name, contenido, cedula))
        datos = {"cedula": cedula, "estado": ruta.parent.name, "evidencias": evidencias,
                 **{k: b.get(k) for k in ("para", "causal", "asunto")},
                 **{k: decision.get(k) for k in ("decision", "responsable", "fecha", "comentarios")}}
        firma = f" Decisión de {datos['responsable']}: {datos['decision']}." if datos["responsable"] else ""
        libro.anotar("CORREO", f"correo/{ident}", datos,
                     f"Correo {datos['causal']} en «{ruta.parent.name}».{firma}", cedula, datos["fecha"])
    for ident, datos in libro.con("correo/").items():
        if ident not in hallados and datos["estado"] != "no encontrado":
            libro.anotar("CORREO", f"correo/{ident}", {**datos, "estado": "no encontrado"},
                         f"El correo {datos['causal']} ya no está en las carpetas.", datos["cedula"])


def _anotar_ejecucion(libro: Libro, salud: dict, en_espera: set[str]) -> None:
    incidencias = [{k: e.get(k, "") for k in ("codigo", "archivo", "detalle")} for e in salud["errores"]]
    if incidencias or "incidencias" in libro.actual:
        libro.anotar("INCIDENCIA", "incidencias", incidencias,
                     "; ".join(f"[{i['codigo']}] {i['archivo']} {i['detalle']}" for i in incidencias)
                     or "Las incidencias anteriores ya no aparecen.")
    if en_espera or "en_espera" in libro.actual:
        libro.anotar("EN ESPERA", "en_espera", sorted(en_espera),
                     f"Esperan a que se procese su mes: {', '.join(sorted(en_espera))}." if en_espera
                     else "Ya no hay entregas en espera.")
    libro.anotar("CIERRE", "cierre", salud["cierre"], f"El mes está {salud['cierre']}.")


# --- Controles: comparan fuentes; no deciden estados ---


def controles(libro: Libro, mes: Mes, sin_asignar: int) -> list[dict]:
    """Cada control dice CUMPLE o REVISAR, con el motivo. Los atiende una persona."""
    lista: list[dict] = []

    def control(nombre: str, problemas, bien: str) -> None:
        problemas = [str(p) for p in problemas]
        lista.append({"control": nombre, "resultado": "REVISAR" if problemas else "CUMPLE",
                      "detalle": "; ".join(problemas) or bien})

    base, estados = libro.actual["base"], libro.con("estado/")
    entregas = {k: v for k, v in libro.con("entrega/").items() if v["cuenta"]}
    correos = libro.con("correo/")
    total = sum(e["base_rtte"] or 0 for e in estados.values())

    control("La Base es del mes",
            [] if base["periodo"] == mes.periodo else
            [f"El encabezado indica {base['periodo']}." if base["periodo"] else "El encabezado no trae mes y año."],
            f"El encabezado indica {mes.periodo}.")
    control("Todas las filas de la Base están en el registro",
            [] if base["filas"] == len(estados) else
            [f"La Base tiene {base['filas']} filas y el registro {len(estados)} personas: revisa cédulas repetidas."],
            f"{len(estados)} personas.")
    control("Los honorarios del registro suman lo mismo que la Base",
            [] if base["honorarios"] == total else [f"Base: {base['honorarios']}; registro: {total}."],
            f"Suman {total}.")
    control("Todas las personas tienen un resultado",
            [c for c, e in estados.items() if e["estado"] == Estado.ESPERADO.value], "Nadie sigue en ESPERADO.")
    control("No hay casos en revisión manual",
            [c for c, e in estados.items() if e["estado"] == Estado.REVISION_MANUAL.value], "No hay casos abiertos.")
    control("Cada pago habilitado tiene su planilla",
            [c for c, e in estados.items() if e["habilita"] and not e["evidencias"]],
            f"{sum(e['habilita'] for e in estados.values())} habilitados con evidencia.")
    control("Todas las entregas tienen dueño", [f"{sin_asignar} sin asignar."] if sin_asignar else [],
            f"{len(entregas)} entregas asignadas.")
    control("Ninguna planilla sustenta dos pagos ni se suma dos veces", _repetidas(libro, estados, entregas),
            "Se comparó el contenido del archivo, el operador y el número de planilla.")
    control("Las planillas leídas con Claude se compararon con el PDF",
            [f"{v['cedula'] or k} ({v['planilla']})" for k, v in entregas.items() if v["origen_lectura"] == "ia"],
            "No hay planillas leídas con Claude.")
    control("Todos los correos tienen una decisión",
            [f"{k} ({v['estado']})" for k, v in correos.items() if v["estado"] in ("pendientes", "no encontrado")],
            f"{len(correos)} correos con decisión.")
    control("Cada correo enviado o rechazado tiene su decisión, responsable y fecha",
            [k for k, v in correos.items() if v["estado"] in DECISION
             and not (v["decision"] == DECISION[v["estado"]] and v["responsable"] and v["fecha"])],
            "Las decisiones coinciden con la carpeta de cada correo.")
    control("No hay incidencias abiertas",
            [f"[{i['codigo']}] {i['archivo']} {i['detalle']}" for i in libro.actual.get("incidencias") or []],
            "Sin incidencias.")
    return lista


def _repetidas(libro: Libro, estados: dict, entregas: dict) -> list[str]:
    contenido = {e["id"]: e["sha256"] for e in libro.con("evidencia/").values()}
    por_planilla = {e["planilla"]: e for e in entregas.values()}
    vistas: dict[tuple, tuple[str, str]] = {}
    avisos: dict[str, None] = {}
    for cedula, estado in estados.items():
        if not estado["habilita"]:
            continue
        for codigo in estado["evidencias"]:
            e = por_planilla.get(codigo, {})
            llaves: list[tuple] = [("contenido", contenido[codigo])]
            if e.get("numero_planilla"):
                llaves.append(("planilla", e.get("operador"), e["numero_planilla"]))
            for llave in llaves:
                if llave in vistas:
                    otra, otro = vistas[llave]
                    avisos[f"{cedula} ({codigo}) y {otra} ({otro})"] = None
                else:
                    vistas[llave] = (cedula, codigo)
    return list(avisos)


# --- Una ejecución ---


def registrar(raiz: Path, base: Path, datos_base: bytes, info_base: dict, mes: Mes, rastro: Rastro, salud: dict,
              en_espera: set[str], salidas: list[Path], momento: datetime) -> None:
    """Anota lo nuevo, sella el cierre si corresponde y pone al día el Excel.

    Lo que falle queda en `salud`; no detiene el resto del proceso.
    """
    from .salidas import registro_auditoria  # aquí para no crear una importación circular

    carpeta = raiz / "Auditoria" / mes.periodo
    eventos, cadena, archivos = verificar(carpeta)
    salud["errores"] += [{"codigo": "A-02", "detalle": p} for p in cadena + archivos]
    if cadena:
        salud["auditoria"] = {"estado": "detenida: la bitácora cambió"}
        return
    libro = Libro(carpeta, momento, eventos)
    # Se guarda antes que cualquier evidencia: evidencias sin bitácora significa que alguien la borró.
    libro.anotar("INICIO", "inicio", {"formato": FORMATO, "periodo": mes.periodo},
                 f"Se abre el registro de {mes.periodo}.")
    libro.guardar()
    try:
        libro.anotar("VERSIÓN DEL MOTOR", "motor", __version__, f"Motor {__version__}.")
        _anotar_base(libro, mes, base.name, datos_base, info_base)
        _anotar_entregas(libro, rastro, {Path(e["archivo"]).stem for e in salud["errores"] if e.get("archivo")})
        _anotar_estados(libro, mes, rastro)
        _anotar_correos(libro, raiz, mes.periodo)
        _anotar_ejecucion(libro, salud, en_espera)
    finally:
        libro.guardar()  # si algo falla a mitad, lo anotado hasta ahí no se pierde

    consulta = carpeta / f"Registro_auditoria_{mes.periodo}.xlsx"
    if salud["cierre"] == "cerrado" and not salud["errores"]:
        _sellar(libro, mes, salud, salidas, registro_auditoria)
    sello = libro.actual.get("sello")
    salud["auditoria"] = {"estado": "al día", "hechos": len(libro.eventos), "huella": libro.huella,
                          "evidencias": len(libro.con("evidencia/")), "cierre": sello["version"] if sello else None}
    # Se regenera si hay hechos nuevos o si la vez anterior no se pudo escribir.
    if not consulta.exists() or consulta.stat().st_mtime_ns < libro.ruta.stat().st_mtime_ns:
        try:
            escribir_seguro(consulta, registro_auditoria.libro(libro, mes, salud["sin_asignar"]))
        except PermissionError:
            salud["auditoria"]["estado"] = "bitácora al día; el Excel está abierto y se actualizará después"


def _sellar(libro: Libro, mes: Mes, salud: dict, salidas: list[Path], excel) -> None:
    correos = libro.con("correo/")
    # Para no sellar una versión por cada aprobación, las decisiones cuentan cuando ya están todas.
    pendientes = any(c["estado"] == "pendientes" for c in correos.values())
    contenido = sha256(_canonico({
        "base": libro.actual["base"], "parametros": libro.actual["parametros"], "estados": libro.con("estado/"),
        "entregas": libro.con("entrega/"), "correos": sorted(correos) if pendientes else correos}))
    previo = libro.actual.get("sello")
    if previo and previo["contenido"] == contenido:
        return
    evidencias = [libro.evidencia("Salida del cierre", p.name, p.read_bytes()) for p in salidas]
    libro.guardar()
    version = previo["version"] + 1 if previo else 1
    ruta = f"Cierre_{mes.periodo}_v{version:02d}.xlsx"
    datos = excel.libro(libro, mes, salud["sin_asignar"], version)
    escribir_seguro(libro.carpeta / ruta, datos)
    libro.anotar("CIERRE SELLADO", "sello", {
        "version": version, "ruta": ruta, "sha256": sha256(datos), "huella_acta": libro.huella,
        "contenido": contenido, "evidencias": evidencias,
        "por_revisar": sum(c["resultado"] == "REVISAR" for c in controles(libro, mes, salud["sin_asignar"]))},
        f"Se selló el cierre v{version:02d}. Huella del acta: {libro.huella}.")
    libro.guardar()


def main() -> int:
    import argparse
    ap = argparse.ArgumentParser(description="Comprueba que la bitácora y las evidencias de un mes no cambiaron.")
    ap.add_argument("carpeta", help="<raiz>/Auditoria/AAAA-MM")
    ap.add_argument("--huella", help="la huella del acta firmada")
    a = ap.parse_args()
    eventos, cadena, archivos = verificar(a.carpeta)
    problemas = cadena + archivos
    if not eventos and not problemas:
        problemas = ["No hay un registro de auditoría en esa carpeta."]
    if a.huella:
        sello = next((e["datos"] for e in eventos if e["evento"] == "CIERRE SELLADO"
                      and e["datos"]["huella_acta"] == a.huella.strip().lower()), None)
        if sello:
            print(f"La huella del acta es la del cierre v{sello['version']:02d}.")
        else:
            problemas.append("La huella del acta no corresponde a ningún cierre de esta bitácora.")
    for p in problemas:
        print(f"[A-02] {p}")
    if problemas:
        return 1
    evidencias = sum(e["evento"] == "EVIDENCIA" for e in eventos)
    print(f"Sin cambios: {len(eventos)} hechos y {evidencias} evidencias. Huella: {eventos[-1]['huella']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
