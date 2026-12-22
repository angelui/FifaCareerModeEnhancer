/* Mapa del club (v2.1): mapa esquemático con el lenguaje visual del mapa de rivales cercanos
   (fondo pizarra, píldoras con insignia, líneas guía) y datos vivos de la partida.
   - Cada lugar: icono, rótulo, línea de estado y una cifra; los que piden atención laten.
   - Franja de indicadores arriba (fichajes, masa salarial, once, objetivos).
   - Panel lateral: «Qué toca ahora» por urgencia, ánimo (junta, vestuario, afición) y ficha del lugar.
   Si un dato falla, ese lugar se pinta sin cifra: el mapa nunca se rompe. */
import { clubInitials, escapeHtml } from "../ui.js";
import { fetchCareerSaveState, fetchSquadEditor, fetchFixtureHints } from "../api.js";
import { renderLoadComplete, renderLoadingPanel, startLoadTimer } from "../ui/loading.js";
import { bindSectionNav, renderSectionNav } from "../ui/section-nav.js";
import { bindSummary, renderSummaryContent } from "./summary.js";
import "../map-menu.css";

const HOME = { id: "home", label: "Inicio", description: "Panel principal de tu partida: junta, eventos y roles del vestuario." };

/* Posición en % del lienzo, zona y rótulo de cada lugar. */
const PLACES = {
  home: { x: 12, y: 12, zone: "desk", sub: "Puerta principal" },
  inbox: { x: 25, y: 31, zone: "desk", sub: "Correo del club" },
  summary: { x: 12, y: 50, zone: "desk", sub: "Cifras de la temporada" },
  journal: { x: 14, y: 52, zone: "desk", sub: "Prensa y relatos" },
  "ai-tools": { x: 14, y: 78, zone: "desk", sub: "Asesores con IA" },
  "squad-info": { x: 50, y: 11, zone: "club", sub: "Ciudad deportiva" },
  "club-context": { x: 50, y: 42, zone: "club", sub: "La sede", hub: true },
  "squad-editor": { x: 39, y: 71, zone: "club", sub: "El taller" },
  academy: { x: 64, y: 70, zone: "club", sub: "La escuela" },
  "game-context": { x: 50, y: 89, zone: "club", sub: "El estadio" },
  "objectives-matches": { x: 88, y: 12, zone: "board", sub: "Junta y calendario" },
  "roster-tools": { x: 75, y: 36, zone: "board", sub: "El mercado" },
  realism: { x: 88, y: 60, zone: "board", sub: "Reglas del juego" },
};

const ZONES = {
  desk: { label: "Despacho", cx: 17, cy: 50, rx: 17, ry: 47 },
  club: { label: "Club", cx: 50, cy: 50, rx: 15, ry: 47 },
  board: { label: "Junta y mercado", cx: 82, cy: 38, rx: 16, ry: 40 },
};

/* Iconos propios (24x24, trazo): no dependen del conjunto de iconos de la app. */
const GLYPHS = {
  home: "M3 11l9-7 9 7M5 10v10h5v-6h4v6h5V10",
  inbox: "M3 6h18v12H3zM3 7l9 7 9-7",
  summary: "M4 20V10M10 20V4M16 20v-7M22 20H2",
  journal: "M5 4h11a3 3 0 013 3v13H8a3 3 0 01-3-3zM9 8h6M9 12h6",
  "ai-tools": "M12 3l2 5 5 2-5 2-2 5-2-5-5-2 5-2zM19 16l.8 2 2 .8-2 .8-.8 2-.8-2-2-.8 2-.8z",
  "squad-info": "M4 5h16v14H4zM4 10h16M10 10v9",
  "squad-editor": "M4 20l4-1 11-11-3-3L5 16zM14 7l3 3",
  academy: "M2 9l10-5 10 5-10 5zM6 11.5V16c0 1.5 3 3 6 3s6-1.5 6-3v-4.5",
  "game-context": "M3 15c0-4 4-7 9-7s9 3 9 7-4 4-9 4-9 0-9-4zM12 8v11M3 15h18",
  "objectives-matches": "M12 21a9 9 0 100-18 9 9 0 000 18zM12 16.5a4.5 4.5 0 100-9 4.5 4.5 0 000 9z",
  "roster-tools": "M3 9l2-5h14l2 5M4 9v11h16V9M3 9h18M9 20v-6h6v6",
  realism: "M12 4v16M5 20h14M6 8h12M6 8l-3 6a3 3 0 006 0zM18 8l-3 6a3 3 0 006 0z",
};
const glyph = (id) => `<svg viewBox="0 0 24 24" aria-hidden="true"><path d="${GLYPHS[id] ?? GLYPHS.home}"/></svg>`;

