import { escapeHtml, positionTag, ratingBadge } from "../ui.js";
import "../squad-pitch.css";

/*
 * Vista de campo de «Plantilla completa» (estilo Modo Carrera de FIFA):
 * todos los jugadores colocados por posición en la formación elegida, el titular arriba y los suplentes
 * apilados debajo. Se puede arrastrar la casilla de un jugador a otra posición (o a otro sitio de la pila).
 * La formación y el reparto se guardan por partida en este navegador.
 */

// Las 33 formaciones de FIFA 17, de delanteros a portero (el portero se añade solo). Cada fila va de izquierda a derecha.
const D4 = ["LB", "CB", "CB", "RB"];
const D3 = ["CB", "CB", "CB"];
const D5 = ["LWB", "CB", "CB", "CB", "RWB"];
const FORMATION_ROWS = {
  "3-1-4-2": [["ST", "ST"], ["LM", "CM", "CM", "RM"], ["CDM"], D3],
  "3-4-1-2": [["ST", "ST"], ["CAM"], ["LM", "CM", "CM", "RM"], D3],
  "3-4-2-1": [["ST"], ["LF", "RF"], ["LM", "CM", "CM", "RM"], D3],
  "3-4-3 (plano)": [["LW", "ST", "RW"], ["LM", "CM", "CM", "RM"], D3],
  "3-4-3 (rombo)": [["LW", "ST", "RW"], ["CAM"], ["CM", "CM"], ["CDM"], D3],
  "3-5-1-1": [["ST"], ["CF"], ["LM", "CM", "RM"], ["CDM", "CDM"], D3],
  "3-5-2": [["ST", "ST"], ["CAM"], ["LM", "CDM", "CDM", "RM"], D3],
  "4-1-2-1-2 (ancho)": [["ST", "ST"], ["CAM"], ["LM", "RM"], ["CDM"], D4],
  "4-1-2-1-2 (estrecho)": [["ST", "ST"], ["CAM"], ["CM", "CM"], ["CDM"], D4],
  "4-1-3-2": [["ST", "ST"], ["LM", "CM", "RM"], ["CDM"], D4],
  "4-1-4-1": [["ST"], ["LM", "CM", "CM", "RM"], ["CDM"], D4],
  "4-2-2-2": [["ST", "ST"], ["CAM", "CAM"], ["CDM", "CDM"], D4],
  "4-2-3-1 (ancho)": [["ST"], ["LM", "CAM", "RM"], ["CDM", "CDM"], D4],
  "4-2-3-1 (estrecho)": [["ST"], ["CAM", "CAM", "CAM"], ["CDM", "CDM"], D4],
  "4-2-4": [["LW", "ST", "ST", "RW"], ["CM", "CM"], D4],
  "4-3-1-2": [["ST", "ST"], ["CAM"], ["CM", "CM", "CM"], D4],
  "4-3-2-1": [["ST"], ["LF", "RF"], ["CM", "CM", "CM"], D4],
  "4-3-3 (plano)": [["LW", "ST", "RW"], ["CM", "CM", "CM"], D4],
  "4-3-3 (defensivo)": [["LW", "ST", "RW"], ["CM"], ["CDM", "CDM"], D4],
  "4-3-3 (pivote)": [["LW", "ST", "RW"], ["CM", "CM"], ["CDM"], D4],
  "4-3-3 (falso 9)": [["LW", "CF", "RW"], ["CAM", "CAM"], ["CM"], D4],
  "4-3-3 (ataque)": [["LW", "ST", "RW"], ["CAM"], ["CM", "CM"], D4],
  "4-4-1-1 (medio)": [["ST"], ["CAM"], ["LM", "CM", "CM", "RM"], D4],
  "4-4-1-1 (ataque)": [["ST"], ["CF"], ["LM", "CM", "CM", "RM"], D4],
  "4-4-2 (plano)": [["ST", "ST"], ["LM", "CM", "CM", "RM"], D4],
  "4-4-2 (pivote)": [["ST", "ST"], ["LM", "CDM", "CDM", "RM"], D4],
  "4-5-1 (plano)": [["ST"], ["LM", "CM", "CM", "CM", "RM"], D4],
  "4-5-1 (ataque)": [["ST"], ["LM", "CAM", "CAM", "RM"], ["CM"], D4],
  "5-2-1-2": [["ST", "ST"], ["CAM"], ["CM", "CM"], D5],
  "5-2-3": [["LW", "ST", "RW"], ["CM", "CM"], D5],
  "5-3-2": [["ST", "ST"], ["CM", "CM", "CM"], D5],
  "5-4-1 (plano)": [["ST"], ["LM", "CM", "CM", "RM"], D5],
  "5-4-1 (rombo)": [["ST"], ["CAM"], ["LM", "RM"], ["CDM"], D5],
};

