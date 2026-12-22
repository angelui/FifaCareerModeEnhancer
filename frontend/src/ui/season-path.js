import { fetchSeasonPath, postSeasonPath } from "../api.js";
import { escapeHtml } from "../ui.js";

/*
 * Ruta de la temporada: barra fina fija arriba que guía de periodo en periodo
 * (Mercado de verano → Mercado de invierno → Final de temporada) con sus hitos.
 *
 * - Se pinta una vez en el shell (#season-path) y se actualiza al navegar, al cambiar
 *   datos de la partida (Editor, Bandeja) y al marcar hitos.
 * - Entrar en ciertas secciones marca su hito como «visto» (p. ej. Junta y rivales en verano).
 * - El Mapa del club escucha «season-path-changed» para señalar el edificio del siguiente paso.
 */

const esc = (v) => escapeHtml(v ?? "");
const PHASE_ICON = { summer: "☀️", winter: "❄️", end: "🏁" };
const HOW_LABEL = { auto: "hecho (detectado en la partida)", manual: "marcado a mano", visited: "visto" };

let current = null; // partida activa
let state = null; // último estado del backend
let seq = 0;
let open = false;
let lastRoute = null;

export function getSeasonPath() {
  return state;
}

/** Ruta (#/section?id=...) de la sección de un hito. */
export function milestoneHref(m) {
  if (!m?.section) return null;
  if (m.section === "home") return "#/home";
  return `#/section?id=${encodeURIComponent(m.section)}${m.tab ? `&tab=${encodeURIComponent(m.tab)}` : ""}`;
}

function sameCareer(a, b) {
  return a && b && a.edition === b.edition && a.team === b.team && (a.profileId ?? "default") === (b.profileId ?? "default");
}

function root() {
  return document.getElementById("season-path");
}

function statusIcon(m) {
  if (m.status === "done") return "✓";
  if (m.status === "skipped") return "–";
  return "";
}

/** Fecha del periodo (con la revisión hecha, la de la revisión): verano = 1 de agosto del año en que empieza la temporada, invierno = 1 de enero del siguiente. */
function phaseDate(s) {
  const start = parseInt(String(s.season ?? ""), 10);
  if (!Number.isFinite(start)) return "";
  if (s.phase === "summer") return s.facts?.review ? `15 de octubre de ${start}` : `1 de agosto de ${start}`;
  if (s.phase === "winter") return s.facts?.review ? `15 de marzo de ${start + 1}` : `1 de enero de ${start + 1}`;
  return "";
}

function renderBar(s) {
  const { done, total } = s.progress;
  const pct = total ? Math.round((done / total) * 100) : 0;
  const next = s.next;
  const phases = s.phases
    .map(
      (p) => `<li class="sp-phase is-${p.state}" title="${esc(p.label)}">
        <span class="sp-phase-dot" aria-hidden="true">${p.state === "done" ? "✓" : PHASE_ICON[p.id]}</span>
        <span class="sp-phase-name">${esc(p.short)}</span>
      </li>`,
    )
    .join(`<li class="sp-phase-sep" aria-hidden="true"></li>`);
  const steps = s.milestones
    .map((m, i) => {
      const href = milestoneHref(m);
      const cls = `sp-step is-${m.status}${m.current ? " is-current" : ""}${m.final ? " is-final" : ""}`;
      const title = `${m.label} · ${m.status === "todo" ? (m.current ? "siguiente paso" : "pendiente") : m.status === "skipped" ? "saltado" : HOW_LABEL[m.how] ?? "hecho"}`;
      const inner = `<span class="sp-step-dot" aria-hidden="true">${statusIcon(m) || i + 1}</span><span class="sp-step-name">${esc(m.short)}</span>`;
      return `<li class="${cls}">${
        href
          ? `<a href="${href}" title="${esc(title)}" data-sp-go="${esc(m.id)}">${inner}</a>`
          : `<button type="button" title="${esc(title)}" data-sp-toggle>${inner}</button>`
      }</li>`;
    })
    .join("");
  return `
    <div class="sp-bar-inner">
      <span class="sp-season" title="Temporada">${esc(s.season)}</span>
      ${phaseDate(s) ? `<span class="sp-date" title="Fecha del periodo actual">📅 ${esc(phaseDate(s))}</span>` : ""}
      <ol class="sp-phases" aria-label="Periodos de la temporada">${phases}</ol>
      <ol class="sp-steps" aria-label="Hitos de ${esc(s.phaseLabel)}" style="--sp-pct:${pct}%">${steps}</ol>
      <span class="sp-count" title="Hitos completados">${done}/${total}</span>
      ${
        next
          ? `<button type="button" class="sp-next" data-sp-next="${esc(next.id)}" title="${esc(next.hint)}">
               <span class="sp-next-kicker">Siguiente</span> <strong>${esc(next.label)}</strong> <span aria-hidden="true">→</span>
             </button>`
          : `<span class="sp-next is-complete">Periodo completo</span>`
      }
      <button type="button" class="sp-toggle" data-sp-toggle aria-expanded="${open}" aria-controls="sp-panel" title="Ver la ruta completa">${open ? "▴" : "▾"}</button>
    </div>
    ${open ? renderPanel(s) : ""}`;
}

