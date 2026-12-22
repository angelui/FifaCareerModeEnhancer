// Carga de las secciones: barra bajo las cifras de la partida con el progreso de cada sección del menú.
// Al abrir la partida pide por adelantado los datos de todas las secciones; lo más lento queda en la caché
// de api.js, así que después se abren sin esperar. Cada barra avanza con las peticiones reales que ya han
// respondido. Cuando está todo, la barra desaparece; si algo falla, se queda con un botón para reintentar.
import {
  apiFetchAcademy,
  fetchAiBackground,
  fetchCareerSaveState,
  fetchChallengeSummary,
  fetchClubArchive,
  fetchClubNarrative,
  fetchClubRealism,
  fetchFixtureHints,
  fetchGameContext,
  fetchInbox,
  fetchNationalities,
  fetchPlayersByClub,
  fetchSeasonReview,
  fetchShortlist,
  fetchSigningSuggestions,
  fetchSquadEditor,
  fetchStory,
  fetchTransferReports,
} from "../api.js";
import { getNarrativeVariant } from "../career-prefs.js";
import { escapeHtml } from "../ui.js";

const SHOW_AFTER_MS = 300; // si todo responde al momento, la barra no llega a salir
const HIDE_AFTER_MS = 900; // tiempo para ver que ha terminado

// Los argumentos son los mismos que usa cada vista al abrirse: si cambian allí, cámbialos aquí o la caché no sirve.
const REQUESTS = {
  realism: (c) => fetchClubRealism(c.edition, c.team),
  editor: (c) => fetchSquadEditor(c.edition, c.team, c.profileId),
  narrative: (c) => fetchClubNarrative(c.edition, c.team, getNarrativeVariant(c)),
  inbox: (c) => fetchInbox(c, { sync: false }), // solo lee: no crea mensajes
  story: (c) => fetchStory(c),
  context: (c) => fetchGameContext(c),
  save: (c) => fetchCareerSaveState(c.edition, c.team, c.profileId ?? "default"),
  players: (c) => fetchPlayersByClub(c.edition, c.team),
  academy: (c) => apiFetchAcademy(c),
  archive: (c) => fetchClubArchive(c.team),
  review: (c) => fetchSeasonReview(c),
  shortlist: (c) => fetchShortlist(c),
  nationalities: (c) => fetchNationalities(c.edition, c.team),
  suggestions: (c) => fetchSigningSuggestions(c.edition, c.team, null, null, 60, null),
  clubRivals: (c) => fetchFixtureHints(c.edition, c.team, 30),
  leagueRivals: (c) => fetchFixtureHints(c.edition, c.team, 60),
  challenge: (c) => fetchChallengeSummary(c),
  aiStatus: (c) => fetchAiBackground(c),
  reports: (c) => fetchTransferReports(c),
};

// Tardan segundos: van al final para que no frenen a las demás (salvo las de la sección abierta).
const SLOW = ["narrative", "suggestions", "clubRivals", "leagueRivals"];

// Nombre corto (caben todas en una fila) y peticiones de cada sección.
const SECTIONS = {
  home: { label: "Inicio", needs: ["realism", "narrative", "inbox", "story"] },
  map: { label: "Mapa", needs: ["save", "editor", "realism", "archive"] },
  inbox: { label: "Bandeja", needs: ["inbox"] },
  "game-context": { label: "Contexto", needs: ["context", "story"] },
  "club-context": { label: "Club", needs: ["realism", "context", "review", "narrative", "clubRivals"] },
  "squad-editor": { label: "Editor", needs: ["editor", "players", "realism"] },
  academy: { label: "Cantera", needs: ["academy"] },
  "roster-tools": { label: "Mercado", needs: ["realism", "shortlist", "archive", "nationalities", "suggestions"] },
  "objectives-matches": { label: "Junta", needs: ["realism", "leagueRivals"] },
  realism: { label: "Reglas", needs: ["realism", "challenge"] },
  "ai-tools": { label: "IA", needs: ["aiStatus", "reports", "challenge", "story"] },
};

const careerId = (c) => `${c?.edition}|${c?.team}|${c?.profileId ?? "default"}`;

let run = null; // { id, career, sections, status: { petición: "wait" | "busy" | "ok" | "error" }, visible }