export const FORMATION_NAMES = Object.keys(FORMATION_ROWS);
export const DEFAULT_FORMATION = "4-2-3-1 (ancho)";

const WIDE_LEFT = new Set(["LB", "LWB", "LM", "LW"]);
const WIDE_RIGHT = new Set(["RB", "RWB", "RM", "RW"]);

// Reparto horizontal (%) de las posiciones centrales de una fila, según cuántas hay y si hay bandas.
const INNER_X = {
  wide: { 1: [50], 2: [36, 64], 3: [28, 50, 72] },
  free: { 1: [50], 2: [34, 66], 3: [22, 50, 78], 4: [16, 38, 62, 84], 5: [12, 31, 50, 69, 88] },
};
// Ajuste de altura (puntos %) respecto a su fila, como en el juego: los carrileros y laterales
// suben, los extremos se quedan un poco por detrás de los delanteros.
const Y_SHIFT = { LWB: -7, RWB: -7, LB: -3, RB: -3, LW: 3, RW: 3, LF: 2, RF: 2 };

/** Casillas de una formación con su sitio en el campo (x, y en %; arriba = ataque). */
export function layoutFormation(name) {
  const rows = FORMATION_ROWS[name] ?? FORMATION_ROWS[DEFAULT_FORMATION];
  const slots = [];
  const n = rows.length;
  rows.forEach((row, r) => {
    const y = n === 1 ? 40 : 6 + (r * 70) / (n - 1);
    const wide = row.filter((p) => WIDE_LEFT.has(p) || WIDE_RIGHT.has(p)).length;
    const inner = row.filter((p) => !WIDE_LEFT.has(p) && !WIDE_RIGHT.has(p));
    const table = wide >= 2 ? INNER_X.wide : INNER_X.free;
    const xs = table[inner.length] ?? inner.map((_, i) => 20 + (i * 60) / Math.max(1, inner.length - 1));
    let ii = 0;
    row.forEach((pos) => {
      let x;
      if (WIDE_LEFT.has(pos) && wide >= 2) x = 10;
      else if (WIDE_RIGHT.has(pos) && wide >= 2) x = 90;
      else if (WIDE_LEFT.has(pos)) x = 14;
      else if (WIDE_RIGHT.has(pos)) x = 86;
      else x = xs[ii++];
      slots.push({ pos, x, y: y + (Y_SHIFT[pos] ?? 0) });
    });
  });
  slots.push({ pos: "GK", x: 50, y: 90 });
  return slots;
}

// ---- Cercanía entre posiciones (para colocar a cada jugador donde mejor encaja) ----
const NEIGHBOURS = [
  ["CB", "LB", 2], ["CB", "RB", 2], ["CB", "CDM", 2],
  ["LB", "LWB", 1], ["RB", "RWB", 1], ["LB", "LM", 2], ["RB", "RM", 2], ["LWB", "LM", 1], ["RWB", "RM", 1],
  ["CDM", "CM", 1], ["CM", "CAM", 1], ["CDM", "CAM", 2], ["CM", "LM", 2], ["CM", "RM", 2],
  ["LM", "LW", 1], ["RM", "RW", 1], ["CAM", "CF", 1], ["CAM", "LW", 2], ["CAM", "RW", 2], ["CAM", "ST", 2],
  ["LW", "LF", 1], ["RW", "RF", 1], ["LF", "CF", 1], ["RF", "CF", 1], ["CF", "ST", 1], ["LF", "ST", 1], ["RF", "ST", 1],
  ["LW", "ST", 2], ["RW", "ST", 2], ["LF", "RF", 2],
];
const DIST = {};
for (const [a, b, d] of NEIGHBOURS) {
  (DIST[a] ??= {})[b] = d;
  (DIST[b] ??= {})[a] = d;
}
const FAR = 9;

