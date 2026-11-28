"""Visor local del tablero: una página HTML que muestra tablero_AAAA-MM.json sin Office 365.

Sirve para revisar el tablero en un equipo antes de montar SharePoint (docs/TABLERO.md, Fase 2).
Como el tablero de verdad, solo muestra: no calcula estados ni cifras; únicamente da formato
(pesos, porcentajes) a lo que trae el JSON.

La página es un solo archivo, sin conexión a internet: los datos van incrustados en ella. Trae
nombres y cédulas, así que se guarda con los mismos cuidados que el JSON y no se comparte.

Uso:  python -m validador.salidas.visor <tablero_AAAA-MM.json> [--salida visor.html] [--abrir]
"""
from __future__ import annotations

import argparse
import json
import webbrowser
from pathlib import Path

PLANTILLA = r"""<!doctype html>
<html lang="es">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Tablero SS · __PERIODO__</title>
<style>
  :root {
    --fondo: #f6f7f9; --panel: #fff; --texto: #1d2430; --suave: #5d6778; --borde: #dde1e7;
    --acento: #1f5fbf; --ok: #1e7a46; --alerta: #b26a00; --error: #b3261e; --neutro: #5d6778;
    --ok-f: #e6f4ec; --alerta-f: #fdf1de; --error-f: #fbe9e8; --neutro-f: #eef0f3;
  }
  @media (prefers-color-scheme: dark) {
    :root {
      --fondo: #14171c; --panel: #1c2027; --texto: #e6e9ee; --suave: #9aa3b2; --borde: #2e343e;
      --acento: #7fb0ff; --ok: #6fd39a; --alerta: #f0b75a; --error: #ff8a80; --neutro: #9aa3b2;
      --ok-f: #183326; --alerta-f: #3a2c14; --error-f: #3d1d1b; --neutro-f: #262b33;
    }
  }
  * { box-sizing: border-box; }
  body { margin: 0; font: 15px/1.45 system-ui, "Segoe UI", sans-serif; background: var(--fondo); color: var(--texto); }
  header { padding: 20px 28px 0; }
  h1 { font-size: 22px; margin: 0 0 4px; }
  .meta { color: var(--suave); font-size: 13px; }
  nav { display: flex; gap: 4px; padding: 16px 28px 0; border-bottom: 1px solid var(--borde); flex-wrap: wrap; }
  nav button { border: 0; background: none; color: var(--suave); font: inherit; padding: 10px 14px;
    border-bottom: 2px solid transparent; cursor: pointer; }
  nav button[aria-selected="true"] { color: var(--texto); border-bottom-color: var(--acento); font-weight: 600; }
  main { padding: 24px 28px 48px; max-width: 1280px; }
  section[hidden] { display: none; }
  h2 { font-size: 16px; margin: 28px 0 12px; }
  h2:first-child { margin-top: 0; }
  .tarjetas { display: grid; grid-template-columns: repeat(auto-fit, minmax(200px, 1fr)); gap: 12px; }
  .tarjeta { background: var(--panel); border: 1px solid var(--borde); border-radius: 8px; padding: 14px 16px; }
  .tarjeta .etq { color: var(--suave); font-size: 13px; }
  .tarjeta .valor { font-size: 28px; font-weight: 650; font-variant-numeric: tabular-nums; margin-top: 2px; }
  .tarjeta .det { color: var(--suave); font-size: 13px; }
  .barras { background: var(--panel); border: 1px solid var(--borde); border-radius: 8px; padding: 12px 16px; }
  .fila-barra { display: grid; grid-template-columns: 190px 1fr 40px; gap: 10px; align-items: center; padding: 4px 0; }
  .fila-barra .pista { background: var(--neutro-f); height: 10px; border-radius: 5px; overflow: hidden; }
  .fila-barra .relleno { height: 100%; background: var(--acento); border-radius: 5px; }
  .fila-barra .n { text-align: right; font-variant-numeric: tabular-nums; }
  .dos { display: grid; grid-template-columns: repeat(auto-fit, minmax(320px, 1fr)); gap: 16px; }
  .aviso { background: var(--panel); border: 1px solid var(--borde); border-left: 4px solid var(--acento);
    border-radius: 6px; padding: 12px 16px; }
  .ia { display: inline-block; font-size: 12px; color: var(--alerta); background: var(--alerta-f);
    border-radius: 4px; padding: 1px 6px; margin-bottom: 6px; }
  .filtros { display: flex; gap: 10px; flex-wrap: wrap; margin-bottom: 12px; }
  .filtros select, .filtros input { font: inherit; padding: 7px 10px; border: 1px solid var(--borde);
    border-radius: 6px; background: var(--panel); color: var(--texto); }
  .filtros input { min-width: 240px; }
  table { width: 100%; border-collapse: collapse; background: var(--panel); border: 1px solid var(--borde);
    border-radius: 8px; overflow: hidden; }
  th, td { text-align: left; padding: 8px 12px; border-bottom: 1px solid var(--borde); vertical-align: top; }
  th { font-size: 12px; text-transform: uppercase; letter-spacing: .03em; color: var(--suave); font-weight: 600; }
  td:first-child { white-space: nowrap; }
  td.num, th.num { text-align: right; font-variant-numeric: tabular-nums; white-space: nowrap; }
  tbody tr.clic { cursor: pointer; }
  tbody tr.clic:hover { background: var(--neutro-f); }
  tr.detalle td { background: var(--fondo); }
  .estado { display: inline-block; font-size: 12px; font-weight: 600; border-radius: 4px; padding: 2px 7px; white-space: nowrap; }
  .e-ok { color: var(--ok); background: var(--ok-f); }
  .e-alerta { color: var(--alerta); background: var(--alerta-f); }
  .e-error { color: var(--error); background: var(--error-f); }
  .e-neutro { color: var(--neutro); background: var(--neutro-f); }
  dl { display: grid; grid-template-columns: max-content 1fr; gap: 4px 16px; margin: 0; }
  dt { color: var(--suave); }
  dd { margin: 0; }
  .correo { background: var(--panel); border: 1px solid var(--borde); border-radius: 8px; padding: 14px 16px; margin-bottom: 12px; }
  .correo .cab { display: flex; justify-content: space-between; gap: 12px; flex-wrap: wrap; }
  .correo pre { white-space: pre-wrap; font: inherit; margin: 10px 0 0; }
  .vacio { color: var(--suave); padding: 16px 0; }
  .pie { color: var(--suave); font-size: 12px; margin-top: 32px; }
</style>
</head>
<body>
<header>
  <h1 id="titulo"></h1>
  <div class="meta" id="meta"></div>
</header>
<nav role="tablist">
  <button role="tab" data-vista="direccion" aria-selected="true">Dirección</button>
  <button role="tab" data-vista="gh" aria-selected="false">Gestión Humana · casos</button>
  <button role="tab" data-vista="correos" aria-selected="false">Borradores de correo</button>
  <button role="tab" data-vista="contabilidad" aria-selected="false">Contabilidad</button>
</nav>
<main>
  <section id="direccion">
    <div id="resumen"></div>
    <h2>Indicadores del mes</h2>
    <div class="tarjetas" id="tarjetas"></div>
    <div class="dos">
      <div><h2>Casos por estado</h2><div class="barras" id="por-estado"></div></div>
      <div><h2>Revisión manual por código</h2><div class="barras" id="por-codigo"></div>
           <h2>Lectura por carril</h2><div class="barras" id="por-origen"></div></div>
    </div>
  </section>
  <section id="gh" hidden>
    <div class="filtros">
      <select id="f-estado" aria-label="Filtrar por estado"><option value="">Todos los estados</option></select>
      <input id="f-texto" type="search" placeholder="Buscar nombre, cédula o planilla" aria-label="Buscar">
    </div>
    <table>
      <thead><tr><th>Id</th><th>Prestador</th><th>Estado</th><th>Motivo</th>
        <th class="num">IBC requerido</th><th class="num">IBC pagado</th><th class="num">Diferencia</th></tr></thead>
      <tbody id="casos"></tbody>
    </table>
    <p class="meta">Clic en una fila para ver el detalle del caso.</p>
  </section>
  <section id="correos" hidden>
    <p class="meta">Solo lectura. Los correos se aprueban y se envían con el Flujo 2 (Teams); este visor no envía nada.</p>
    <div id="lista-correos"></div>
  </section>
  <section id="contabilidad" hidden>
    <h2>Habilitados para pago</h2>
    <table>
      <thead><tr><th>Id</th><th>Prestador</th><th>Cédula</th><th>Estado</th><th class="num">Base RTTE</th></tr></thead>
      <tbody id="habilitados"></tbody>
    </table>
  </section>
  <p class="pie">Visor local generado desde el JSON del tablero. Muestra lo que calculó el motor; no calcula nada.
    Contiene datos personales: no lo compartas.</p>
</main>
<script id="datos" type="application/json">__DATOS__</script>
<script>
"use strict";
const D = JSON.parse(document.getElementById("datos").textContent);
const ind = D.indicadores || {};
const casos = D.casos || [];
const correos = D.correos || [];

function el(tag, props, ...hijos) {
  const n = document.createElement(tag);
  for (const [k, v] of Object.entries(props || {})) {
    if (k === "class") n.className = v; else if (k === "text") n.textContent = v; else n.setAttribute(k, v);
  }
  for (const h of hijos) if (h != null) n.append(h);
  return n;
}
const pesos = v => v == null ? "—" : (v < 0 ? "-$" : "$") + Math.abs(v).toLocaleString("es-CO");
const pct = v => v == null ? "—" : (v * 100).toLocaleString("es-CO", {maximumFractionDigits: 1}) + " %";
const fecha = s => s ? s.split("T")[0].split("-").reverse().join("/") : "—";

function claseEstado(e) {
  if (e === "OK") return "e-ok";
  if (e === "SIN HONORARIOS") return "e-neutro";
  if (e === "PENDIENTE AJUSTE" || e === "REVISIÓN MANUAL" || e === "PAGO DE MÁS") return "e-alerta";
  return "e-error";
}
const chip = e => el("span", {class: "estado " + claseEstado(e), text: e});

// Encabezado
document.getElementById("titulo").textContent = "Tablero de seguridad social · " + D.periodo;
document.getElementById("meta").textContent =
  "Fecha límite " + fecha(D.fecha_limite) + " · generado " + fecha(D.generado) + " " +
  (D.generado || "").split("T")[1] + " · contrato v" + D.version;

// Pestañas
const botones = document.querySelectorAll("nav button");
botones.forEach(b => b.addEventListener("click", () => {
  botones.forEach(x => x.setAttribute("aria-selected", x === b ? "true" : "false"));
  document.querySelectorAll("main section").forEach(s => s.hidden = s.id !== b.dataset.vista);
}));

// Dirección
const r = D.resumen || {};
if (r.texto) {
  const caja = el("div", {class: "aviso"});
  if (r.origen === "ia") caja.append(el("div", {class: "ia", text: "Texto generado con IA, revisar"}));
  caja.append(el("div", {text: r.texto}));
  document.getElementById("resumen").append(caja);
}
function tarjeta(etq, valor, det) {
  return el("div", {class: "tarjeta"}, el("div", {class: "etq", text: etq}),
    el("div", {class: "valor", text: valor}), det ? el("div", {class: "det", text: det}) : null);
}
const op = ind.oportunidad || {}, hab = ind.habilitados || {};
document.getElementById("tarjetas").append(
  tarjeta("Oportunidad", pct(op.valor), (op.cumplen ?? "—") + " de " + (op.total ?? "—") + " cumplen"),
  tarjeta("Habilitados para pago", pct(hab.valor), (hab.cumplen ?? "—") + " de " + (hab.total ?? "—") + " con honorarios"),
  tarjeta("Sin identificar", String(ind.sin_identificar ?? "—"), "soportes sin cédula en la Base"),
  tarjeta("Borradores por aprobar", String(correos.length), "en Correos/pendientes"),
  tarjeta("Días hábiles al corte", String(ind.dias_habiles_al_corte ?? "—"), "hasta el " + fecha(D.fecha_limite)),
);
function barras(id, conteos) {
  const caja = document.getElementById(id);
  const pares = Object.entries(conteos || {});
  if (!pares.length) { caja.append(el("div", {class: "vacio", text: "Sin casos."})); return; }
  const max = Math.max(...pares.map(p => p[1]));
  for (const [k, n] of pares) {
    const relleno = el("div", {class: "relleno"});
    relleno.style.width = (n / max * 100) + "%";
    caja.append(el("div", {class: "fila-barra"}, el("div", {text: k}),
      el("div", {class: "pista"}, relleno), el("div", {class: "n", text: String(n)})));
  }
}
barras("por-estado", ind.por_estado);
barras("por-codigo", ind.por_codigo);
barras("por-origen", ind.por_origen);

// Gestión Humana
const fEstado = document.getElementById("f-estado"), fTexto = document.getElementById("f-texto");
for (const e of Object.keys(ind.por_estado || {})) fEstado.append(el("option", {value: e, text: e}));
function detalle(c) {
  const dl = el("dl");
  const fila = (k, v) => { if (v != null && v !== "") dl.append(el("dt", {text: k}), el("dd", {text: String(v)})); };
  fila("Cédula", c.cedula); fila("Correo", c.correo); fila("Código de error", c.codigo_error);
  fila("Riesgo", c.riesgo); fila("Especial", c.especial ? "Sí" : "No"); fila("Base RTTE", pesos(c.base_rtte));
  fila("Recibido", fecha(c.fecha_recibido)); fila("Periodo del soporte", c.periodo_soporte);
  fila("Operador", c.operador); fila("Planilla", c.numero_planilla); fila("Lectura", c.origen_lectura);
  fila("Tardío", c.tardio ? "Sí" : "No"); fila("Habilita pago", c.habilita ? "Sí" : "No");
  fila("Archivo", c.archivo);
  if (c.observaciones && c.observaciones.length) fila("Observaciones", c.observaciones.join(" · "));
  const cont = el("div");
  if (c.explicacion) {
    const caja = el("div", {class: "aviso"});
    if (c.explicacion_origen === "ia") caja.append(el("div", {class: "ia", text: "Texto generado con IA, revisar"}));
    caja.append(el("div", {text: c.explicacion}));
    caja.style.marginBottom = "10px";
    cont.append(caja);
  }
  cont.append(dl);
  const m = correos.filter(x => x.caso === c.id);
  if (m.length) cont.append(el("p", {class: "meta", text: "Borrador de correo: " + m.map(x => x.id + " (causal " + x.causal + ")").join(", ")}));
  return cont;
}
function pintarCasos() {
  const tb = document.getElementById("casos");
  tb.replaceChildren();
  const q = fTexto.value.trim().toLowerCase();
  const lista = casos.filter(c => (!fEstado.value || c.estado === fEstado.value) &&
    (!q || [c.nombre, c.cedula, c.numero_planilla, c.id].some(v => v && String(v).toLowerCase().includes(q))));
  if (!lista.length) { tb.append(el("tr", {}, el("td", {colspan: "7", class: "vacio", text: "Ningún caso coincide."}))); return; }
  for (const c of lista) {
    const tr = el("tr", {class: "clic", tabindex: "0"},
      el("td", {text: c.id}), el("td", {text: c.nombre || "—"}), el("td", {}, chip(c.estado)),
      el("td", {text: c.motivo || ""}), el("td", {class: "num", text: pesos(c.ibc_requerido)}),
      el("td", {class: "num", text: pesos(c.ibc_pagado)}), el("td", {class: "num", text: pesos(c.diferencia)}));
    let abierto = null;
    const alternar = () => {
      if (abierto) { abierto.remove(); abierto = null; return; }
      abierto = el("tr", {class: "detalle"}, el("td", {colspan: "7"}, detalle(c)));
      tr.after(abierto);
    };
    tr.addEventListener("click", alternar);
    tr.addEventListener("keydown", e => { if (e.key === "Enter") alternar(); });
    tb.append(tr);
  }
}
fEstado.addEventListener("change", pintarCasos);
fTexto.addEventListener("input", pintarCasos);
pintarCasos();

// Correos
const lc = document.getElementById("lista-correos");
if (!correos.length) lc.append(el("div", {class: "vacio", text: "No hay borradores."}));
for (const m of correos) {
  lc.append(el("div", {class: "correo"},
    el("div", {class: "cab"}, el("strong", {text: m.asunto}),
      el("span", {class: "meta", text: m.id + " · caso " + (m.caso || "—") + " · causal " + m.causal})),
    el("div", {class: "meta", text: "Para: " + (m.para || "—")}),
    el("pre", {text: m.cuerpo})));
}

// Contabilidad
const th = document.getElementById("habilitados");
const habilitados = casos.filter(c => c.habilita);
if (!habilitados.length) th.append(el("tr", {}, el("td", {colspan: "5", class: "vacio", text: "Nadie habilitado todavía."})));
for (const c of habilitados) {
  th.append(el("tr", {}, el("td", {text: c.id}), el("td", {text: c.nombre || "—"}), el("td", {text: c.cedula || "—"}),
    el("td", {}, chip(c.estado)), el("td", {class: "num", text: pesos(c.base_rtte)})));
}
</script>
</body>
</html>
"""


