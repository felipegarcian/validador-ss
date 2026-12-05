"""Inspector Pila · interfaz web (Rafael González, 29 nov – 2 dic 2026).

Backend: el motor de este repositorio (src/validador), sin cambios. Esta app solo
muestra el contrato de datos del tablero (`salidas/tablero.construir`), deja aprobar correos y
agrega el carril 2 automático: Claude lee los formatos nuevos y explica en simple; la analista
aprueba; las reglas deciden.

Abrir:      doble clic en abrir-inspector-pila.bat  ->  http://127.0.0.1:8510
Presentador: http://127.0.0.1:8510/?control=1  (en otra ventana: hace llegar los correos)
"""
from __future__ import annotations

import base64
import html
import io
import json
import os
import sys
import time
import zipfile
from datetime import date, datetime
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI.parent / "src"))  # el motor de este repositorio
sys.path.insert(1, str(AQUI))

import pandas as pd  # noqa: E402
import streamlit as st  # noqa: E402

import agente_claude as agente  # noqa: E402
import demo_interfaz  # noqa: E402
from validador.adaptadores import carpeta_o365 as motor  # noqa: E402
from validador.salidas import tablero  # noqa: E402

BUZON = Path(os.environ.get("INSPECTOR_BUZON") or AQUI / "buzon-demo")  # otra carpeta = prueba aparte
PERIODO, HOY = demo_interfaz.PERIODO, demo_interfaz.HOY
DIRECCION = "seguridadsocial@empresa.com"
ICONO = AQUI / "assets" / "inspector-pila-icono.png"
LOGO_OSCURO = AQUI / "assets" / "inspector-pila-horizontal-oscuro.png"
APROBACIONES = BUZON / "aprobaciones.json"
CONTROL = BUZON / "control.json"
REPROCESAR = BUZON / "reprocesar.flag"

st.set_page_config(page_title="Inspector Pila", page_icon=str(ICONO), layout="wide",
                   initial_sidebar_state="collapsed")

VERDE, TINTA, NARANJA, CIAN, MORADO, GRIS = "#6aa800", "#16181d", "#f08a24", "#087f9b", "#6B5BFF", "#555c69"
ROJO, BARRA_VERDE, BARRA_GRIS = "#b3261e", "#7fc200", "#c3c9d5"  # paleta del tablero (salidas/recursos/visor.html)