function renderPanel(s) {
  const rows = s.milestones
    .map((m, i) => {
      const href = milestoneHref(m);
      const status =
        m.status === "done"
          ? `<span class="sp-tag is-done">${esc(HOW_LABEL[m.how] ?? "hecho")}</span>`
          : m.status === "skipped"
            ? `<span class="sp-tag is-skipped">saltado</span>`
            : m.current
              ? `<span class="sp-tag is-current">siguiente paso</span>`
              : `<span class="sp-tag">pendiente</span>`;
      let actions = "";
      if (m.id === "winter.close") {
        actions = `<button type="button" class="btn btn-primary btn-xs" data-sp-act="done" data-sp-id="${esc(m.id)}">El FIFA ya cerró el invierno</button>`;
      } else if (m.final && m.status === "todo") {
        actions = href ? `<a class="btn btn-primary btn-xs" href="${href}" data-sp-close>Ir al Editor</a>` : "";
      } else if (m.status === "todo") {
        actions = `${href ? `<a class="btn btn-ghost btn-xs" href="${href}" data-sp-close>Ir</a>` : ""}
          <button type="button" class="btn btn-ghost btn-xs" data-sp-act="done" data-sp-id="${esc(m.id)}">Hecho</button>
          <button type="button" class="btn btn-ghost btn-xs" data-sp-act="skip" data-sp-id="${esc(m.id)}">Saltar</button>`;
      } else if (!m.locked) {
        actions = `<button type="button" class="btn btn-ghost btn-xs" data-sp-act="undo" data-sp-id="${esc(m.id)}">Deshacer</button>`;
      }
      return `<li class="sp-row is-${m.status}${m.current ? " is-current" : ""}">
        <span class="sp-step-dot" aria-hidden="true">${statusIcon(m) || i + 1}</span>
        <div class="sp-row-text"><strong>${esc(m.label)}</strong> ${status}<p>${esc(m.hint)}</p></div>
        <div class="sp-row-actions">${actions}</div>
      </li>`;
    })
    .join("");
  const reopen =
    s.phase === "end"
      ? `<button type="button" class="btn btn-ghost btn-xs" data-sp-act="reopen_winter">Volver al mercado de invierno</button>`
      : "";
  const facts = s.facts ?? {};
  const moves =
    s.phase === "summer"
      ? `Verano: ${facts.summerArrivals ?? 0} llegadas y ${facts.summerDepartures ?? 0} salidas.`
      : `Invierno: ${facts.winterArrivals ?? 0} llegadas y ${facts.winterDepartures ?? 0} salidas.`;
  return `
    <div class="sp-panel" id="sp-panel" role="region" aria-label="Ruta de la temporada">
      <header class="sp-panel-head">
        <div>
          <span class="sp-panel-kicker">Ruta de la temporada ${esc(s.season)}</span>
          <h3>${PHASE_ICON[s.phase]} ${esc(s.phaseLabel)}</h3>
          <p class="muted small">${esc(moves)} Los hitos se marcan solos cuando la partida lo refleja; también puedes marcarlos o saltarlos.</p>
        </div>
        <div class="sp-panel-tools">${reopen}<a class="btn btn-ghost btn-xs" href="#/map" data-sp-close>Ver en el mapa</a></div>
      </header>
      <ol class="sp-rows">${rows}</ol>
    </div>`;
}