def html(datos: dict) -> str:
    """La página con los datos incrustados. `</` se escapa para que nada cierre el <script>."""
    incrustado = json.dumps(datos, ensure_ascii=False).replace("</", "<\\/")
    periodo = str(datos.get("periodo", "")).replace("<", "").replace("&", "")
    return PLANTILLA.replace("__PERIODO__", periodo).replace("__DATOS__", incrustado)


def escribir(ruta_json: str | Path, ruta_html: str | Path | None = None) -> Path:
    """Lee el JSON del tablero y deja el visor al lado (visor_AAAA-MM.html) o en `ruta_html`."""
    ruta_json = Path(ruta_json)
    datos = json.loads(ruta_json.read_text(encoding="utf-8"))
    destino = Path(ruta_html) if ruta_html else ruta_json.with_name(f"visor_{datos.get('periodo', 'tablero')}.html")
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_text(html(datos), encoding="utf-8")
    return destino


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Visor local del tablero (HTML sin conexión).")
    p.add_argument("json", help="ruta a tablero_AAAA-MM.json")
    p.add_argument("--salida", help="ruta del HTML (por defecto, visor_AAAA-MM.html junto al JSON)")
    p.add_argument("--abrir", action="store_true", help="abrir el visor en el navegador")
    a = p.parse_args(argv)
    destino = escribir(a.json, a.salida)
    print(f"Visor en: {destino}")
    if a.abrir:
        webbrowser.open(destino.resolve().as_uri())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