st.markdown(f"""
<style>
html{{font-size:16.5px}}
header[data-testid="stHeader"], #MainMenu, footer, .stDeployButton, [data-testid="stToolbar"],
[data-testid="stDecoration"], [data-testid="stStatusWidget"]{{display:none!important}}
.stApp{{background:#f2f3f7;overflow-x:hidden}}
[data-testid="stMain"],[data-testid="stAppViewContainer"]{{overflow-x:hidden}}
.block-container{{padding-top:0!important;max-width:1240px}}
.barra{{background:#16181d;margin:0 -100vw;padding:16px 100vw 10px;display:flex;align-items:center;justify-content:space-between}}
.barra img{{height:56px}}
.barra .der{{color:#cfd3dd;font-size:.95rem;text-align:right;line-height:1.5}}
.barra .der b{{color:#fff}}
.pill{{display:inline-flex;align-items:center;gap:7px;background:#22252e;border:1px solid #343846;color:#e7e9ef;border-radius:999px;padding:4px 12px;font-size:.85rem}}
.punto{{width:9px;height:9px;border-radius:50%;background:#7AC70C;box-shadow:0 0 0 0 rgba(122,199,12,.6);animation:pulso 1.6s infinite}}
@keyframes pulso{{0%{{box-shadow:0 0 0 0 rgba(122,199,12,.6)}}70%{{box-shadow:0 0 0 9px rgba(122,199,12,0)}}100%{{box-shadow:0 0 0 0 rgba(122,199,12,0)}}}}
.vivo{{color:{GRIS};font-size:.85rem;margin:6px 0 2px;display:flex;align-items:center;gap:8px}}
.vivo .punto{{background:{VERDE}}}
h1.titulo{{font-size:2.05rem;font-weight:800;color:{TINTA};margin:.2rem 0 0;line-height:1.15}}
.sub{{color:{GRIS};font-size:1.05rem;margin:.35rem 0 .8rem}}
.fechas{{color:{GRIS};font-size:.9rem;text-align:right;line-height:1.6;padding-top:8px}}
.kpi{{background:#fff;border:1px solid #dcdfe7;border-radius:16px;padding:16px 18px 12px;min-height:150px}}
.kpi .t{{font-weight:700;color:{TINTA};font-size:1.02rem;display:flex;gap:8px;align-items:center}}
.kpi .v{{font-size:2.6rem;font-weight:800;line-height:1.1;margin-top:6px}}
.kpi .p{{color:{GRIS};font-size:.95rem}}.kpi .a{{color:{GRIS};font-size:.85rem;margin-top:2px}}
.kpi .v{{color:{TINTA}}}
.chip{{display:inline-flex;width:30px;height:30px;border-radius:8px;align-items:center;justify-content:center;font-size:.95rem}}
.kpi.ok .chip{{background:#eff8dc;color:#6aa800}}.kpi.warn .chip{{background:#fcebe9;color:#b3261e}}
.kpi.info .chip{{background:#fef0e1;color:#d07c14}}.kpi.gris .chip{{background:#eceff4;color:#596273}}
.kpi.gris{{border:2px solid #087f9b;background:#e6f8fc}}
.caja{{background:#fff;border:1px solid #dcdfe7;border-radius:16px;padding:18px 20px;margin-bottom:14px}}
.caja .h3{{font-weight:700;margin:0 0 10px;font-size:1.15rem;color:{TINTA}}}
.apilada{{display:flex;height:30px;border-radius:6px;overflow:hidden;background:#e3e6ed;gap:3px}}
.apilada div{{color:#16181d;font-weight:700;font-size:.85rem;display:flex;align-items:center;padding-left:8px;white-space:nowrap}}
.leyenda{{display:flex;gap:16px;flex-wrap:wrap;color:{GRIS};font-size:.88rem;margin:8px 0 14px}}
.leyenda span::before{{content:"";display:inline-block;width:11px;height:11px;border-radius:3px;margin-right:6px;background:var(--c)}}
.fila{{display:flex;justify-content:space-between;font-size:.95rem;margin-top:8px;color:{TINTA}}}
.linea{{height:9px;border-radius:9px;background:#E8EAF0;margin-top:5px}}.linea div{{height:9px;border-radius:9px}}
.nota{{border-radius:12px;padding:10px 14px;margin-top:14px;font-size:.95rem}}
.nota.ok{{background:#eff8dc;color:#16181d}}.nota.warn{{background:#FFF1E6;color:#8a4205}}
.correo{{background:#fff;border:1px solid #dcdfe7;border-left:5px solid #11c9ee;border-radius:12px;padding:9px 13px;margin-bottom:8px;animation:entra .5s cubic-bezier(.05,.7,.1,1)}}
@keyframes entra{{from{{opacity:0;transform:translateY(-8px)}}to{{opacity:1;transform:none}}}}
.correo .hora{{color:{GRIS};font-size:.8rem}}.correo .de{{font-weight:700;color:{TINTA}}}.correo .adj{{color:{GRIS};font-size:.88rem}}
.sello{{display:inline-block;border:2.5px solid {VERDE};color:{VERDE};font-weight:900;border-radius:9px;padding:1px 9px;
 transform:rotate(-5deg);font-size:.88rem;letter-spacing:.04em;float:right;background:#fff}}
.sello.no{{border-color:{ROJO};color:{ROJO}}}.sello.rev{{border-color:#d07c14;color:#d07c14}}.sello.gris{{border-color:#9aa1b2;color:#6b7280}}
.sello.ia{{border-color:{MORADO};color:{MORADO}}}
.nombre{{font-size:1.12rem;font-weight:700;color:{TINTA}}}
.estado{{font-size:1rem;font-weight:600;margin-top:2px}}
.accion{{background:#F6F7FB;border-radius:10px;padding:8px 12px;margin-top:8px;font-size:.95rem}}
.claude{{background:linear-gradient(180deg,#F4F2FF,#fff);border:1px solid #DAD5FF;border-radius:16px;padding:16px 18px;margin-bottom:6px}}
.claude .quien{{display:flex;align-items:center;gap:8px;color:{MORADO};font-weight:800;font-size:.95rem}}
.claude .dice{{font-size:1.05rem;color:{TINTA};line-height:1.5;margin:8px 0 4px}}
.decide{{background:#fff;border:1px solid #E3E6EF;border-radius:12px;padding:10px 14px;margin-top:10px}}
.decide b.e{{font-size:1.05rem}}
.leyendo{{display:flex;align-items:center;gap:10px;color:{MORADO};font-weight:700}}
.giro{{width:18px;height:18px;border:3px solid #DAD5FF;border-top-color:{MORADO};border-radius:50%;animation:gira .9s linear infinite}}
@keyframes gira{{to{{transform:rotate(360deg)}}}}
.dato{{color:{GRIS};font-size:.82rem}}.dato b{{display:block;color:{TINTA};font-size:1rem}}
.mini{{color:{GRIS};font-size:.85rem}}
.lema{{text-align:center;color:{GRIS};margin-top:26px;font-size:.85rem}}
.st-key-nav{{background:#16181d;box-shadow:0 0 0 100vmax #16181d;clip-path:inset(0 -100vmax);margin:0 0 18px;padding:4px 0 0}}
.st-key-nav [data-testid="stButtonGroup"] button{{background:transparent!important;border:none!important;color:#d6d9e2!important;
 font-size:1.02rem;border-radius:0!important;padding:10px 18px 12px!important;border-bottom:3px solid transparent!important}}
.st-key-nav [data-testid="stButtonGroup"] button[aria-checked="true"]{{color:#fff!important;font-weight:700;border-bottom-color:#7fc200!important}}
.st-key-nav [data-testid="stButtonGroup"] button p{{color:inherit!important}}
.st-key-nav [data-testid="stPopoverButton"]{{background:#1d2027;border-color:#333844;color:#fff}}
.st-key-nav [data-testid="stPopoverButton"] p{{color:#fff}}
div[data-testid="stSegmentedControl"] button{{font-size:1rem}}
*[data-stale="true"]{{opacity:1!important;transition:none!important}}
[data-testid="stSpinner"]{{display:none}}
</style>""", unsafe_allow_html=True)

# Estado oficial -> (texto claro, sello, clase, qué hacer)
LECTURA = {
    "OK": ("Al día: pagó lo que corresponde", "200 OK", "", "Nada que hacer. Queda habilitado para el pago."),
    "PAGO DE MÁS": ("Pagó más de lo requerido", "200 OK", "",
                    "Nada que hacer. Contabilidad usa el IBC pagado para la retención."),
    "AJUSTADO": ("Ya corrigió con su ajuste", "200 OK", "", "Nada que hacer. Queda habilitado para el pago."),
    "PENDIENTE AJUSTE": ("Pagó menos de lo requerido", "AJUSTE", "no", "El correo con el cálculo del ajuste está listo."),
    "OTRO PERIODO": ("Mandó la planilla de otro mes", "CORREGIR", "no", "El correo pidiendo la planilla correcta está listo."),
    "PLANILLA INCORRECTA": ("El documento no sirve como soporte", "CORREGIR", "no",
                            "El correo pidiendo la planilla correcta está listo."),
    "NO ENVIÓ": ("No envió planilla a tiempo", "FALTA", "no", "El recordatorio está listo para aprobar."),
    "REVISIÓN MANUAL": ("En revisión: lo decide la analista", "REVISAR", "rev", "Revísalo: el sistema explica por qué."),
    "SIN HONORARIOS": ("No tuvo honorarios este mes", "N/A", "gris", "No aplica este mes."),
    "ESPERADO": ("Aún no ha enviado planilla", "ESPERANDO", "gris", "Todavía está dentro del plazo."),
}


def pesos(v) -> str:
    if v is None:
        return "—"
    return ("-" if v < 0 else "") + "$" + f"{abs(int(v)):,}".replace(",", ".")


def fecha(iso: str | date | None) -> str:
    if not iso:
        return "—"
    d = iso if isinstance(iso, date) else date.fromisoformat(str(iso)[:10])
    return d.strftime("%d/%m/%Y")