const eur = (n) => {
  const v = Number(n);
  if (!Number.isFinite(v)) return "—";
  if (Math.abs(v) >= 1e6) return `${(v / 1e6).toLocaleString("es-ES", { maximumFractionDigits: 1 })} M €`;
  if (Math.abs(v) >= 1e3) return `${Math.round(v / 1e3).toLocaleString("es-ES")} mil €`;
  return `${Math.round(v)} €`;
};

const plural = (n, one, many) => `${n} ${n === 1 ? one : many}`;

function href(id) {
  if (id === "summary") return "#/map?tab=resumen";
  return id === "home" ? "#/home" : `#/section?id=${encodeURIComponent(id)}`;
}

function mapSections(config) {
  return [HOME, ...(config.sections ?? [])].filter((s) => PLACES[s.id]);
}

/* ---------- Fondo: contorno del país, centrado en la ciudad del club ---------- */

const LAND_W = 1000;
const LAND_H = 640;
const LAND_SCALE = 15; // píxeles por grado de latitud

let outlinePromise = null;
function loadOutline() {
  outlinePromise ??= import("../data/world-outline.json").then((m) => m.default ?? m);
  return outlinePromise;
}

async function landLayer(own) {
  if (!Number.isFinite(own?.lat) || !Number.isFinite(own?.lon)) return "";
  const rings = await loadOutline();
  const hub = PLACES["club-context"];
  const k = Math.cos((own.lat * Math.PI) / 180) || 1;
  const cx = (hub.x / 100) * LAND_W;
  const cy = (hub.y / 100) * LAND_H;
  const project = (lon, lat) => [cx + (lon - own.lon) * k * LAND_SCALE, cy - (lat - own.lat) * LAND_SCALE];
  const halfLon = (LAND_W / 2 + 200) / (k * LAND_SCALE);
  const halfLat = (LAND_H / 2 + 200) / LAND_SCALE;
  let d = "";
  for (const ring of rings) {
    let minLon = Infinity, maxLon = -Infinity, minLat = Infinity, maxLat = -Infinity;
    for (let i = 0; i < ring.length; i += 2) {
      minLon = Math.min(minLon, ring[i]);
      maxLon = Math.max(maxLon, ring[i]);
      minLat = Math.min(minLat, ring[i + 1]);
      maxLat = Math.max(maxLat, ring[i + 1]);
    }
    if (maxLon < own.lon - halfLon || minLon > own.lon + halfLon || maxLat < own.lat - halfLat || minLat > own.lat + halfLat) continue;
    for (let i = 0; i < ring.length; i += 2) {
      const [x, y] = project(ring[i], ring[i + 1]);
      d += `${i ? "L" : "M"}${x.toFixed(1)},${y.toFixed(1)}`;
    }
    d += "Z";
  }
  if (!d) return "";
  const city = own.city ? `<text class="mm-land-city" x="${cx}" y="${cy + 112}" text-anchor="middle">${escapeHtml(String(own.city).toUpperCase())}</text>` : "";
  return `<svg class="mm-land" viewBox="0 0 ${LAND_W} ${LAND_H}" preserveAspectRatio="xMidYMid slice" aria-hidden="true">
    <path class="mm-land-shape" d="${d}" />
    <circle class="mm-land-halo" cx="${cx}" cy="${cy}" r="46" /><circle class="mm-land-halo is-far" cx="${cx}" cy="${cy}" r="92" />
    ${city}</svg>`;
}

/* ---------- Datos ---------- */

async function settled(promise, ms = 8000) {
  try {
    return await Promise.race([promise, new Promise((_, rej) => setTimeout(() => rej(new Error("timeout")), ms))]);
  } catch {
    return null;
  }
}