const listPositions = (p) => String(p.positions ?? "").split(/[,/]/).map((x) => x.trim().toUpperCase()).filter(Boolean);

/** 0 = es justo esa posición; más alto = peor encaje; FAR = no encaja. */
function cost(player, slotPos) {
  const list = listPositions(player);
  let best = FAR;
  list.forEach((pos, i) => {
    let c;
    if (pos === slotPos) c = 0;
    else if (pos === "GK" || slotPos === "GK") c = FAR;
    else c = DIST[pos]?.[slotPos] ?? (DIST[pos] && slotPos in (DIST[pos] ?? {}) ? 3 : FAR);
    best = Math.min(best, c + i * 0.1);
  });
  return best;
}

const ovr = (p) => Number(p.overall) || 0;

/** Reparto automático: cada jugador en una sola casilla; el titular de cada una es el mejor para esa posición. */
export function autoAssign(players, slots) {
  const lists = slots.map(() => []);
  const used = new Set();
  const order = slots
    .map((s, i) => ({ s, i, exact: players.filter((p) => cost(p, s.pos) < 1).length }))
    .sort((a, b) => a.exact - b.exact || a.i - b.i);
  for (const { s, i } of order) {
    let best = null;
    let bestScore = -Infinity;
    for (const p of players) {
      if (used.has(String(p.id))) continue;
      const c = cost(p, s.pos);
      if (c >= FAR) continue;
      const score = ovr(p) - 15 * c;
      if (score > bestScore) {
        best = p;
        bestScore = score;
      }
    }
    if (best) {
      lists[i].push(String(best.id));
      used.add(String(best.id));
    }
  }
  const rest = players.filter((p) => !used.has(String(p.id))).sort((a, b) => ovr(b) - ovr(a));
  for (const p of rest) {
    let bi = 0;
    let bc = Infinity;
    slots.forEach((s, i) => {
      const c = cost(p, s.pos) * 10 + lists[i].length;
      if (c < bc) {
        bc = c;
        bi = i;
      }
    });
    // Sin ninguna posición compatible: a la línea más parecida (portero con portero, resto a la mayor pila de su línea).
    if (bc >= FAR * 10) {
      const gk = listPositions(p).includes("GK");
      const candidates = slots.map((s, i) => i).filter((i) => (slots[i].pos === "GK") === gk);
      bi = candidates.sort((a, b) => lists[a].length - lists[b].length)[0] ?? 0;
    }
    lists[bi].push(String(p.id));
    used.add(String(p.id));
  }
  // Orden dentro de cada casilla: el titular elegido primero, después por media.
  return lists.map((ids) => {
    const [first, ...others] = ids;
    const byId = new Map(players.map((p) => [String(p.id), p]));
    others.sort((a, b) => ovr(byId.get(b)) - ovr(byId.get(a)));
    return first ? [first, ...others] : [];
  });
}

/** Une lo guardado con la plantilla actual: quita a los que ya no están y coloca a los nuevos. */
export function reconcile(players, slots, saved) {
  if (!saved || !Array.isArray(saved) || saved.length !== slots.length) return autoAssign(players, slots);
  const ids = new Set(players.map((p) => String(p.id)));
  const seen = new Set();
  const lists = saved.map((list) =>
    (Array.isArray(list) ? list : []).map(String).filter((id) => ids.has(id) && !seen.has(id) && seen.add(id)),
  );
  const missing = players.filter((p) => !seen.has(String(p.id))).sort((a, b) => ovr(b) - ovr(a));
  for (const p of missing) {
    let bi = 0;
    let bc = Infinity;
    slots.forEach((s, i) => {
      const c = cost(p, s.pos) * 10 + lists[i].length;
      if (c < bc) {
        bc = c;
        bi = i;
      }
    });
    lists[bi].push(String(p.id));
  }
  return lists;
}

/** Mueve un jugador a otra casilla: antes del jugador `beforeId`, o al final si no hay. */
export function movePlayer(lists, playerId, toSlot, beforeId = null) {
  const out = lists.map((l) => l.filter((id) => id !== String(playerId)));
  const target = out[toSlot];
  if (!target) return lists;
  const at = beforeId ? target.indexOf(String(beforeId)) : -1;
  if (at >= 0) target.splice(at, 0, String(playerId));
  else target.push(String(playerId));
  return out;
}

