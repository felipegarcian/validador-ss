"""Carril 2 automático: Claude lee las planillas de formato nuevo sin que la analista copie y pegue.

Lo que cambia frente al diseño del repositorio (docs/CARRIL2_CLAUDE.md) es solo quién hace el
copiar y pegar. Su motor deja `03_Por_revisar/<caso>/paquete_claude.txt` (datos personales
tapados) y lee `respuesta_claude.txt`. Este módulo:

1. Le manda el paquete a Claude solo (aquí con `claude -p`; en producción, con el plan de Claude de la organización
   a través de una clave de API o de Claude Code en el equipo del motor).
2. Valida la respuesta con `carril2_asistido.leer_respuesta` (las mismas reglas del carril 1).
   Si falta algo, le vuelve a preguntar a Claude con el problema, máximo 2 veces.
3. Guarda la propuesta en `claude_propuesta.json` y NO la entrega al motor todavía: la analista
   ve la explicación en palabras simples y lo que el sistema calcularía, y aprueba.
4. Solo al aprobar se escribe `respuesta_claude.txt`; el motor la toma en el siguiente
   ciclo. Claude nunca decide un estado ni calcula una cifra.
5. Aprendizaje: con el caso confirmado, Claude propone una plantilla YAML; se prueba contra lo
   confirmado y queda para que TI la active (igual que en docs/CARRIL2_CLAUDE.md).
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import tempfile
import threading
import time
from datetime import datetime
from pathlib import Path

import yaml

from validador.conciliacion import Mes
from validador.expectativas import cargar_base
from validador.lectura import carril2_asistido as c2
from validador.lectura import plantillas
from validador.reglas import evaluar

MODELO = "sonnet"
CLAUDE = shutil.which("claude") or str(Path.home() / ".local" / "bin" / "claude.exe")
INSTRUCCIONES = """Eres el asistente de lectura de Inspector Pila, el validador de seguridad social.
Transcribes campos de planillas PILA; no decides nada. Los datos personales vienen tapados a propósito.
Responde solo con un bloque ```json."""

SISTEMA_PLANTILLA = """Escribes plantillas YAML para que un sistema lea un formato de planilla PILA sin IA.
Responde solo con un bloque ```yaml, sin explicaciones."""

NOTA_CEDULA = r"""

Incluye también el campo cedula, con tipo texto: un regex que capture el número de documento que sigue a
la etiqueta de identificación del aportante. En este texto aparece tapado como [CEDULA], pero en el documento
real es un número de 6 a 11 dígitos, así que el grupo debe ser (\d{6,11}). Sin la cédula el sistema no
puede confirmar de quién es la planilla."""

EXTRA = """