/* Vista de la bandeja SIN sincronizar (sync=false): solo lee, no crea mensajes. Da pendientes, ánimo y próximo cierre. */
async function fetchInboxView(career) {
  const q = new URLSearchParams({ edition: String(career.edition), team: career.team, profileId: career.profileId ?? "default", sync: "false" });
  const res = await fetch(`/api/inbox?${q}`);
  if (res.ok) return res.json();
  const q2 = new URLSearchParams({ edition: String(career.edition), team: career.team, profileId: career.profileId ?? "default" });
  const count = await fetch(`/api/inbox/count?${q2}`);
  if (!count.ok) throw new Error("inbox");
  return { pending: Number((await count.json()).pending ?? 0) };
}

function best11Average(players) {
  const top = players
    .map((p) => Number(p.overall))
    .filter(Number.isFinite)
    .sort((a, b) => b - a)
    .slice(0, 11);
  return top.length ? Math.round(top.reduce((s, v) => s + v, 0) / top.length) : null;
}

const isDone = (o) => Number(o.done) === 1 || o.done === true;
const isPlayed = (m) => m.played === true || Number(m.played) === 1;

async function loadFacts(career) {
  const [inboxView, save, squad] = await Promise.all([
    settled(fetchInboxView(career)),
    settled(fetchCareerSaveState(career.edition, career.team, career.profileId ?? "default")),
    settled(fetchSquadEditor(career.edition, career.team, career.profileId)),
  ]);
  const facts = { save };
  facts.inbox = inboxView ? Number(inboxView.pending ?? 0) : null;
  facts.meters = Array.isArray(inboxView?.meters) ? inboxView.meters : [];
  facts.closure = inboxView?.nextClosure?.label ?? null;

  const season = save?.season;
  const objectives = (save?.objectives ?? []).filter((o) => season == null || Number(o.season) === Number(season));
  facts.obj = { total: objectives.length, done: objectives.filter(isDone).length };

  const matches = save?.matches ?? [];
  facts.match = { played: matches.filter(isPlayed).length, next: matches.find((m) => !isPlayed(m)) ?? null, total: matches.length };

  const players = squad?.players ?? [];
  const wb = squad?.wageBill && typeof squad.wageBill === "object" ? squad.wageBill : null;
  facts.squad = squad
    ? {
        count: players.length,
        avg: best11Average(players),
        young: players.filter((p) => Number(p.age) > 0 && Number(p.age) <= 21).length,
        window: squad.windowLabel ?? null,
        review: squad.marketReview ?? null,
        season: squad.season ?? null,
        maxTransfer: squad.budget?.maxTransfer ?? null,
        maxWage: squad.budget?.maxWage ?? null,
        wage: wb ? Number(wb.total) : typeof squad.wageBill === "number" ? squad.wageBill : null,
        wageLimit: wb?.limit ?? null,
        wageMargin: wb?.margin ?? null,
        failing: squad.risk?.failing ?? [],
        atRisk: squad.risk?.atRisk ?? [],
      }
    : null;
  return facts;
}

/* Estado de la masa salarial frente a su límite más estricto. */
function wageTone(s) {
  if (!s || s.wage == null || s.wageLimit == null) return "info";
  if (s.wageMargin < 0) return "bad";
  if (s.wageMargin <= s.wageLimit * 0.1) return "warn";
  return "ok";
}

