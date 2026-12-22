// Cifras clave: barra fija bajo la ruta de la temporada con el dinero, los cupos y las medias.
// Todo sale del backend (realismo y Editor); con una simulación del Mercado a la vista enseña también
// cómo quedaría cada cifra. Cada grupo es un botón que lleva a donde se ve y se cambia.
import { clearApiMemo, fetchClubRealism, fetchSquadEditor } from "../api.js";
import { getPitch } from "../career-prefs.js";
import { escapeHtml } from "../ui.js";
import { countBrokenLimits } from "../views/roster-tools.fixed.js";
import { formatMoney } from "../views/section-shell.js";
import { renderTeamRatings, teamRatings } from "../views/squad-pitch.js";
import { openFeature } from "./feature-finder.js";

let career = null;
let data = null; // { real, editor }
let sim = null; // detalle de «market-sim» mientras hay una simulación a la vista
let seq = 0;

const careerId = (c) => `${c?.edition}|${c?.team}|${c?.profileId ?? "default"}`;

function money(value) {
  const amount = Number(value);
  if (value == null || !Number.isFinite(amount)) return "—";
  if (amount === 0) return "0 €";
  return amount < 0 ? `−${formatMoney(-amount, 2)}` : formatMoney(amount, 2);
}

const ofLimit = (count, limit) => (count == null ? "—" : limit == null ? String(count) : `${count} de ${limit}`);

/** Datos de una foto de la partida (la de ahora o la simulada) con la misma forma. */
function snapshot({ budget, market, wageBill, broken }) {
  const slot = market?.windows?.[market?.window] ?? {};
  return {
    budget: money(budget?.maxTransfer),
    usable: market?.budgetLeft == null ? null : money(market.budgetLeft),
    wages: money(wageBill),
    wageRoom: money(budget?.maxWage),
    signings: ofLimit(slot.count, slot.limit),
    squad: ofLimit(market?.squadSize, market?.squadMax),
    broken: String(broken),
  };
}

function figure(label, key, now, next) {
  if (now[key] == null) return "";
  const changed = next && next[key] != null && next[key] !== now[key];
  return `<span>${label}</span><strong>${escapeHtml(now[key])}</strong>${changed ? `<em title="Con los fichajes simulados">sim. ${escapeHtml(next[key])}</em>` : ""}`;
}

function paint() {
  const root = document.getElementById("key-figures");
  if (!root || !data) return;
  const { real, editor } = data;
  const wage = editor.wageBill ?? {};
  const now = snapshot({ budget: editor.budget, market: real.rules?.market, wageBill: wage.total, broken: countBrokenLimits(real) });
  const next = sim ? snapshot({ budget: sim.budget, market: sim.market, wageBill: sim.wageBill, broken: sim.broken }) : null;
  const wageOver = (wage.limits ?? []).some((l) => l.state === "over");
  const group = (feature, content, bad = false) =>
    `<button type="button" class="kf-group${bad ? " is-bad" : ""}" data-kf="${feature}" title="Ir a donde se ve y se cambia">${content}</button>`;
  const ratings = teamRatings(editor.players ?? [], getPitch(career));
  root.innerHTML = [
    group("budget", figure("Presupuesto total", "budget", now, next) + figure("usable", "usable", now, next)),
    group("wages", figure("Salario total", "wages", now, next) + figure("disponible", "wageRoom", now, next), wageOver),
    group("limits", figure("Fichajes", "signings", now, next)),
    group("squad", figure("Plantilla", "squad", now, next)),
    group("limits", figure("Límites rotos", "broken", now, next), now.broken !== "0"),
    `<button type="button" class="kf-group kf-lineup" data-kf="lineup" title="Alineación ${escapeHtml(ratings.formation)}: ir al campo"><strong>${escapeHtml(ratings.formation.replace(/ \(.*/, ""))}</strong>${renderTeamRatings(ratings)}</button>`,
  ].join("");
  root.hidden = false;
}

async function refresh() {
  const current = career;
  if (!current) return;
  const mine = ++seq;
  try {
    const [real, editor] = await Promise.all([
      fetchClubRealism(current.edition, current.team),
      fetchSquadEditor(current.edition, current.team, current.profileId),
    ]);
    if (mine !== seq || careerId(current) !== careerId(career)) return;
    data = { real, editor };
    paint();
  } catch {
    // La barra es un resumen: si falla una petición se queda como estaba y la sección avisa del error.
  }
}

/** Se llama en cada navegación, como la ruta de la temporada. */
export function initKeyFigures(nextCareer) {
  if (careerId(nextCareer) !== careerId(career)) data = null;
  career = nextCareer;
  sim = null; // la simulación solo vive mientras el Mercado está abierto
  const root = document.getElementById("key-figures");
  if (root && !root.dataset.bound) {
    root.dataset.bound = "1";
    root.addEventListener("click", (event) => {
      const button = event.target.closest("[data-kf]");
      if (button) openFeature(button.dataset.kf);
    });
  }
  paint();
  refresh();
}

window.addEventListener("market-sim", (event) => {
  sim = event.detail ?? null;
  paint();
});
window.addEventListener("lineup-changed", paint);
window.addEventListener("career-data-changed", refresh);
window.addEventListener("inbox-changed", () => {
  // Una respuesta de la Bandeja puede mover dinero sin pasar por el Editor.
  clearApiMemo();
  refresh();
});