function paint() {
  const el = root();
  if (!el) return;
  if (!state) {
    el.innerHTML = "";
    el.hidden = true;
    return;
  }
  el.hidden = false;
  el.dataset.phase = state.phase;
  el.innerHTML = renderBar(state);
}

function setState(next) {
  state = next;
  paint();
  window.dispatchEvent(new CustomEvent("season-path-changed", { detail: state }));
}

async function refresh() {
  if (!current) return;
  const mine = ++seq;
  const career = current;
  try {
    const data = await fetchSeasonPath(career);
    if (mine === seq && sameCareer(career, current)) setState(data);
  } catch {
    /* sin backend: se deja lo último */
  }
}

async function act(action, extra = {}) {
  if (!current) return;
  const mine = ++seq;
  try {
    const data = await postSeasonPath(current, action, extra);
    if (mine === seq) setState(data);
  } catch (error) {
    console.warn("[season-path]", error);
  }
}

/** Marca la visita de la sección actual si cuenta para algún hito pendiente del periodo. */
function maybeVisit(section) {
  if (!state || !section) return;
  const hit = state.milestones.some((m) => m.visitRule === section && m.status === "todo");
  if (hit) act("visit", { section });
}

function bindOnce(el) {
  if (el.dataset.spBound) return;
  el.dataset.spBound = "1";
  el.addEventListener("click", (event) => {
    const target = event.target.closest("[data-sp-toggle],[data-sp-next],[data-sp-act],[data-sp-close],[data-sp-go]");
    if (!target) return;
    if (target.hasAttribute("data-sp-toggle")) {
      open = !open;
      paint();
      return;
    }
    if (target.hasAttribute("data-sp-next")) {
      const m = state?.milestones.find((x) => x.id === target.getAttribute("data-sp-next"));
      const href = milestoneHref(m);
      if (href) window.location.hash = href.slice(1);
      else {
        open = true;
        paint();
      }
      return;
    }
    if (target.hasAttribute("data-sp-act")) {
      act(target.getAttribute("data-sp-act"), { milestoneId: target.getAttribute("data-sp-id") || undefined });
      return;
    }
    if (target.hasAttribute("data-sp-close") || target.hasAttribute("data-sp-go")) {
      open = false;
      // el enlace navega solo; el hashchange repinta
    }
  });
  document.addEventListener("keydown", (event) => {
    if (event.key === "Escape" && open) {
      open = false;
      paint();
    }
  });
  document.addEventListener("click", (event) => {
    if (open && event.target.isConnected && !el.contains(event.target)) {
      open = false;
      paint();
    }
  });
}

/**
 * Se llama en cada render del shell con la partida y la ruta actual.
 * @param {object} career
 * @param {{ route: string, section?: string }} where
 */
export async function initSeasonPath(career, where = {}) {
  const el = root();
  if (!el) return;
  bindOnce(el);
  const changed = !sameCareer(career, current);
  current = career;
  if (changed) {
    state = null;
    open = false;
    paint();
  }
  const routeKey = `${where.route}|${where.section ?? ""}`;
  if (changed || !state || routeKey !== lastRoute) {
    lastRoute = routeKey;
    open = false;
    await refresh();
    if (where.route === "section") maybeVisit(where.section);
  } else {
    paint();
  }
}

window.addEventListener("career-data-changed", () => {
  refresh();
  window.setTimeout(refresh, 4000);
});
window.addEventListener("inbox-changed", refresh);
window.addEventListener("inbox-count", refresh);