/* Qué muestra cada lugar: cifra (chip), tono y línea de detalle. */
function describe(id, f) {
  const s = f.squad;
  switch (id) {
    case "home":
      return { chip: f.save ? `T${f.save.season}` : null, tone: "info", meta: s?.season ? `Temporada ${s.season}` : "Tu partida" };
    case "inbox":
      return f.inbox == null
        ? { meta: "Mensajes del club" }
        : f.inbox > 0
          ? { chip: String(f.inbox), tone: "warn", meta: plural(f.inbox, "mensaje por responder", "mensajes por responder") }
          : { chip: "✓", tone: "ok", meta: "Todo respondido" };
    case "summary":
      return { chip: s?.avg ?? null, tone: "info", meta: s?.avg ? "Media del once ideal" : "Resumen de temporada" };
    case "journal":
      return { meta: "Eventos y relatos" };
    case "ai-tools":
      return { meta: "Informes, planes y chat" };
    case "squad-info":
      return { chip: s?.count ?? null, tone: "ok", meta: s ? `jugadores · once ${s.avg ?? "—"}` : "Plantilla" };
    case "club-context":
      return { meta: f.closure ? `Próximo cierre: ${f.closure}` : s?.maxTransfer != null ? `Fichajes hasta ${eur(s.maxTransfer)}` : "Identidad y presupuesto" };
    case "squad-editor": {
      const t = wageTone(s);
      return t === "bad" || t === "warn"
        ? { chip: "€", tone: t, meta: t === "bad" ? "Masa salarial pasada" : "Masa salarial al límite" }
        : { meta: s?.window ? `Ventana: ${s.window}` : "Edita y avanza de temporada" };
    }
    case "academy":
      return { chip: s?.young ?? null, tone: "ok", meta: "sub-21 en la plantilla" };
    case "game-context": {
      const next = f.match.next;
      return next
        ? { chip: `${f.match.played}/${f.match.total}`, tone: "info", meta: `Próximo: ${next.opponent}` }
        : { meta: "Antes de jugar un partido" };
    }
    case "objectives-matches":
      return f.obj.total
        ? { chip: `${f.obj.done}/${f.obj.total}`, tone: f.obj.done === f.obj.total ? "ok" : "warn", meta: "objetivos cumplidos" }
        : { meta: "Objetivos y rivales" };
    case "roster-tools":
      return {
        chip: s?.maxTransfer != null ? eur(s.maxTransfer) : null,
        tone: "info",
        meta: s?.window ? `Ventana: ${s.window}` : "Buscador de fichajes",
      };
    case "realism": {
      const bad = s?.failing.length ?? 0;
      const risk = s?.atRisk.length ?? 0;
      if (bad) return { chip: String(bad), tone: "bad", meta: plural(bad, "reto roto", "retos rotos") };
      if (risk) return { chip: String(risk), tone: "warn", meta: plural(risk, "reto en peligro", "retos en peligro") };
      return { chip: s ? "✓" : null, tone: "ok", meta: "Reglas y retos al día" };
    }
    default:
      return {};
  }
}

/* «Qué toca ahora»: avisos por urgencia; cada uno lleva a su sitio. */
function todoList(f) {
  const items = [];
  const s = f.squad;
  for (const r of s?.failing ?? []) items.push({ tone: "bad", id: "realism", text: `Reto roto: ${r.title}`, hint: r.text || "Revisa qué regla has incumplido" });
  for (const r of s?.atRisk ?? []) items.push({ tone: "warn", id: "realism", text: `Reto en peligro: ${r.title}`, hint: r.text || "Estás cerca del límite" });
  const wt = wageTone(s);
  if (wt === "bad" || wt === "warn") {
    items.push({
      tone: wt,
      id: "squad-editor",
      text: s.wageMargin < 0 ? `Masa salarial ${eur(-s.wageMargin)} por encima del límite` : `Masa salarial a ${eur(s.wageMargin)} del límite`,
      hint: `${eur(s.wage)} de ${eur(s.wageLimit)} a la semana`,
    });
  }
  if (f.inbox > 0) items.push({ tone: "warn", id: "inbox", text: plural(f.inbox, "mensaje esperando respuesta", "mensajes esperando respuesta"), hint: "Algunos tienen consecuencias" });
  const pending = f.obj.total - f.obj.done;
  if (pending > 0) items.push({ tone: "warn", id: "objectives-matches", text: plural(pending, "objetivo pendiente de la junta", "objetivos pendientes de la junta"), hint: `${f.obj.done}/${f.obj.total} cumplidos esta temporada` });
  if (f.closure) items.push({ tone: "info", id: "squad-editor", text: `Próximo cierre: ${f.closure}`, hint: "Antes del cierre se revisan promesas y objetivos" });
  if (f.match.next) items.push({ tone: "info", id: "game-context", text: `Siguiente rival: ${f.match.next.opponent}`, hint: "Prepara el partido" });
  if (s?.review)
    items.push(
      s.review.done
        ? { tone: "info", id: "roster-tools", text: `${s.review.label} hecha: fuera de ventana, solo agentes libres`, hint: `Próximo mercado: ${s.review.nextWindowLabel}` }
        : { tone: "info", id: "squad-editor", text: `${s.review.label} pendiente (hacia el ${s.review.date})`, hint: "Avisos de mitad de periodo; no abre ventana ni cambia medias" },
    );
  if (s?.window) items.push({ tone: "info", id: "roster-tools", text: `Ventana de fichajes: ${s.window}`, hint: s.maxTransfer != null ? `Hasta ${eur(s.maxTransfer)} en fichajes` : "Mira el mercado" });
  if (s?.young) items.push({ tone: "ok", id: "academy", text: `${s.young} sub-21 en la plantilla`, hint: "Útil para el objetivo de dar minutos a jóvenes" });
  if (!items.length) items.push({ tone: "ok", id: "summary", text: "Todo al día", hint: "Mira el resumen de la temporada" });
  const order = { bad: 0, warn: 1, info: 2, ok: 3 };
  return items.sort((a, b) => order[a.tone] - order[b.tone]).slice(0, 7);
}