const isOver = () => Object.values(run.status).every((s) => s === "ok" || s === "error");
const hasErrors = () => Object.values(run.status).includes("error");

function renderItem({ id, name }) {
  const { label = name, needs } = SECTIONS[id];
  const count = (state) => needs.filter((key) => run.status[key] === state).length;
  const done = count("ok");
  const failed = count("error") > 0;
  const state = failed ? "error" : done === needs.length ? "done" : count("busy") ? "busy" : "wait";
  const mark = { error: "Reintentar", done: "✓" }[state] ?? `${done}/${needs.length}`;
  const head = `<span class="ld-head"><span>${escapeHtml(label)}</span><span class="ld-mark">${mark}</span></span>`;
  const bar = `<span class="ld-track" role="progressbar" aria-label="${escapeHtml(name)}" aria-valuemin="0" aria-valuemax="${needs.length}" aria-valuenow="${done}"><span class="ld-fill" style="width:${(done / needs.length) * 100}%"></span></span>`;
  return failed
    ? `<div class="ld-item is-error"><button type="button" data-ld-retry title="${escapeHtml(name)}: no se pudo cargar">${head}</button>${bar}</div>`
    : `<div class="ld-item is-${state}" title="${escapeHtml(name)}">${head}${bar}</div>`;
}

function paint() {
  const root = document.getElementById("section-progress");
  if (!root) return;
  root.hidden = !run?.visible;
  if (root.hidden) {
    root.innerHTML = "";
    return;
  }
  // Se repinta solo la sección que cambia: así las demás conservan su animación.
  run.sections.forEach((section, index) => {
    const html = renderItem(section);
    const current = root.children[index];
    if (current?.dataset.html === html) return;
    const box = document.createElement("div");
    box.innerHTML = html;
    const next = box.firstElementChild;
    next.dataset.html = html;
    const from = current?.querySelector(".ld-fill")?.style.width;
    if (!current) {
      root.append(next);
      return;
    }
    const fill = next.querySelector(".ld-fill");
    const to = fill.style.width;
    fill.style.width = from;
    current.replaceWith(next);
    void fill.offsetWidth; // arranca la transición desde el valor anterior
    fill.style.width = to;
  });
}

async function load(keys) {
  const mine = run;
  keys.forEach((key) => (mine.status[key] = "wait"));
  window.setTimeout(() => {
    if (mine !== run || isOver()) return;
    mine.visible = true;
    paint();
  }, SHOW_AFTER_MS);

  // De una en una: son cálculos del backend, que a la vez atiende a la sección que tienes abierta.
  for (const key of keys) {
    mine.status[key] = "busy";
    paint();
    try {
      await REQUESTS[key](mine.career);
      mine.status[key] = "ok";
    } catch {
      mine.status[key] = "error"; // la sección enseña el motivo al abrirla
    }
    if (mine !== run) return;
    paint();
  }
  if (hasErrors()) {
    mine.visible = true;
    paint();
    return;
  }
  window.setTimeout(() => {
    if (mine !== run) return;
    mine.visible = false;
    paint();
  }, HIDE_AFTER_MS);
}

function retry() {
  load(Object.keys(run.status).filter((key) => run.status[key] === "error"));
  paint();
}

/** Se llama en cada navegación; solo carga al abrir la partida. `current` es la sección abierta: va la primera. */
export function initSectionProgress(config, career, current) {
  const root = document.getElementById("section-progress");
  if (root && !root.dataset.bound) {
    root.dataset.bound = "1";
    root.addEventListener("click", (event) => {
      if (event.target.closest("[data-ld-retry]")) retry();
    });
  }
  if (run?.id === careerId(career)) {
    paint();
    return;
  }
  const sections = [
    { id: "home", name: "Inicio" },
    { id: "map", name: "Mapa del club" },
    ...(config.sections ?? []).filter((s) => !s.hidden).map((s) => ({ id: s.id, name: s.label })),
  ].filter((s) => SECTIONS[s.id]);
  run = { id: careerId(career), career, sections, status: {}, visible: false };
  const all = sections.flatMap((s) => SECTIONS[s.id].needs);
  const isSlow = (key) => SLOW.includes(key);
  load([...new Set([...(SECTIONS[current]?.needs ?? []), ...all.filter((key) => !isSlow(key)), ...all.filter(isSlow)])]);
}
