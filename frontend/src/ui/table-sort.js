import { escapeHtml } from "../ui.js";

// Ordenación de tablas compartida (Editor y Mercado).
// Clic en un título: descendente → ascendente → orden original.

export const SORT_TITLE = "Clic: descendente · otro clic: ascendente · otro clic: orden original";

/** Siguiente estado al pulsar la columna `key`. */
export function nextSort(state, key) {
  if (!state || state.key !== key) return { key, dir: "desc" };
  if (state.dir === "desc") return { key, dir: "asc" };
  return { key: null, dir: "desc" };
}

// Orden de campo: portero, defensas (de izquierda a derecha), medios, mediapuntas y delanteros.
// Códigos de la base (inglés) y sus equivalentes en español por si se escriben a mano.
const POSITION_ORDER = [
  ["GK", "POR"],
  ["LWB", "CAI"], ["LB", "LI"], ["LCB"], ["CB", "DFC"], ["RCB"], ["RB", "LD"], ["RWB", "CAD"],
  ["CDM", "MCD"], ["LDM"], ["RDM"], ["LM", "MI"], ["LCM"], ["CM", "MC"], ["RCM"], ["RM", "MD"],
  ["CAM", "MCO"], ["LAM"], ["RAM"],
  ["LW", "EI"], ["RW", "ED"], ["LF"], ["CF", "SD", "MP"], ["RF"], ["LS"], ["ST", "DC"], ["RS"],
];
const POSITION_RANK = new Map(POSITION_ORDER.flatMap((codes, i) => codes.map((c) => [c, i])));

/** Puesto en el orden de campo de la posición principal (la primera de la lista). */
export function positionRank(positions) {
  const primary = String(positions ?? "").split(/[,/ ]+/).find(Boolean)?.toUpperCase() ?? "";
  return POSITION_RANK.get(primary) ?? POSITION_ORDER.length;
}

export function compareSortValues(a, b, type) {
  if (type === "text") return String(a).localeCompare(String(b), "es");
  // Posición: invertido para que el primer clic (descendente) vaya de portero a delantero
  // y el segundo (ascendente) de delantero a portero.
  if (type === "position") return positionRank(b) - positionRank(a);
  return a < b ? -1 : a > b ? 1 : 0;
}

/** Copia de `items` ordenada por `state`; sin columna activa, el orden original (orden estable). */
export function orderRows(items, state, columns, valueOf) {
  const column = state?.key ? columns.find((c) => c.key === state.key) : null;
  if (!column) return [...items];
  const sign = state.dir === "asc" ? 1 : -1;
  return [...items].sort((a, b) => sign * compareSortValues(valueOf(a, column), valueOf(b, column), column.type));
}

/** Cabecera ordenable; `state` marca la flecha si esta columna es la activa. */
export function sortButton(column, state = null) {
  const active = state?.key === column.key;
  const arrow = active ? (state.dir === "asc" ? "↑" : "↓") : "↕";
  return `<button type="button" class="sort-btn" data-sort="${escapeHtml(column.key)}" title="${SORT_TITLE}">${escapeHtml(column.label)} <span class="sort-dir${active ? "" : " sort-dir-muted"}">${arrow}</span></button>`;
}

/** Marca la flecha de la columna activa dentro de `container`. */
export function paintSortIndicators(container, selector, state) {
  container.querySelectorAll(selector).forEach((btn) => {
    const dir = btn.querySelector(".sort-dir");
    const active = btn.getAttribute("data-sort") === state?.key;
    dir.className = `sort-dir${active ? "" : " sort-dir-muted"}`;
    dir.textContent = active ? (state.dir === "asc" ? "↑" : "↓") : "↕";
  });
}