/* ---------- Pintado ---------- */

/* Tono de alerta de cada lugar (para colorear su línea guía y hacerlo latir). */
function alertTone(id, f) {
  const t = describe(id, f).tone;
  return t === "bad" || t === "warn" ? t : null;
}

function connectors(f) {
  const hub = PLACES["club-context"];
  const lines = Object.entries(PLACES)
    .filter(([id]) => id !== "club-context")
    .map(([id, p]) => {
      // Curva suave: el punto de control se desplaza en perpendicular al segmento.
      const mx = (hub.x + p.x) / 2;
      const my = (hub.y + p.y) / 2;
      const dx = p.x - hub.x;
      const dy = p.y - hub.y;
      const k = 0.12;
      const cx = mx - dy * k;
      const cy = my + dx * k;
      const tone = alertTone(id, f);
      return `<path class="mm-link mm-link-${p.zone}${tone ? ` is-${tone}` : ""}" d="M${hub.x} ${hub.y} Q${cx.toFixed(1)} ${cy.toFixed(1)} ${p.x} ${p.y}" data-link="${id}" />`;
    })
    .join("");
  const zones = Object.values(ZONES)
    .map((z) => `<ellipse class="mm-zone" cx="${z.cx}" cy="${z.cy}" rx="${z.rx}" ry="${z.ry}" />`)
    .join("");
  const rings = [14, 28, 42].map((r) => `<ellipse class="mm-ring" cx="${hub.x}" cy="${hub.y}" rx="${r}" ry="${r * 1.1}" />`).join("");
  return `<svg class="mm-bg" viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true">${rings}${zones}${lines}</svg>`;
}

function node(section, f, career, initials) {
  const p = PLACES[section.id];
  const d = describe(section.id, f);
  const alert = alertTone(section.id, f);
  const chip = d.chip != null ? `<span class="mm-chip tone-${d.tone ?? "info"}">${escapeHtml(String(d.chip))}</span>` : "";
  const icon = p.hub ? `<span class="mm-icon is-crest">${escapeHtml(initials)}</span>` : `<span class="mm-icon">${glyph(section.id)}</span>`;
  return `
    <a class="mm-node${p.hub ? " is-hub" : ""}${alert ? ` is-${alert}` : ""} zone-${p.zone}" href="${href(section.id)}" data-place="${section.id}"
       style="left:${p.x}%;top:${p.y}%" aria-label="${escapeHtml(section.label)}">
      ${icon}
      <span class="mm-text">
        <strong>${escapeHtml(p.hub ? career.team : section.label)}</strong>
        <small>${escapeHtml(d.meta ?? p.sub ?? "")}</small>
      </span>
      ${chip}
    </a>`;
}

function bar(pct, tone) {
  const w = Math.max(0, Math.min(100, Math.round(pct)));
  return `<span class="mm-bar"><i class="tone-${tone}" style="width:${w}%"></i></span>`;
}