def leer_json(ruta: Path, defecto):
    try:
        return json.loads(ruta.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return defecto


def escribir_json(ruta: Path, datos) -> None:
    ruta.write_text(json.dumps(datos, ensure_ascii=False, indent=1), encoding="utf-8")


# ================================================================= motor
def procesar() -> dict:
    """Corre el motor (carpeta_o365) sobre el buzón y arma lo que muestra la app (su contrato de datos)."""
    capturado = {}
    original = motor._salidas

    def espiar(r, b, mes, s):
        capturado["mes"] = mes
        return original(r, b, mes, s)

    motor._salidas = espiar
    try:
        try:
            salud = motor.procesar(BUZON, PERIODO, hoy=HOY)
        except Exception:
            # Si la app se cerró a mitad de escribir un Excel, queda dañado: las salidas se regeneran cada vez.
            for f in (BUZON / "Salidas").glob("*.xlsx"):
                if not zipfile.is_zipfile(f):
                    try:
                        f.unlink()
                    except OSError:
                        pass
            salud = motor.procesar(BUZON, PERIODO, hoy=HOY)
    finally:
        motor._salidas = original
    mes = capturado.get("mes")
    if mes is None:
        return {"error": salud.get("errores")}
    T = tablero.construir(mes, generado=datetime.combine(HOY, datetime.now().time()), hoy=HOY)
    por_nombre = {c["nombre"]: c for c in T["casos"]}
    llegadas = []
    for meta in (BUZON / "02_Procesados").glob("*.json"):
        m = leer_json(meta, {})
        caso = por_nombre.get(m.get("remitente", ""))
        carpeta = BUZON / "03_Por_revisar" / meta.stem
        nuevo_formato = (carpeta / "paquete_claude.txt").exists()
        llegadas.append({"id": meta.stem, "de": m.get("remitente", ""), "archivo": m.get("archivo", ""),
                         "recibido": m.get("recibido", ""), "nuevo_formato": nuevo_formato,
                         "estado": caso["estado"] if caso else None,
                         "aprendido": bool(caso and caso.get("origen_lectura") == "plantilla"
                                           and "PLANILLAYA" in str(caso.get("operador") or "").upper())})
    T["llegadas"] = sorted(llegadas, key=lambda x: x["recibido"], reverse=True)
    T["bitacora"] = mes.bitacora
    T["salud"] = salud
    T["excels"] = {p.name: p.read_bytes() for p in sorted((BUZON / "Salidas").glob("*.xlsx"))}
    T["motivos"] = {c.name: (c / "motivo.txt").read_text(encoding="utf-8")
                    for c in (BUZON / "03_Por_revisar").glob("*") if (c / "motivo.txt").exists()}
    return T


def asegurar_buzon() -> None:
    if not (BUZON / "01_Entrada").exists():
        demo_interfaz.preparar(BUZON)
        agente.olvidar_activadas()
        escribir_json(APROBACIONES, {})
        (BUZON / "generacion.txt").write_text(str(time.time()), encoding="utf-8")


def generacion() -> str:
    try:
        return (BUZON / "generacion.txt").read_text(encoding="utf-8")
    except OSError:
        return ""


def reiniciar() -> None:
    demo_interfaz.preparar(BUZON)
    agente.olvidar_activadas()
    escribir_json(APROBACIONES, {})
    (BUZON / "generacion.txt").write_text(str(time.time()), encoding="utf-8")


# ================================================================= panel del presentador
def panel_presentador():
    asegurar_buzon()
    st.markdown("## 🎬 Panel del presentador")
    st.caption("Ábrelo en otra ventana. Lo que hagas aquí es lo que haría Power Automate al recibir correos: "
               "la ventana principal lo detecta sola. No lo muestres en la grabación.")
    ctrl = leer_json(CONTROL, {})
    cola = demo_interfaz.pendientes_hoy(BUZON)
    c1, c2 = st.columns(2)
    espera = c1.number_input("Segundos de espera antes de que llegue", 0, 30, 3)
    if c1.button("📧 Que llegue UN correo", key="p_uno", type="primary", width="stretch", disabled=not cola):
        escribir_json(CONTROL, {**ctrl, "uno_en": time.time() + espera})
        st.success(f"Llega en {espera} s.")
    if c2.button(f"⏩ Que lleguen los {len(cola)} del día", key="p_cola", width="stretch", disabled=not cola):
        escribir_json(CONTROL, {**ctrl, "cola": len(cola), "siguiente": time.time() + espera})
        st.success(f"Empiezan a llegar en {espera} s, uno cada 2 s.")
    if st.button("🧠 Que llegue otra planilla del formato que aprendió Claude (después de activarlo)", key="p_aprendido",
                 width="stretch"):
        st.success("Llegó." if demo_interfaz.llega_formato_aprendido(BUZON) else "Ya había llegado.")
    st.write("")
    d1, d2 = st.columns(2)
    if d1.button("↺ Volver a empezar (5 nov, 8 a. m.)", key="p_reset", width="stretch"):
        reiniciar()
        escribir_json(CONTROL, {})
        st.success("Listo: el mes volvió al inicio. La ventana principal se actualiza sola.")
    if d2.button("📂 Abrir la carpeta del buzón", key="p_carpeta", width="stretch"):
        os.startfile(BUZON / "01_Entrada")
    st.divider()
    estado_panel()
    st.caption("Guion sugerido: 1) Dirección quieta 3 s → UN correo (sale la notificación) → 2) los del día "
               "(cascada; Claude lee los formatos nuevos) → 3) Gestión Humana: aprobar lo de Claude y un correo → "
               "4) Contabilidad → 5) ⚙️ Cómo funciona: Activar (TI) → 🧠 otra planilla de ese formato: "
               "se lee sola, sin Claude.")


@st.fragment(run_every=3)
def estado_panel():
    ctrl = leer_json(CONTROL, {})
    casos_ia = agente.casos(BUZON)
    st.markdown(f"**Faltan por llegar hoy:** {len(demo_interfaz.pendientes_hoy(BUZON))} correos"
                f"{' · llegando ahora: ' + str(ctrl['cola']) if ctrl.get('cola') else ''} · "
                f"**Claude:** {', '.join(c.get('estado', '?') for c in casos_ia) or 'sin casos todavía'} · "
                f"**Plantillas:** {', '.join(p.get('estado', '?') for p in agente.propuestas(BUZON)) or 'ninguna'}")


# ================================================================= vigilante (ventana principal)
def avisar(texto: str, icono: str = "📧"):
    st.session_state.setdefault("avisos", []).append((texto, icono))


@st.fragment(run_every=2)
def vigilante():
    ctrl = leer_json(CONTROL, {})
    ahora = time.time()
    cambio = False
    if ctrl.get("uno_en") and ahora >= ctrl["uno_en"]:
        ctrl.pop("uno_en")
        demo_interfaz.llega_uno(BUZON)
        cambio = True
    if ctrl.get("cola", 0) > 0 and ahora >= ctrl.get("siguiente", 0):
        if demo_interfaz.llega_uno(BUZON):
            ctrl["cola"] -= 1
            ctrl["siguiente"] = ahora + 1.6
        else:
            ctrl["cola"] = 0
        cambio = True
    if cambio:
        escribir_json(CONTROL, ctrl)

    if st.session_state.get("gen") != generacion():
        st.session_state.gen = generacion()
        st.session_state.pop("T", None)
        st.session_state.vistos = None
        st.rerun(scope="app")

    nuevos = sorted((BUZON / "01_Entrada").glob("*.json"))
    if nuevos or REPROCESAR.exists():
        for meta in nuevos:
            m = leer_json(meta, {})
            avisar(f"**Nuevo correo de {m.get('remitente', '')}** · 📎 {m.get('archivo', '')}")
        REPROCESAR.unlink(missing_ok=True)
        st.session_state.T = procesar()
        agente.vigilar(BUZON, PERIODO)
        st.session_state.firma = agente.firma(BUZON)
        st.rerun(scope="app")

    agente.vigilar(BUZON, PERIODO)
    firma = agente.firma(BUZON)
    if firma != st.session_state.get("firma"):
        antes = st.session_state.get("firma") or ""
        st.session_state.firma = firma
        if ":listo" in firma and firma.count(":listo") > antes.count(":listo"):
            avisar("**Claude leyó una planilla de formato nuevo** · espera tu visto bueno", "🤖")
        st.rerun(scope="app")
    if any(p.get("estado") == "escribiendo" for p in agente.propuestas(BUZON)) != st.session_state.get("escribiendo"):
        st.session_state.escribiendo = not st.session_state.get("escribiendo")
        st.rerun(scope="app")

    llegando = f" · ⏩ llegando correos ({ctrl.get('cola')})" if ctrl.get("cola") else ""
    st.markdown(f"<div class='vivo'><span class='punto'></span>Vigilando el buzón {DIRECCION}{llegando} · "
                f"última revisión {datetime.now().strftime('%H:%M:%S')}</div>", unsafe_allow_html=True)


# ================================================================= piezas
def cabecera(T: dict):
    logo = base64.b64encode(LOGO_OSCURO.read_bytes()).decode()
    estado = "en curso" if T["en_curso"] else "cerrado"
    st.markdown(f"<div class='barra'><img src='data:image/png;base64,{logo}'/>"
                f"<div class='der'>Informe del mes · <b>Octubre 2026 · {estado}</b><br>"
                f"<span class='pill'><span class='punto'></span>Conectado al buzón</span></div></div>",
                unsafe_allow_html=True)


def tarjeta_kpi(col, clase, icono, titulo, n, total, ayuda, destino, filtro):
    pct = round(100 * n / total) if total else 0
    col.markdown(f"<div class='kpi {clase}'><div class='t'><span class='chip'>{icono}</span> {titulo}</div><div class='v'>{n}</div>"
                 f"<div class='p'>{pct} % de {total}</div><div class='a'>{ayuda}</div></div>", unsafe_allow_html=True)
    col.button("Ver quiénes →", key=f"kpi_{titulo}", width="stretch", on_click=ir, args=(destino, filtro))


def ir(vista: str, filtro: str | None = None):
    st.session_state.vista = vista
    if filtro:
        st.session_state.filtro = filtro


def claude_pendientes(casos_ia: list[dict]) -> list[dict]:
    return [c for c in casos_ia if c.get("estado") in ("leyendo", "listo", "fallo")]


# ================================================================= vista: Dirección
def vista_direccion(T: dict, casos_ia: list[dict]):
    ind = T["indicadores"]
    g = ind["grupos"]
    total = ind["avance"]["total"]
    n_ia = len(claude_pendientes(casos_ia))
    a, b = st.columns([3, 1.2])
    a.markdown(f"<h1 class='titulo'>{ind['avance']['cumplen']} de {total} prestadores ya enviaron su planilla</h1>"
               f"<div class='sub'>Pendientes: {g['sin_enviar']['cumplen']} sin enviar, {g['corregir']['cumplen']} por "
               f"corregir y {g['revision']['cumplen']} en revisión. Además, {ind['sin_honorarios']} "
               f"personas sin honorarios, que no cuentan.</div>", unsafe_allow_html=True)
    b.markdown(f"<div class='fechas'>Informe del {fecha(T['fecha_informe'])}<br>Fecha límite: "
               f"{fecha(T['fecha_limite'])}<br>Faltan {ind['dias_habiles_al_corte']} días hábiles</div>",
               unsafe_allow_html=True)
    k = st.columns(4)
    tarjeta_kpi(k[0], "ok", "✓", "Habilitados", g["habilitado"]["cumplen"], total, "Ya se les puede pagar",
                "gh", "aldia")
    tarjeta_kpi(k[1], "warn", "↩", "Deben corregir", g["corregir"]["cumplen"], total,
                "El correo para pedirlo ya está escrito", "gh", "correos")
    tarjeta_kpi(k[2], "info", "⌕", "En revisión", g["revision"]["cumplen"], total,
                f"Decide la analista · {n_ia} ya los leyó Claude" if n_ia else "Decide la analista", "gh",
                "claude" if n_ia else "revision")
    tarjeta_kpi(k[3], "gris", "◷", "Sin enviar", g["sin_enviar"]["cumplen"], total, "Aún dentro del plazo",
                "gh", "sin_enviar")
    st.write("")
    izq, der = st.columns([1.55, 1])
    with izq:
        partes = [("Habilitados", g["habilitado"], BARRA_VERDE), ("Deben corregir", g["corregir"], ROJO),
                  ("En revisión", g["revision"], NARANJA), ("Sin enviar", g["sin_enviar"], BARRA_GRIS)]
        barra = "".join(f"<div style='width:{p['valor'] * 100:.1f}%;background:{c}'>"
                        f"{round(p['valor'] * 100)} %</div>" if p["valor"] >= .07 else
                        f"<div style='width:{p['valor'] * 100:.1f}%;background:{c}'></div>" for _, p, c in partes)
        leyenda = "".join(f"<span style='--c:{c}'>{t}</span>" for t, _, c in partes)
        plazo = ind["plazo"]
        nota = (f"<div class='nota ok'>✓ El mes va por delante del calendario: llegó el "
                f"{round(ind['avance']['valor'] * 100)} % de las planillas y ha pasado el "
                f"{round(plazo['transcurrido'] * 100)} % del plazo.</div>" if plazo.get("adelantado") else
                f"<div class='nota warn'>El mes va por detrás del calendario: conviene recordar a quienes faltan.</div>")
        st.markdown(
            f"<div class='caja'><div class='h3'>Avance del mes</div><div class='apilada'>{barra}</div>"
            f"<div class='leyenda'>{leyenda}</div>"
            f"<div class='fila'><span>Habilitados para pago</span><b>{g['habilitado']['cumplen']} de {total}</b></div>"
            f"<div class='linea'><div style='width:{g['habilitado']['valor'] * 100:.1f}%;background:{BARRA_VERDE}'></div></div>"
            f"<div class='fila'><span>Indicador de oportunidad (parcial)</span><b>{ind['oportunidad']['cumplen']} de "
            f"{ind['oportunidad']['total']}</b></div>"
            f"<div class='linea'><div style='width:{ind['oportunidad']['valor'] * 100:.1f}%;background:#087f9b'></div></div>"
            f"<div class='fila'><span>Plazo hacia el {fecha(plazo['dia_clave'])}</span><b>"
            f"{round(plazo['transcurrido'] * 100)} %</b></div>"
            f"<div class='linea'><div style='width:{plazo['transcurrido'] * 100:.1f}%;background:#596273'></div></div>"
            f"{nota}</div>", unsafe_allow_html=True)
        props = agente.propuestas(BUZON)
        st.markdown(
            f"<div class='caja'><div class='h3'>🤖 Claude este mes</div>"
            f"<div class='mini' style='font-size:.98rem;color:{TINTA}'>Leyó <b>{len(casos_ia)}</b> planillas de "
            f"formatos que el sistema no conocía · <b>{len([c for c in casos_ia if c.get('estado') == 'listo'])}</b> "
            f"esperan tu visto bueno · <b>{len([p for p in props if p.get('estado') in ('lista', 'activa')])}</b> "
            f"formato(s) aprendido(s) para TI.</div><div class='mini' style='margin-top:6px'>Claude solo transcribe y "
            f"explica. El estado y las cifras los calcula el sistema con las reglas del procedimiento, y nada cuenta sin la "
            f"aprobación de una persona.</div></div>", unsafe_allow_html=True)
    with der:
        filas = []
        for l in T["llegadas"][:6]:
            if l["nuevo_formato"]:
                sello, clase, texto = "CLAUDE", "ia", "Formato nuevo: lo lee Claude"
            else:
                texto, sello, clase, _ = LECTURA.get(l["estado"] or "", ("Revisión", "REVISAR", "rev", ""))
                if l.get("aprendido"):
                    texto = "🧠 Formato aprendido: leída en segundos, sin Claude · " + texto
            hora = l["recibido"][11:16]
            dia = "hoy" if l["recibido"][:10] == HOY.isoformat() else fecha(l["recibido"])
            filas.append(f"<div class='correo'><span class='sello {clase}'>{html.escape(sello)}</span>"
                         f"<div class='hora'>{dia} · {hora}</div><div class='de'>{html.escape(l['de'])}</div>"
                         f"<div class='adj'>📎 {html.escape(l['archivo'])}<br>→ {html.escape(texto)}</div></div>")
        st.markdown(f"<div class='caja' style='padding-bottom:10px'><div class='h3'>📬 Llegando al buzón</div>{''.join(filas)}"
                    f"<div class='mini'>{len(T['llegadas'])} correos procesados este mes, sin abrir un PDF.</div></div>",
                    unsafe_allow_html=True)


# ================================================================= vista: Gestión Humana
def bloque_claude(c: dict):
    nombre = c.get("nombre") or c.get("remitente") or "Planilla"
    if c.get("estado") == "leyendo":
        st.markdown(f"<div class='claude'><div class='nombre'>{html.escape(nombre)}</div>"
                    f"<div class='mini'>📎 {html.escape(c.get('archivo') or '')}</div><br>"
                    f"<div class='leyendo'><span class='giro'></span>Claude está leyendo la planilla… "
                    f"(los datos personales van tapados)</div></div>", unsafe_allow_html=True)
        return
    if c.get("estado") == "fallo":
        st.markdown(f"<div class='claude'><div class='nombre'>{html.escape(nombre)}</div>"
                    f"<div class='dice'>Claude no pudo leer esta planilla con seguridad. Queda para revisarla a mano: "
                    f"el proceso sigue con las demás.</div></div>", unsafe_allow_html=True)
        return
    calc, leido = c.get("calculo") or {}, c.get("leido") or {}
    texto, sello, clase, _ = LECTURA.get(calc.get("estado", ""), (calc.get("estado", ""), "", "", ""))
    color = VERDE if calc.get("habilita") else NARANJA
    detalle = calc.get("motivo", "")
    if calc.get("requerido") is not None:
        detalle += f" Requerido {pesos(calc['requerido'])} · pagado {pesos(calc.get('pagado'))}."
    datos = "".join(f"<div class='dato'>{t}<b>{v}</b></div>" for t, v in [
        ("Periodo", leido.get("periodo") or "—"), ("¿Pagada?", "Sí" if leido.get("pagado") else "No"),
        ("Fecha de pago", fecha(leido.get("fecha_pago"))), ("IBC pensión", pesos(leido.get("ibc_pension"))),
        ("IBC salud", pesos(leido.get("ibc_salud"))), ("IBC riesgos", pesos(leido.get("ibc_riesgos")))])
    st.markdown(
        f"<div class='claude'><span class='sello ia'>LEÍDA POR CLAUDE</span>"
        f"<div class='nombre'>{html.escape(nombre)}</div><div class='mini'>📎 {html.escape(c.get('archivo') or '')} · "
        f"operador {html.escape(str(leido.get('operador') or 'desconocido'))}</div>"
        f"<div class='quien' style='margin-top:12px'>🤖 Claude te explica</div>"
        f"<div class='dice'>{html.escape(c.get('explicacion') or '')}</div>"
        f"<div style='display:grid;grid-template-columns:repeat(6,1fr);gap:8px;margin-top:10px'>{datos}</div>"
        f"<div class='decide'>Con esos datos, <b>el sistema</b> calcula: <b class='e' style='color:{color}'>"
        f"{html.escape(texto)}</b><div class='mini'>{html.escape(detalle)}</div></div></div>",
        unsafe_allow_html=True)
    with st.expander("Ver el documento como lo vio Claude (datos personales tapados)"):
        st.code(c.get("documento_tapado") or "", language=None)
    x1, x2, _ = st.columns([1.3, 1.1, 2.6])
    x1.button("✔ Sí, está bien", key=f"ok_{c['id']}", type="primary", width="stretch",
              on_click=aprobar_claude, args=(c["id"],))
    x2.button("No, la reviso yo", key=f"no_{c['id']}", width="stretch",
              on_click=agente.rechazar, args=(BUZON, c["id"]))
    st.caption("Claude solo transcribe. Al aprobar, el sistema aplica las reglas del procedimiento y deja el caso como "
               "cualquier otro (con su correo, si hace falta).")
    st.write("")


def aprobar_claude(ident: str):
    agente.aprobar(BUZON, ident, PERIODO)
    REPROCESAR.write_text("1", encoding="utf-8")
    avisar("**Aprobado.** El sistema aplicó las reglas y Claude está aprendiendo el formato para TI", "✅")


def aprobar_correo(clave: str, estado: str | None, clave_texto: str | None = None):
    ap = leer_json(APROBACIONES, {})
    if estado:
        ap[clave] = {"estado": estado, "texto": st.session_state.get(clave_texto) if clave_texto else None,
                     "cuando": datetime.now().isoformat(timespec="seconds")}
    else:
        ap.pop(clave, None)
    escribir_json(APROBACIONES, ap)


def tarjeta_caso(c: dict):
    texto, sello, clase, accion = LECTURA.get(c["estado"], (c["estado"], c["estado"], "gris", ""))
    st.markdown(f"<span class='sello {clase}'>{sello}</span><div class='nombre'>{html.escape(c['nombre'])}</div>"
                f"<div class='estado'>{html.escape(texto)}</div>"
                f"<div class='mini'>{html.escape(c['motivo'])}{' · ⏰ llegó tarde' if c.get('tardio') else ''}</div>",
                unsafe_allow_html=True)


def vista_gestion(T: dict, casos_ia: list[dict]):
    casos = T["casos"]
    ap = leer_json(APROBACIONES, {})
    correos = T["correos"]
    por_id = {c["id"]: c for c in casos}
    pend_correo = [m for m in correos if f"{m['caso']}|{m['causal']}" not in ap]
    ia = claude_pendientes(casos_ia)
    ids_ia = {c.get("cedula") for c in ia}
    revision = [c for c in casos if c["grupo"] == "revision" and c["cedula"] not in ids_ia]
    aldia = [c for c in casos if c["grupo"] == "habilitado"]
    sin = [c for c in casos if c["grupo"] == "sin_enviar"]
    opciones = {"claude": f"🤖 Claude te necesita · {len([c for c in ia if c.get('estado') == 'listo'])}",
                "correos": f"✉️ Correos por aprobar · {len(pend_correo)}",
                "revision": f"🔍 En revisión · {len(revision)}",
                "aldia": f"✅ Al día · {len(aldia)}", "sin_enviar": f"⏳ Sin enviar · {len(sin)}"}
    if st.session_state.get("filtro") not in opciones:
        st.session_state.filtro = st.session_state.get("filtro_prev") or ("claude" if ia else "correos")
    st.session_state.filtro_prev = st.session_state.filtro
    st.markdown("<h1 class='titulo'>Casos por atender</h1><div class='sub'>Primero lo que necesita tu visto bueno. "
                "Nada sale sin tu clic.</div>", unsafe_allow_html=True)
    LATIDO = ('.st-key-filtros [data-testid="stButtonGroup"] button:first-child{border-color:#6B5BFF!important;'
              'animation:llama 1.6s infinite}@keyframes llama{0%{box-shadow:0 0 0 0 rgba(107,91,255,.45)}'
              '70%{box-shadow:0 0 0 12px rgba(107,91,255,0)}100%{box-shadow:0 0 0 0 rgba(107,91,255,0)}}')
    # Botones grandes tipo «chip», como los del tablero: el elegido se rellena en oscuro; si Claude
    # tiene algo esperando y no estás en ese filtro, su botón late para llamar la atención.
    late = ia and any(c.get("estado") == "listo" for c in ia) and st.session_state.filtro != "claude"
    st.markdown(f"""<style>
.st-key-filtros [data-testid="stButtonGroup"] > div{{gap:10px!important;flex-wrap:wrap}}
.st-key-filtros [data-testid="stButtonGroup"] button{{border-radius:999px!important;border:1.5px solid #dcdfe7!important;
 background:#fff!important;padding:12px 20px!important;min-height:48px;box-shadow:0 1px 2px rgba(22,24,29,.06);
 transition:transform .15s cubic-bezier(.05,.7,.1,1),box-shadow .15s,border-color .15s,background .15s}}
.st-key-filtros [data-testid="stButtonGroup"] button p{{font-size:1.05rem!important;font-weight:600;color:#16181d}}
.st-key-filtros [data-testid="stButtonGroup"] button:hover{{border-color:#16181d!important;transform:translateY(-2px);
 box-shadow:0 6px 16px rgba(22,24,29,.12)}}
.st-key-filtros [data-testid="stButtonGroup"] button:active{{transform:translateY(0) scale(.98)}}
.st-key-filtros [data-testid="stButtonGroup"] button[aria-checked="true"]{{background:#16181d!important;border-color:#16181d!important;
 box-shadow:0 6px 16px rgba(22,24,29,.22)}}
.st-key-filtros [data-testid="stButtonGroup"] button[aria-checked="true"] p{{color:#fff!important}}
{LATIDO if late else ''}
</style>""", unsafe_allow_html=True)
    with st.container(key="filtros"):
        filtro = st.segmented_control("Filtro", list(opciones), format_func=opciones.get, key="filtro",
                                      label_visibility="collapsed") or "claude"
    st.write("")

    if filtro == "claude":
        if not ia:
            st.success("Nada pendiente: Claude no tiene planillas esperando tu visto bueno.")
        for c in ia:
            bloque_claude(c)
        hechos = [c for c in casos_ia if c.get("estado") in ("aprobado", "rechazado")]
        if hechos:
            st.caption("Ya revisadas: " + " · ".join(
                f"{c.get('nombre')} ({'aprobada' if c['estado'] == 'aprobado' else 'a revisión manual'})" for c in hechos))

    elif filtro == "correos":
        if not correos:
            st.success("No hay correos por enviar.")
        aprobados = len([m for m in correos if ap.get(f"{m['caso']}|{m['causal']}", {}).get("estado") == "aprobado"])
        st.markdown(f"El sistema redactó **{len(correos)} correos** con el cálculo de cada caso · "
                    f"**{aprobados} aprobados**. Léelo, edítalo si quieres y aprueba.")
        for m in correos:
            clave = f"{m['caso']}|{m['causal']}"
            c = por_id.get(m["caso"]) or {"nombre": m["para"], "estado": "", "motivo": "", "ajuste": None}
            hecho = ap.get(clave)
            with st.container(border=True):
                if c.get("estado"):
                    tarjeta_caso(c)
                else:
                    st.markdown(f"**{html.escape(m['para'] or '')}**")
                if hecho:
                    st.markdown(f"{'✅ Aprobado y enviado' if hecho['estado'] == 'aprobado' else '↩️ No se envía'} · "
                                f"para {m['para'] or '(completar correo)'}")
                    st.button("Deshacer", key=f"un_{clave}", on_click=aprobar_correo, args=(clave, None))
                    continue
                if c.get("ajuste"):
                    with st.expander("Ver el cálculo del ajuste"):
                        st.dataframe(pd.DataFrame([{"Concepto": f["concepto"], "Requerido": pesos(f["requerido"]),
                                                    "Pagado": pesos(f["pagado"]), "Ajuste": pesos(f["ajuste"])}
                                                   for f in c["ajuste"]]), hide_index=True, width="stretch")
                st.markdown(f"<div class='mini'>Para: <b>{html.escape(m['para'] or 'falta el correo: complétalo')}</b>"
                            f" · Asunto: {html.escape(m['asunto'])}</div>", unsafe_allow_html=True)
                tk = f"txt_{clave}"
                st.text_area("Mensaje", m["cuerpo"], height=150, key=tk, label_visibility="collapsed")
                x1, x2, _ = st.columns([1.3, 1, 3])
                x1.button("✔ Aprobar y enviar", key=f"ap_{clave}", type="primary", width="stretch",
                          on_click=aprobar_correo, args=(clave, "aprobado", tk))
                x2.button("No enviar", key=f"de_{clave}", width="stretch",
                          on_click=aprobar_correo, args=(clave, "devuelto"))
        st.caption("En producción, Power Automate envía el correo desde el buzón compartido después de tu aprobación "
                   "(o te llega como aprobación en Teams). Las cifras del correo las calculó el sistema.")

    elif filtro == "revision":
        if not revision:
            st.success("Nada en revisión manual.")
        cols = st.columns(2)
        for i, c in enumerate(revision):
            with cols[i % 2], st.container(border=True):
                tarjeta_caso(c)
                st.markdown(f"<div class='accion'>👉 {html.escape(LECTURA['REVISIÓN MANUAL'][3])}</div>",
                            unsafe_allow_html=True)

    elif filtro == "aldia":
        st.markdown(f"**{len(aldia)} prestadores habilitados para el pago.** No necesitan nada.")
        st.dataframe(pd.DataFrame([{
            "Prestador": c["nombre"], "Estado": LECTURA.get(c["estado"], (c["estado"],))[0],
            "IBC requerido": pesos(c["ibc_requerido"]), "IBC pagado": pesos(c["ibc_pagado"]),
            "Leída por": {"ia": "🤖 Claude", "plantilla": "Sistema", "manual": "Persona"}.get(c["origen_lectura"], "—"),
            "Recibida": fecha(c["fecha_recibido"])} for c in aldia]), hide_index=True, width="stretch",
            height=min(38 * len(aldia) + 40, 560))

    else:
        st.markdown(f"**{len(sin)} prestadores aún no envían su planilla.** Están dentro del plazo hasta el "
                    f"{fecha(T['fecha_limite'])}; ese día el sistema les redacta el recordatorio.")
        st.dataframe(pd.DataFrame([{"Prestador": c["nombre"], "IBC requerido": pesos(c["ibc_requerido"]),
                                    "Correo": c["correo"] or "sin correo en la Base"} for c in sin]),
                     hide_index=True, width="stretch", height=min(38 * len(sin) + 40, 560))


# ================================================================= vista: Contabilidad
def vista_contabilidad(T: dict):
    habil = [c for c in T["casos"] if c["habilita"]]
    con = T["contabilidad"]
    st.markdown(f"<h1 class='titulo'>IBC real para la retención en la fuente</h1><div class='sub'>"
                f"{len(habil)} prestadores habilitados. Contabilidad ya no abre ningún PDF.</div>", unsafe_allow_html=True)
    k = st.columns(3)
    for col, (t, v, a) in zip(k, [("Autorizados para pago", con["autorizados"], pesos(con["base_autorizada"]) + " en honorarios"),
                                  ("No autorizados todavía", con["no_autorizados"], pesos(con["base_no_autorizada"]) + " en espera"),
                                  ("Pagaron de más", con["pago_de_mas"], "Se usa el IBC pagado")]):
        col.markdown(f"<div class='kpi {'ok' if 'Autorizados' in t else 'neutro'}' style='min-height:120px'>"
                     f"<div class='t'>{t}</div><div class='v'>{v}</div><div class='a'>{a}</div></div>",
                     unsafe_allow_html=True)
    st.write("")
    tabla = pd.DataFrame([{"Prestador": c["nombre"], "Cédula": c["cedula"], "Honorarios": c["base_rtte"],
                           "IBC pagado": c["ibc_pagado"], "Estado": c["estado"]} for c in habil])
    vista = tabla.assign(**{"Honorarios": tabla["Honorarios"].map(pesos), "IBC pagado": tabla["IBC pagado"].map(pesos)})
    st.dataframe(vista, hide_index=True, width="stretch", height=min(38 * len(habil) + 40, 520))
    st.download_button("⬇ Descargar para Contabilidad (CSV)", tabla.to_csv(index=False).encode("utf-8-sig"),
                       f"IBC_{PERIODO}.csv", "text/csv", type="primary")


# ================================================================= ⚙️ cómo funciona
def como_funciona(T: dict):
    p = T["parametros"]
    st.markdown("**Parámetros con los que trabaja** (procedimiento de referencia)")
    st.markdown(f"- IBC = **{int(p['porcentaje_ibc'] * 100)} %** de los honorarios, mínimo 1 SMMLV "
                f"(**{pesos(p['smmlv'])}**)\n- Tolerancia por debajo: **{pesos(p['tolerancia_abajo'])}**\n"
                f"- Fecha límite: **{p['dia_habil_corte']}.º día hábil** del mes siguiente\n"
                f"- Tarifas: pensión {p['tarifa_pension'] * 100:.0f} %, salud "
                f"{str(round(p['tarifa_salud'] * 100, 1)).replace('.', ',')} %, "
                f"ARL {str(p['tarifa_arl']['II']).replace('.', ',')} % (riesgo II)")
    st.divider()
    st.markdown("**🧠 Formatos que aprendió Claude** (los activa TI)")
    props = agente.propuestas(BUZON)
    if not props:
        st.caption("Cuando apruebas una planilla que leyó Claude, Claude escribe la regla para leer ese formato "
                   "sin IA. TI la prueba y la activa.")
    for pr in props:
        e = pr.get("estado")
        if e == "escribiendo":
            st.markdown(f"🤖 Claude está escribiendo la regla para **{pr['operador']}**…")
            continue
        if e == "fallo":
            st.markdown(f"⚠️ **{pr['operador']}**: Claude no logró la regla. Sigue leyéndolo Claude, con tu visto bueno.")
            continue
        ok = sum(1 for x in pr.get("prueba", []) if x["ok"])
        tot = len(pr.get("prueba", []))
        st.markdown(f"**{pr['operador']}** · probada contra lo que aprobaste: **{ok} de {tot}** campos iguales"
                    + (f" (en {pr.get('intentos')} intentos)" if pr.get("intentos", 1) > 1 else ""))
        if e == "activa":
            st.success("Activa: este formato ya se lee en segundos, sin Claude.")
        elif e == "lista":
            st.button("✔ Activar (TI)", key=f"act_{pr['clave']}", on_click=agente.activar, args=(BUZON, pr["clave"]),
                      type="primary")
        else:
            st.warning("Algún campo no coincide: TI la revisa antes de activarla.")
        with st.expander("Ver la regla (YAML)"):
            st.code(pr["yaml"], language="yaml")
    st.divider()
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for nombre, contenido in T["excels"].items():
            z.writestr(nombre, contenido)
        for m in T["correos"]:
            z.writestr(f"correos/{m['id']}-{m['causal']}.txt", f"Para: {m['para']}\nAsunto: {m['asunto']}\n\n{m['cuerpo']}")
    st.download_button("⬇ Todo el mes (.zip): Excel del mes y correos", buf.getvalue(), f"Inspector_Pila_{PERIODO}.zip",
                       width="stretch")
    with st.expander("📜 Bitácora: cada decisión queda registrada"):
        st.dataframe(pd.DataFrame(T["bitacora"]), hide_index=True, width="stretch")
    st.markdown("[🎬 Panel del presentador](?control=1)")


# ================================================================= página
if st.query_params.get("control"):
    panel_presentador()
    st.stop()

asegurar_buzon()
if "T" not in st.session_state:
    agente.recargar_activadas(BUZON)
    st.session_state.T = procesar()
    st.session_state.gen = generacion()
    agente.vigilar(BUZON, PERIODO)
    st.session_state.firma = agente.firma(BUZON)
T = st.session_state.T
if "error" in T:
    st.error(f"No se pudo procesar el buzón: {T['error']}")
    st.stop()

for texto, icono in st.session_state.pop("avisos", []):
    st.toast(texto, icon=icono)

cabecera(T)
casos_ia = agente.casos(BUZON)
n_gh = (len([c for c in casos_ia if c.get("estado") == "listo"])
        + len([m for m in T["correos"] if f"{m['caso']}|{m['causal']}" not in leer_json(APROBACIONES, {})]))
VISTAS = {"dir": "📊 Dirección", "gh": f"👥 Gestión Humana · {n_gh}", "conta": "💰 Contabilidad"}
if st.session_state.get("vista") not in VISTAS:  # un segundo clic en la misma vista la deselecciona
    st.session_state.vista = st.session_state.get("vista_prev", "dir")
st.session_state.vista_prev = st.session_state.vista
nav = st.container(key="nav")
n1, n2 = nav.columns([4, 1], vertical_alignment="center")
with n1:
    vista = st.segmented_control("Vista", list(VISTAS), format_func=VISTAS.get, key="vista",
                                 label_visibility="collapsed") or "dir"
with n2:
    with st.popover("⚙️ Cómo funciona", width="stretch"):
        como_funciona(T)
vigilante()

if vista == "dir":
    vista_direccion(T, casos_ia)
elif vista == "gh":
    vista_gestion(T, casos_ia)
else:
    vista_contabilidad(T)

st.markdown("<div class='lema'>Prototipo · datos de ejemplo · la IA lee, las reglas deciden y la persona aprueba<br>"
            "Inspector Pila · HTTP 200 Solutions · que cada planilla responda <b>200 OK</b></div>",
            unsafe_allow_html=True)