/**
 * Medias de la plantilla y de los once titulares (el primero de cada casilla), con la formación en uso.
 * `pitch` = lo guardado en career-prefs; sin nada guardado, el reparto automático de siempre.
 */
export function teamRatings(players, pitch = null) {
  const formation = FORMATION_NAMES.includes(pitch?.formation) ? pitch.formation : DEFAULT_FORMATION;
  const lists = reconcile(players, layoutFormation(formation), pitch?.formation === formation ? pitch.slots : null);
  const byId = new Map(players.map((p) => [String(p.id), p]));
  const average = (list) => {
    const values = list.map(ovr).filter(Boolean);
    return values.length ? Math.round(values.reduce((sum, v) => sum + v, 0) / values.length) : null;
  };
  return { formation, team: average(players), starters: average(lists.map((ids) => byId.get(ids[0])).filter(Boolean)) };
}

/** «Equipo 69 · Once 73» con los colores de las medias. */
export function renderTeamRatings({ team, starters }) {
  return `<span class="team-ratings">
    <span title="Media de toda la plantilla">Equipo ${ratingBadge(team)}</span>
    <span title="Media de los once titulares del campo">Once ${ratingBadge(starters)}</span>
  </span>`;
}

const VISIBLE = 3;

function renderSlot(slot, index, ids, byId, expanded, playerLabel) {
  const shown = expanded.has(index) ? ids : ids.slice(0, VISIBLE);
  const hidden = ids.length - shown.length;
  const rows = shown
    .map((id, i) => {
      const p = byId.get(id);
      if (!p) return "";
      return `<li class="pt-player${i === 0 ? " is-starter" : ""}${p.onLoan ? " is-on-loan" : ""}" draggable="true" data-pid="${escapeHtml(id)}" title="${escapeHtml(`${p.name} · ${p.positions ?? ""}${p.onLoan ? " · cedido" : ""} · arrastra para cambiarlo de posición`)}">
        ${ratingBadge(p.overall)}<span class="pt-name">${playerLabel(p)}</span>
      </li>`;
    })
    .join("");
  return `
    <div class="pt-slot" data-slot="${index}" style="left:${slot.x}%;top:${slot.y}%">
      <div class="pt-head">${positionTag(slot.pos)}<span class="pt-count" title="Jugadores en esta posición">${ids.length}</span></div>
      <ul class="pt-list">${rows}${hidden > 0 ? `<li class="pt-more"><button type="button" data-pt-more="${index}">+${hidden} más</button></li>` : expanded.has(index) && ids.length > VISIBLE ? `<li class="pt-more"><button type="button" data-pt-more="${index}">Ver menos</button></li>` : ""}</ul>
    </div>`;
}

/** HTML de la vista de campo. `lists` = ids por casilla. */
export function renderPitch({ players, formation, lists, expanded = new Set(), playerLabel = (p) => escapeHtml(p.name ?? "") }) {
  const slots = layoutFormation(formation);
  const byId = new Map(players.map((p) => [String(p.id), p]));
  const options = FORMATION_NAMES.map(
    (f) => `<option value="${escapeHtml(f)}"${f === formation ? " selected" : ""}>${escapeHtml(f)}</option>`,
  ).join("");
  return `
    <div class="pt-toolbar">
      <label class="field pt-formation"><span>Formación</span><select class="form-control" data-pt-formation>${options}</select></label>
      ${renderTeamRatings(teamRatings(players, { formation, slots: lists }))}
      <button type="button" class="btn btn-ghost btn-xs" data-pt-auto title="Vuelve a colocar a todos según su posición y su media">Colocar automáticamente</button>
      <span class="muted small">${players.length} jugadores · arrastra la casilla de un jugador para cambiarlo de posición</span>
    </div>
    <div class="pt-pitch" data-pt-pitch>
      <div class="pt-lines" aria-hidden="true"><span class="pt-half"></span><span class="pt-circle"></span><span class="pt-box pt-box-top"></span><span class="pt-box pt-box-bottom"></span></div>
      ${slots.map((s, i) => renderSlot(s, i, lists[i] ?? [], byId, expanded, playerLabel)).join("")}
    </div>`;
}