function kpis(f) {
  const s = f.squad;
  const cards = [];
  if (s?.maxTransfer != null) cards.push({ label: "Para fichajes", value: eur(s.maxTransfer), sub: s.window ? `Ventana ${s.window.toLowerCase()}` : "Presupuesto de traspasos", id: "roster-tools" });
  if (s?.wage != null) {
    const tone = wageTone(s);
    const pct = s.wageLimit ? (s.wage / s.wageLimit) * 100 : s.maxWage ? (s.wage / s.maxWage) * 100 : null;
    cards.push({
      label: "Masa salarial",
      value: eur(s.wage),
      sub: s.wageLimit ? `límite ${eur(s.wageLimit)}` : s.maxWage ? `máx. ${eur(s.maxWage)}` : "a la semana",
      bar: pct != null ? bar(pct, tone === "info" ? "ok" : tone) : "",
      id: "squad-editor",
    });
  }
  if (s?.avg) cards.push({ label: "Once ideal", value: String(s.avg), sub: `${s.count} jugadores`, id: "squad-info" });
  if (f.obj.total) cards.push({ label: "Objetivos", value: `${f.obj.done}/${f.obj.total}`, sub: "de la junta esta temporada", bar: bar((f.obj.done / f.obj.total) * 100, f.obj.done === f.obj.total ? "ok" : "warn"), id: "objectives-matches" });
  return cards
    .map((c) => `<a class="mm-kpi" href="${href(c.id)}"><span>${escapeHtml(c.label)}</span><strong>${escapeHtml(c.value)}</strong>${c.bar ?? ""}<small>${escapeHtml(c.sub)}</small></a>`)
    .join("");
}

function moodPanel(f) {
  if (!f.meters.length) return "";
  const rows = f.meters
    .map((m) => {
      const v = Number(m.value);
      const tone = v >= 60 ? "ok" : v >= 40 ? "warn" : "bad";
      return `<div class="mm-mood"><span>${escapeHtml(m.label)}</span>${bar(v, tone)}<b>${v}</b></div>`;
    })
    .join("");
  return `<section class="map-panel"><h2>Ánimo del club</h2>${rows}</section>`;
}

async function buildMap({ config, career }) {
  const sections = mapSections(config);
  const facts = await loadFacts(career);
  const initials = clubInitials(career.team);
  const todos = todoList(facts);
  const strip = kpis(facts);
  const zoneLabels = Object.values(ZONES)
    .map((z) => `<span class="mm-zone-label" style="left:${z.cx}%;top:${Math.max(1.5, z.cy - z.ry - 0.5)}%">${z.label}</span>`)
    .join("");
  return `
      ${strip ? `<div class="mm-kpis">${strip}</div>` : ""}
      <div class="map-layout">
        <div class="map-canvas" role="group" aria-label="Mapa del club">
          ${connectors(facts)}
          ${zoneLabels}
          ${sections.map((s) => node(s, facts, career, initials)).join("")}
        </div>
        <aside class="map-side">
          <section class="map-panel">
            <h2>Qué toca ahora</h2>
            <ul class="map-todo">
              ${todos
                .map(
                  (t) => `<li><a class="tone-${t.tone}" href="${href(t.id)}"><i></i><span><strong>${escapeHtml(t.text)}</strong><small>${escapeHtml(t.hint)}</small></span></a></li>`,
                )
                .join("")}
            </ul>
          </section>
          ${moodPanel(facts)}
          <section class="map-panel map-caption" id="map-caption" aria-live="polite">
            <span class="map-caption-sub">Ciudad deportiva</span>
            <strong>Elige un lugar</strong>
            <p>Pasa el ratón por un lugar para ver qué hay dentro.</p>
          </section>
          <p class="muted small map-legend"><span><i class="mm-key tone-ok"></i>Bien</span><span><i class="mm-key tone-warn"></i>Pendiente</span><span><i class="mm-key tone-bad"></i>Urgente</span><span><i class="mm-key tone-info"></i>Informativo</span></p>
        </aside>
      </div>`;
}

/* Ubicación del club: consulta ligera y, una vez conocida, se guarda en el navegador (el fondo sale al instante). */
const LOC_KEY = "fifa-cm-club-location";

function cachedLocation(club) {
  try {
    return JSON.parse(localStorage.getItem(LOC_KEY) || "{}")[club] ?? null;
  } catch {
    return null;
  }
}

function rememberLocation(club, own) {
  try {
    const all = JSON.parse(localStorage.getItem(LOC_KEY) || "{}");
    all[club] = { city: own.city ?? null, lat: own.lat, lon: own.lon };
    localStorage.setItem(LOC_KEY, JSON.stringify(all));
  } catch {
    /* sin almacenamiento: se pedirá cada vez */
  }
}

