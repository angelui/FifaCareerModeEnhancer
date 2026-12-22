import { fetchInbox } from "../api.js";
import { escapeHtml } from "../ui.js";

/*
 * Lo que la Bandeja del despacho decide y otras secciones tienen que ver:
 *  - reglas temporales «No puedes vender a X» (Editor y Mercado avisan),
 *  - dinero extra de la junta que dura solo el mercado abierto,
 *  - objetivos extra de la junta y copas/ligas marcadas por sucesos (Junta y rivales).
 * Solo lee la bandeja (sync=false): no genera mensajes.
 */

const fmtMoney = (v) => {
  const n = Math.abs(Number(v) || 0);
  return n >= 1_000_000 ? `${(n / 1_000_000).toFixed(1).replace(".", ",")} M€` : `${Math.round(n / 1000)} mil €`;
};

export async function loadStoryState(career) {
  try {
    return await fetchInbox(career, { sync: false });
  } catch {
    return null;
  }
}

/** Mapa id de jugador → texto de la regla que impide venderlo. */
export function protectedPlayers(view) {
  const map = new Map();
  for (const rule of view?.activeRules ?? []) {
    if (rule.kind === "no_sell" && rule.player?.id) map.set(String(rule.player.id), rule.text);
  }
  return map;
}

const RESTRICTIONS = new Set(["no_signing", "wage_cap", "u23"]);
const MOOD_TONE = { unhappy: "warn", wants_out: "bad", committed: "ok" };

/** Mapa id de jugador → ánimo ({ mood, label, reason }) según la Bandeja del despacho. */
export function playerMoods(view) {
  const map = new Map();
  for (const m of view?.moods ?? []) if (m?.id) map.set(String(m.id), m);
  return map;
}

function moodTagHtml(m) {
  return `<span class="mood-tag mood-${escapeHtml(m.mood)} is-${MOOD_TONE[m.mood] ?? "info"}" data-mood-tag title="${escapeHtml(m.reason ?? "")}">${escapeHtml(m.label)}</span>`;
}

function paintMoods(root, moods) {
  root.querySelectorAll("[data-player-row]").forEach((row) => {
    const m = moods.get(String(row.dataset.playerRow));
    const cell = row.querySelector(".ed-name") ?? row.querySelector("td");
    if (!m || !cell || cell.querySelector("[data-mood-tag]")) return;
    const name = cell.querySelector("strong");
    if (name) name.insertAdjacentHTML("afterend", moodTagHtml(m));
    else cell.insertAdjacentHTML("beforeend", ` ${moodTagHtml(m)}`);
  });
  root.querySelectorAll("[data-player-detail]").forEach((link) => {
    const m = moods.get(String(link.dataset.playerDetail));
    // En el Editor la etiqueta ya va tras el nombre (bucle de arriba).
    if (!m || link.closest("[data-player-row]") || link.nextElementSibling?.matches?.("[data-mood-tag]")) return;
    link.insertAdjacentHTML("afterend", moodTagHtml(m));
  });
}

/**
 * Etiquetas de ánimo («Descontento», «Pide salir», «Comprometido») junto al nombre del jugador
 * en Plantilla y Editor. Vigila el contenedor para repintarlas cuando la tabla se vuelve a dibujar.
 */
export function watchMoodTags(root, view, scope) {
  const moods = playerMoods(view);
  if (!root || !moods.size) return;
  let pending = false;
  const run = () => {
    pending = false;
    if (scope && !scope.isActive()) return observer.disconnect();
    if (!root.isConnected) return observer.disconnect();
    paintMoods(root, moods);
  };
  const observer = new MutationObserver(() => {
    if (!pending) {
      pending = true;
      requestAnimationFrame(run);
    }
  });
  observer.observe(root, { childList: true, subtree: true });
  paintMoods(root, moods);
}

/** Perfil de entrenador (calmado / ambicioso / polémico) en una línea. */
export function renderCoachProfile(view) {
  const p = view?.profile;
  if (!p) return "";
  const s = p.scores ?? {};
  const bits = Object.entries(p.labels ?? {}).map(([k, label]) => `${escapeHtml(label)} ${Number(s[k] ?? 0)}`).join(" · ");
  return `<p class="coach-profile"><span class="coach-profile-label">Tu perfil:</span> <strong>${escapeHtml(p.label ?? "Sin definir")}</strong> <span class="muted small">(${bits})</span></p>`;
}