Además de esas claves, agrega "explicacion_simple": máximo 2 frases y 45 palabras en total, para la analista de Gestión
Humana, sin palabras técnicas (no digas JSON, regex, plantilla ni carril). Di qué tenía de distinto este
documento y dónde encontraste el periodo, el pago y los IBC. No digas si la planilla cumple, no
calcules diferencias ni hables de ajustes: eso lo decide el sistema. Háblale de tú."""

_HILOS: dict[str, threading.Thread] = {}
_CANDADO = threading.Lock()


# ---------------------------------------------------------------- llamada a Claude
def preguntar(texto: str, timeout: int = 150, sistema: str = INSTRUCCIONES) -> str:
    """Una pregunta a Claude sin herramientas ni memoria (suscripción local con `claude -p`)."""
    with tempfile.TemporaryDirectory(prefix="inspector-claude-") as carpeta:
        r = subprocess.run(
            [CLAUDE, "-p", "--model", MODELO, "--system-prompt", sistema, "--no-session-persistence",
             "--output-format", "text", "--disallowedTools",
             "Bash Edit Write Read Glob Grep WebFetch WebSearch Agent NotebookEdit TodoWrite"],
            input=texto, capture_output=True, text=True, encoding="utf-8", timeout=timeout, cwd=carpeta,
            shell=False)
    if r.returncode != 0 and not r.stdout.strip():
        raise RuntimeError((r.stderr or "Claude no respondió").strip()[-300:])
    return r.stdout


def _json(respuesta: str) -> dict:
    bloque = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", respuesta, re.DOTALL)
    crudo = bloque.group(1) if bloque else respuesta[respuesta.find("{"): respuesta.rfind("}") + 1]
    return json.loads(crudo)


# ---------------------------------------------------------------- estado de cada caso
def _estado(caso: Path) -> dict:
    archivo = caso / "claude_propuesta.json"
    if archivo.exists():
        try:
            return json.loads(archivo.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            return {"estado": "leyendo"}
    return {}


def _guardar(caso: Path, datos: dict) -> None:
    tmp = caso / "claude_propuesta.tmp"
    tmp.write_text(json.dumps(datos, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    tmp.replace(caso / "claude_propuesta.json")


def _texto_original(buzon: Path, ident: str) -> str | None:
    for carpeta in ("02_Procesados", "01_Entrada"):
        for ext in (".txt",):
            p = buzon / carpeta / f"{ident}{ext}"
            if p.exists():
                return p.read_text(encoding="utf-8")
    return None


def _meta(buzon: Path, ident: str) -> dict:
    p = buzon / "02_Procesados" / f"{ident}.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}


def _mes(buzon: Path, periodo: str) -> Mes:
    base = sorted(buzon.glob("Base para SS*.xlsx"))[-1]
    return Mes(periodo=periodo, expectativas=cargar_base(base))


# ---------------------------------------------------------------- trabajo de Claude (hilo)
def _leer_caso(buzon: Path, caso: Path, periodo: str) -> None:
    ident = caso.name
    inicio = time.perf_counter()
    paquete = (caso / "paquete_claude.txt").read_text(encoding="utf-8")
    texto = _texto_original(buzon, ident) or ""
    mes = _mes(buzon, periodo)
    from validador.lectura.claves import cedula_en_texto
    esperado = mes.expectativas.get(cedula_en_texto(texto, mes.expectativas) or "")
    meta = _meta(buzon, ident)
    _guardar(caso, {"estado": "leyendo", "desde": datetime.now().isoformat(timespec="seconds"),
                    "remitente": meta.get("remitente"), "archivo": meta.get("archivo")})
    pedido, intentos, problemas, respuesta = paquete + EXTRA, 0, [], ""
    try:
        while intentos < 3:
            intentos += 1
            respuesta = preguntar(pedido)
            soporte, problemas = c2.leer_respuesta(respuesta, c2.documento_presente(texto, esperado), esperado)
            if not problemas:
                break
            pedido = (paquete + EXTRA + "\n\nTu respuesta anterior tenía estos problemas; corrígelos:\n- "
                      + "\n- ".join(problemas))
    except Exception as e:  # si Claude falla, el caso sigue en revisión manual: el proceso no se detiene
        _guardar(caso, {"estado": "fallo", "error": str(e), "remitente": meta.get("remitente"),
                        "archivo": meta.get("archivo")})
        return
    if problemas:
        _guardar(caso, {"estado": "fallo", "error": " ".join(problemas), "intentos": intentos,
                        "remitente": meta.get("remitente"), "archivo": meta.get("archivo")})
        return
    datos = _json(respuesta)
    explicacion = str(datos.pop("explicacion_simple", "") or "").strip()
    # Lo que el sistema calcularía con esos datos: las reglas deterministas, no Claude.
    previo = evaluar(soporte, esperado, periodo, mes.reglas, None, mes.fecha_limite) if esperado else None
    _guardar(caso, {
        "estado": "listo", "explicacion": explicacion, "intentos": intentos,
        "segundos": round(time.perf_counter() - inicio, 1), "modelo": MODELO,
        "remitente": meta.get("remitente"), "archivo": meta.get("archivo"),
        "nombre": esperado.nombre if esperado else None, "cedula": esperado.cedula if esperado else None,
        "leido": {k: datos.get(k) for k in ("periodo", "pagado", "fecha_pago", "ibc_pension", "ibc_salud",
                                            "ibc_riesgos", "tarifa_arl", "tipo_cotizante", "operador",
                                            "numero_planilla")},
        "respuesta": "```json\n" + json.dumps(datos, ensure_ascii=False) + "\n```",
        "calculo": ({"estado": previo.estado.value, "motivo": previo.motivo, "requerido": previo.ibc_requerido,
                     "pagado": previo.ibc_pagado, "diferencia": previo.diferencia, "habilita": previo.habilita}
                    if previo else None),
        "documento_tapado": c2.enmascarar(texto, esperado),
    })


def vigilar(buzon: Path, periodo: str) -> None:
    """Arranca a Claude en cada caso de formato nuevo que todavía no tiene propuesta."""
    for caso in sorted((buzon / "03_Por_revisar").glob("*")):
        if not (caso / "paquete_claude.txt").exists() or (caso / "respuesta_claude.txt").exists():
            continue
        with _CANDADO:
            hilo = _HILOS.get(str(caso))
            if hilo and hilo.is_alive():
                continue
            if _estado(caso).get("estado") in ("listo", "fallo", "rechazado", "aprobado"):
                continue
            hilo = threading.Thread(target=_leer_caso, args=(buzon, caso, periodo), daemon=True)
            _HILOS[str(caso)] = hilo
            _guardar(caso, {"estado": "leyendo"})
            hilo.start()


def casos(buzon: Path) -> list[dict]:
    """Todos los casos del carril 2 con su estado, para la interfaz."""
    salida = []
    for caso in sorted((buzon / "03_Por_revisar").glob("*")):
        e = _estado(caso)
        if e:
            salida.append({"id": caso.name, **e})
    return salida


def firma(buzon: Path) -> str:
    """Cambia cuando algún caso cambia de estado (para refrescar la pantalla)."""
    return "|".join(f"{c['id']}:{c.get('estado')}" for c in casos(buzon))


def aprobar(buzon: Path, ident: str, periodo: str) -> None:
    """La analista confirma: recién ahora el motor recibe la lectura de Claude."""
    caso = buzon / "03_Por_revisar" / ident
    e = _estado(caso)
    (caso / "respuesta_claude.txt").write_text(e["respuesta"], encoding="utf-8")
    e.update(estado="aprobado", aprobado=datetime.now().isoformat(timespec="seconds"))
    _guardar(caso, e)
    threading.Thread(target=_proponer_plantilla, args=(buzon, ident, periodo), daemon=True).start()


def rechazar(buzon: Path, ident: str) -> None:
    caso = buzon / "03_Por_revisar" / ident
    e = _estado(caso)
    e.update(estado="rechazado")
    _guardar(caso, e)


# ---------------------------------------------------------------- aprendizaje: plantilla para TI
def carpeta_plantillas(buzon: Path) -> Path:
    p = buzon / "Plantillas_propuestas"
    p.mkdir(exist_ok=True)
    return p


def _proponer_plantilla(buzon: Path, ident: str, periodo: str) -> None:
    caso = buzon / "03_Por_revisar" / ident
    e = _estado(caso)
    texto = _texto_original(buzon, ident) or ""
    soporte, problemas = c2.leer_respuesta(e["respuesta"])
    if problemas or soporte is None:
        return
    operador = (soporte.operador or "formato nuevo").strip()
    destino = carpeta_plantillas(buzon)
    clave = re.sub(r"[^a-z0-9]+", "-", operador.lower()).strip("-") or "formato"
    if (destino / f"{clave}.json").exists():
        return  # ese formato ya tiene propuesta
    (destino / f"{clave}.json").write_text(json.dumps({"estado": "escribiendo", "operador": operador}),
                                           encoding="utf-8")
    mes = _mes(buzon, periodo)
    esperado = mes.expectativas.get(e.get("cedula") or "")
    campos = ["periodo", "pagado", "tipo_planilla", "tipo_cotizante", "ibc_pension", "ibc_salud",
              "ibc_riesgos", "tarifa_arl", "fecha_pago", "numero_planilla"]
    pedido = c2.generar_paquete_plantilla(texto, soporte, esperado) + NOTA_CEDULA
    try:
        for intento in range(1, 4):  # escribe, se prueba y, si algo no coincide, lo corrige (máx. 3)
            respuesta = preguntar(pedido, sistema=SISTEMA_PLANTILLA)
            bloque = re.search(r"```(?:yaml)?\s*(.*?)```", respuesta, re.DOTALL)
            definicion = yaml.safe_load(bloque.group(1) if bloque else respuesta)
            definicion["estado"] = "borrador"
            plantilla = plantillas.plantilla_desde_yaml(definicion)
            reconoce = plantilla.reconoce(texto)
            leido = plantilla.extraer(texto) if reconoce else None
            prueba = []
            for campo in campos:
                b = getattr(soporte, campo)
                if b is None:
                    continue
                a = getattr(leido, campo) if leido else None
                prueba.append({"campo": campo, "ok": a == b, "obtuvo": str(a), "esperado": str(b)})
            if esperado:  # la identidad: sin cédula, el motor no asigna la planilla a nadie
                a = getattr(leido, "cedula") if leido else None
                prueba.append({"campo": "cedula", "ok": a == esperado.cedula, "obtuvo": str(a),
                               "esperado": "la cédula del documento original"})
            fallas = [p for p in prueba if not p["ok"]]
            if reconoce and not fallas:
                break
            pedido = (c2.generar_paquete_plantilla(texto, soporte, esperado) + NOTA_CEDULA
                      + "\n\nProbé tu plantilla anterior y falló:\n"
                      + ("- La lista «reconoce» no encontró el documento.\n" if not reconoce else "")
                      + "".join(f"- {p['campo']}: obtuvo {p['obtuvo']} y debía ser {p['esperado']}.\n"
                                for p in fallas)
                      + "Corrígela. Tu plantilla anterior era:\n```yaml\n"
                      + yaml.safe_dump(definicion, allow_unicode=True, sort_keys=False) + "```")
        (destino / f"{clave}.yaml").write_text(yaml.safe_dump(definicion, allow_unicode=True, sort_keys=False),
                                              encoding="utf-8")
        resultado = {"estado": "lista" if reconoce and all(p["ok"] for p in prueba) else "revisar",
                     "operador": operador, "reconoce": reconoce, "prueba": prueba, "intentos": intento,
                     "fecha": datetime.now().isoformat(timespec="seconds"), "caso": ident}
    except Exception as ex:
        resultado = {"estado": "fallo", "operador": operador, "error": str(ex)[:300]}
    (destino / f"{clave}.json").write_text(json.dumps(resultado, ensure_ascii=False), encoding="utf-8")


def propuestas(buzon: Path) -> list[dict]:
    salida = []
    for p in sorted(carpeta_plantillas(buzon).glob("*.json")):
        d = json.loads(p.read_text(encoding="utf-8"))
        d["clave"] = p.stem
        y = p.with_suffix(".yaml")
        d["yaml"] = y.read_text(encoding="utf-8") if y.exists() else ""
        salida.append(d)
    return salida


_BASE = len(plantillas.REGISTRO)  # plantillas del repo; las del demo se suman en memoria


def _registrar(definicion: dict) -> None:
    plantillas.REGISTRO.append(plantillas.plantilla_desde_yaml(definicion))


def activar(buzon: Path, clave: str) -> None:
    """Lo que hace TI al aprobar: la plantilla pasa a «activa» y entra al carril 1 (sin Claude).

    En el demo queda en la carpeta del buzón y en memoria; no escribe en plantillas_operador/ del repo.
    En producción, TI la copia a plantillas_operador/ con estado «activa» y hace commit (docs/CARRIL2_CLAUDE.md).
    """
    y = carpeta_plantillas(buzon) / f"{clave}.yaml"
    definicion = yaml.safe_load(y.read_text(encoding="utf-8"))
    definicion["estado"] = "activa"
    y.write_text(yaml.safe_dump(definicion, allow_unicode=True, sort_keys=False), encoding="utf-8")
    _registrar(definicion)
    d = json.loads((carpeta_plantillas(buzon) / f"{clave}.json").read_text(encoding="utf-8"))
    d.update(estado="activa", activada=datetime.now().isoformat(timespec="seconds"))
    (carpeta_plantillas(buzon) / f"{clave}.json").write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")


def recargar_activadas(buzon: Path) -> None:
    """Al abrir la app: vuelve a cargar las plantillas que TI ya activó en este buzón."""
    del plantillas.REGISTRO[_BASE:]
    carpeta = buzon / "Plantillas_propuestas"
    for j in sorted(carpeta.glob("*.json")) if carpeta.exists() else []:
        if json.loads(j.read_text(encoding="utf-8")).get("estado") == "activa" and j.with_suffix(".yaml").exists():
            _registrar(yaml.safe_load(j.with_suffix(".yaml").read_text(encoding="utf-8")))


def olvidar_activadas() -> None:
    """Para repetir el demo: quita de memoria las plantillas que se activaron durante la demostración."""
    del plantillas.REGISTRO[_BASE:]