async function fetchOwnLocation(career) {
  const cached = cachedLocation(career.team);
  if (cached) return cached;
  let own = null;
  try {
    const res = await fetch(`/api/club-location?club=${encodeURIComponent(career.team)}`);
    if (res.ok) own = await res.json();
  } catch {
    own = null;
  }
  // Servidor sin la consulta ligera (aún no reiniciado): se usa la antigua, más lenta.
  if (!own) own = (await settled(fetchFixtureHints(career.edition, career.team, 1), 30000))?.own ?? null;
  if (Number.isFinite(own?.lat) && Number.isFinite(own?.lon)) rememberLocation(career.team, own);
  return own;
}

/* Fondo del país: va aparte del mapa y se cuela detrás sin retrasarlo. */
async function addLand(career) {
  try {
    const svg = await landLayer(await fetchOwnLocation(career));
    const canvas = document.querySelector(".map-canvas");
    if (!svg || !canvas || canvas.querySelector(".mm-land")) return;
    canvas.insertAdjacentHTML("afterbegin", svg);
  } catch {
    /* sin fondo: el mapa sigue siendo válido */
  }
}

/* El Mapa del club tiene dos pestañas: «Mapa global» (el mapa) y «Resumen» (lo que era la página Resumen).
   El router pinta esto al instante (con la pantalla de carga en el mapa) y bindMapMenu rellena cada pestaña. */
export async function renderMapMenu({ career, params = {} }) {
  const tab = params.tab === "resumen" ? "resumen" : "global";
  const panes = [
    {
      id: "global",
      label: "Mapa global",
      content: `<div id="map-global">${renderLoadingPanel("Preparando el mapa del club…", { detail: "Leyendo plantilla, bandeja, objetivos y la ubicación del club.", step: "Esto suele tardar un par de segundos." })}</div>`,
    },
    { id: "resumen", label: "Resumen", content: renderSummaryContent() },
  ];
  return `
    <div class="view map-view" id="map-root">
      <header class="map-head">
        <h1>Mapa del club</h1>
        <p class="muted">${escapeHtml(career.team)}</p>
      </header>
      ${renderSectionNav(panes, tab, "map-nav")}
    </div>`;
}

export async function bindMapMenu(ctx) {
  const root = document.getElementById("map-global");
  if (!root) return;
  const tab = ctx.params?.tab === "resumen" ? "resumen" : "global";

  // El Resumen carga sus datos solo la primera vez que se abre su pestaña.
  bindSectionNav("map-nav", {
    defaultPane: tab,
    onActivate: (id) => {
      if (id === "resumen") bindSummary(ctx);
      const wanted = id === "resumen" ? "#/map?tab=resumen" : "#/map";
      if (window.location.hash !== wanted) history.replaceState(null, "", wanted);
    },
  });

  const timer = startLoadTimer(root);
  try {
    const html = await buildMap(ctx);
    timer.stop();
    // Si mientras tanto has cambiado de pantalla, no pisamos la nueva.
    if (!root.isConnected) return;
    root.innerHTML = html;
    wireHover(ctx);
    addLand(ctx.career); // el fondo llega aparte para no retrasar el mapa
  } catch (error) {
    timer.stop();
    if (root.isConnected) root.innerHTML = renderLoadComplete(error?.message || "No se pudo cargar el mapa.", { variant: "error" });
  }
}

function wireHover({ config }) {
  const caption = document.getElementById("map-caption");
  if (!caption) return;
  const byId = Object.fromEntries(mapSections(config).map((s) => [s.id, s]));
  const canvas = document.querySelector(".map-canvas");
  const show = (id) => {
    const s = byId[id];
    if (!s) return;
    caption.classList.add("is-active");
    caption.innerHTML = `
      <span class="map-caption-sub">${escapeHtml(PLACES[id].sub ?? "")}</span>
      <strong>${escapeHtml(s.label)}</strong>
      <p>${escapeHtml(s.description ?? "")}</p>`;
    canvas?.classList.add("has-focus");
    canvas?.querySelectorAll(".mm-link").forEach((l) => l.classList.toggle("is-on", l.getAttribute("data-link") === id));
  };
  const clear = () => {
    canvas?.classList.remove("has-focus");
    canvas?.querySelectorAll(".mm-link.is-on").forEach((l) => l.classList.remove("is-on"));
  };
  document.querySelectorAll(".mm-node").forEach((el) => {
    const id = el.getAttribute("data-place");
    el.addEventListener("mouseenter", () => show(id));
    el.addEventListener("focus", () => show(id));
    el.addEventListener("mouseleave", clear);
    el.addEventListener("blur", clear);
  });
}