/** Aviso para Editor y Mercado: reglas temporales activas y dinero extra del mercado abierto. */
export function renderStoryNotice(view, { where = "" } = {}) {
  const parts = storyNoticeParts(view, { where });
  if (!parts) return "";
  return `<div class="story-notice" role="note"><p class="story-notice-title">${escapeHtml(parts.title)}</p>${parts.body}</div>`;
}

/**
 * Lo mismo en piezas, para el hueco de avisos de la cabecera (setViewNotice):
 * { title, summary, body } o null si no hay nada que avisar.
 */
export function storyNoticeParts(view, { where = "" } = {}) {
  if (!view) return null;
  const rules = (view.activeRules ?? []).filter((r) => r.kind === "no_sell");
  const limits = (view.activeRules ?? []).filter((r) => RESTRICTIONS.has(r.kind));
  const grants = (view.grants ?? []).filter((g) => g.status === "active");
  if (!rules.length && !grants.length && !limits.length) return null;
  const items = [
    ...rules.map((r) => `<li><strong>Regla temporal:</strong> ${escapeHtml(r.text)}. Si lo vendes, la afición y el vestuario lo pagarán.</li>`),
    ...limits.map((r) => `<li><strong>Restricción de la junta:</strong> ${escapeHtml(r.text)}. Dura hasta el ${escapeHtml(r.untilLabel ?? "cierre del mercado")}; si fichas saltándotela, Junta −6.</li>`),
    ...grants.map(
      (g) =>
        `<li><strong>${g.amount > 0 ? "Dinero extra de la junta" : "Recorte de la junta"}:</strong> ${g.amount > 0 ? "+" : "−"}${fmtMoney(g.amount)} solo para el mercado de ${escapeHtml(g.window === "winter" ? "invierno" : "verano")}. ${
          g.amount > 0 ? "Lo que no gastes en fichajes se retira al cerrar el mercado." : "Se devuelve al cerrar el mercado."
        }</li>`,
    ),
  ];
  const count = items.length;
  return {
    title: `Bandeja del despacho${where ? ` · ${where}` : ""}`,
    summary: `Bandeja del despacho: ${count} ${count === 1 ? "aviso" : "avisos"}${where ? ` para ${where === "Mercado" ? "el Mercado" : `el ${where}`}` : ""}`,
    body: `<ul>${items.join("")}</ul>`,
  };
}

const STATUS = { open: "En curso", done: "Cumplido", failed: "Fallado", unknown: "Sin comprobar" };
const TONE = { open: "info", done: "ok", failed: "bad", unknown: "muted" };

/** Tarjeta para Junta y rivales: objetivos extra de la junta y copas/ligas marcadas por sucesos. */
export function renderStoryBoard(view) {
  if (!view) return `<p class="muted small">No se pudo leer la Bandeja del despacho.</p>`;
  const season = view.season;
  const objectives = view.objectives ?? [];
  const current = objectives.filter((o) => o.status === "open" || (o.dueLabel ?? "").includes(season));
  const pastObjectives = objectives.filter((o) => !current.includes(o));
  const marks = view.boardChecks ?? [];
  const nowMarks = marks.filter((c) => c.season === season);
  const pastMarks = marks.filter((c) => c.season !== season);
  const row = (status, text, sub) =>
    `<li><span class="ib-status ib-status-${TONE[status] ?? "muted"}">${escapeHtml(STATUS[status] ?? status)}</span><div><strong>${escapeHtml(text)}</strong><span class="muted small">${escapeHtml(sub ?? "")}</span></div></li>`;
  const objRow = (o) => row(o.status, o.text, o.status === "open" ? `Se revisa en el ${o.dueLabel ?? "próximo cierre"}` : o.note);
  const markRow = (c) => row(c.status, c.objective, `${c.season} · ${c.note ?? ""}${c.counted ? " · contado en el balance" : " · cuenta en el balance de final de temporada (Junta ±4)"}`);
  if (!objectives.length && !marks.length) {
    return `${renderCoachProfile(view)}<p class="muted small">Aún no hay objetivos extra ni objetivos marcados por sucesos. Llegan con las respuestas de la Bandeja del despacho y al apuntar sucesos (copa, título…).</p>`;
  }
  return `
    ${renderCoachProfile(view)}
    ${current.length || nowMarks.length ? `<ul class="ib-list">${current.map(objRow).join("")}${nowMarks.map(markRow).join("")}</ul>` : `<p class="muted small">Nada pendiente esta temporada.</p>`}
    ${pastObjectives.length || pastMarks.length ? `<details class="ib-details"><summary>Historial (${pastObjectives.length + pastMarks.length})</summary><ul class="ib-list">${pastObjectives.map(objRow).join("")}${pastMarks.map(markRow).join("")}</ul></details>` : ""}`;
}
