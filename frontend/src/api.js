import { getCachedAllClubs, getCachedClubs, setCachedAllClubs, setCachedClubs } from "./data-cache.js";
import { loadConfig } from "./config.js";
import { loadCareer } from "./state.js";
import { cachedPlayerSearch, clearPlayerSearchCache } from "./player-search-cache.js";

const DEFAULT_FETCH_TIMEOUT_MS = 30000;

let apiBaseUrlCache = null;

async function resolveApiBaseUrl() {
  if (apiBaseUrlCache) return apiBaseUrlCache;
  const config = await loadConfig();
  apiBaseUrlCache = config.apiBaseUrl ?? "/api";
  return apiBaseUrlCache;
}

async function apiFetch(
  path,
  params = {},
  { method = "GET", timeoutMs = DEFAULT_FETCH_TIMEOUT_MS, body = undefined } = {},
) {
  const base = await resolveApiBaseUrl();
  const url = new URL(`${base}${path}`, window.location.origin);
  // Contexto de partida: el backend usa la plantilla editada de esta partida si existe.
  const ctx = careerCtx();
  if (ctx && params.ctx === undefined) url.searchParams.set("ctx", ctx);
  if (ctx) scheduleSearchWarmup(ctx);

  Object.entries(params).forEach(([key, value]) => {
    if (value !== undefined && value !== null && value !== "") {
      url.searchParams.set(key, String(value));
    }
  });

  const controller = new AbortController();
  const timeoutId = window.setTimeout(() => controller.abort(), timeoutMs);

  let response;
  try {
    response = await fetch(url.toString(), {
      method,
      signal: controller.signal,
      headers: body !== undefined ? { "Content-Type": "application/json" } : undefined,
      body: body !== undefined ? JSON.stringify(body) : undefined,
    });
  } catch (error) {
    if (error?.name === "AbortError") {
      throw new Error(`La petición tardó más de ${Math.round(timeoutMs / 1000)} s (${path}).`);
    }
    throw error;
  } finally {
    window.clearTimeout(timeoutId);
  }
  if (!response.ok) {
    let detail = response.statusText;
    try {
      const payload = await response.json();
      detail = payload.detail ?? detail;
    } catch {
      // Keep default status text when body is not JSON.
    }
    throw new Error(detail || `Request failed (${response.status})`);
  }

  return response.json();
}

function careerCtx() {
  try {
    const career = loadCareer();
    if (!career?.edition || !career?.team) return "";
    return `${career.edition}|${career.team}|${career.profileId ?? "default"}`;
  } catch {
    return "";
  }
}

export async function fetchHealth() {
  return apiFetch("/health");
}

export async function fetchBootstrapStatus() {
  return apiFetch("/bootstrap/status");
}

export async function fetchBootstrapStart() {
  return apiFetch("/bootstrap/start", {}, { method: "POST" });
}

export async function fetchClubsForEdition(edition) {
  const normalizedEdition = Number(edition);
  const cached = getCachedClubs(normalizedEdition);
  if (cached) return cached;

  const payload = await apiFetch(`/editions/${normalizedEdition}/clubs`, {}, { timeoutMs: 90000 });
  const clubs = payload.clubs ?? [];
  setCachedClubs(normalizedEdition, clubs);
  return clubs;
}

export async function fetchAllClubs() {
  const cached = getCachedAllClubs();
  if (cached) return cached;

  const payload = await apiFetch("/clubs", {}, { timeoutMs: 90000 });
  const clubs = payload.clubs ?? [];
  setCachedAllClubs(clubs);
  return clubs;
}

export async function fetchPlayersByClub(edition, clubName) {
  const payload = await memoized(`players|${edition}|${clubName}`, () =>
    apiFetch(`/editions/${edition}/players`, { club: clubName }),
  );
  return payload.players ?? [];
}

export async function fetchPlayerSearch(edition, query, limit = 50, club = null, nationality = null, positions = null, positionMode = "or") {
  // Con club, el backend añade la viabilidad del fichaje (feasibility) a cada resultado.
  // Con nationality o positions ("CB,CM"), filtra por ellas (el texto pasa a ser opcional).
  // Caché compartida entre secciones (player-search-cache.js).
  const params = { limit, club, nationality, positions, positionMode };
  return cachedPlayerSearch(careerCtx(), edition, query, params, async () => {
    const payload = await apiFetch(`/editions/${edition}/players/search`, {
      q: query,
      limit,
      club,
      nationality,
      position: positions,
      position_mode: positions ? positionMode : null,
    });
    return payload.players ?? [];
  });
}

// Pide al backend que tenga el buscador de la edición de la partida cargado en segundo plano,
// una vez por partida y sesión, para que la primera búsqueda de cualquier sección no espere.
const warmedSearch = new Set();
function scheduleSearchWarmup(ctx) {
  if (warmedSearch.has(ctx)) return;
  warmedSearch.add(ctx);
  const edition = Number(ctx.split("|")[0]);
  if (!edition) return;
  window.setTimeout(() => {
    apiFetch(`/editions/${edition}/players/search/warmup`, {}, { method: "POST" }).catch(() => warmedSearch.delete(ctx));
  }, 1500);
}

/** Nacionalidades de la edición; con club, primero las que ya tienen representación en tu plantilla. */
export async function fetchNationalities(edition, club = null) {
  const payload = await apiFetch(`/editions/${edition}/nationalities`, { club });
  return payload.nationalities ?? [];
}

export async function fetchPlayerDetail(edition, playerId) {
  return memoized(`player-detail|${edition}|${playerId}`, () =>
    apiFetch(`/editions/${edition}/player-detail/${encodeURIComponent(playerId)}`, { ctx: "" }),
  );
}

export async function fetchClubArchive(clubName) {
  // Historial del club: no cambia durante la partida; Resumen y Mercado comparten la misma copia.
  const payload = await memoized(`archive|${clubName}`, () =>
    apiFetch("/clubs/archive", { club: clubName }, { timeoutMs: 120000 }),
  );
  return structuredClone(payload);
}

export async function fetchSigningSuggestions(
  edition,
  clubName,
  maxValue = null,
  maxWage = null,
  limit = 40,
  position = null,
  { minAge = null, maxAge = null, natMin = 0, nationality = null, positionMode = "or" } = {},
) {
  const params = { club: clubName, limit };
  if (position) params.position_mode = positionMode;
  if (nationality) params.nationality = nationality;
  if (minAge) params.min_age = minAge;
  if (maxAge) params.max_age = maxAge;
  if (natMin) params.nat_min = natMin;
  if (maxValue != null && maxValue > 0) {
    params.max_value = maxValue;
  }
  if (maxWage != null && maxWage > 0) {
    params.max_wage = maxWage;
  }
  if (position != null && position !== "") {
    params.position = position;
  }
  // Cálculo pesado en el backend (1-2 s de CPU que frenan cualquier búsqueda a la vez): Resumen y
  // Mercado reutilizan el mismo resultado hasta que cambie la plantilla (clearApiMemo).
  const payload = await memoized(`suggestions|${edition}|${JSON.stringify(params)}`, () =>
    apiFetch(`/editions/${edition}/signing-suggestions`, params, { timeoutMs: 120000 }),
  );
  return structuredClone(payload);
}

export async function fetchFixtureHints(edition, clubName, limit = 24) {
  return memoized(`hints|${edition}|${clubName}|${limit}`, () =>
    apiFetch(`/editions/${edition}/fixture-hints`, { club: clubName, limit }),
  );
}

// Caché en memoria: cambiar de sección no vuelve a pedir lo mismo al backend.
const memo = new Map();
export function clearApiMemo() {
  memo.clear();
  clearPlayerSearchCache();
}

function memoized(rawKey, loader) {
  const key = `${careerCtx()}#${rawKey}`;
  if (!memo.has(key)) {
    memo.set(
      key,
      loader().catch((error) => {
        memo.delete(key);
        throw error;
      }),
    );
  }
  return memo.get(key);
}

export async function fetchClubNarrative(edition, clubName, variant = 0) {
  return memoized(`narrative|${edition}|${clubName}|${variant}`, () =>
    apiFetch(`/editions/${edition}/narrative`, { club: clubName, variant }, { timeoutMs: 120000 }),
  );
}

export async function fetchClubRealism(edition, clubName) {
  return memoized(`realism|${edition}|${clubName}`, () =>
    apiFetch(`/editions/${edition}/realism`, { club: clubName }, { timeoutMs: 120000 }),
  );
}

export async function fetchCareerSaves() {
  return apiFetch("/career-saves", {}, { timeoutMs: 30000 });
}

export async function fetchCareerSaveProfiles(edition, team) {
  const normalizedEdition = Number(edition);
  return apiFetch(`/career-saves/profiles`, { edition: normalizedEdition, team: team ?? "" }, { timeoutMs: 30000 });
}

export async function fetchCareerSaveState(edition, team, profileId) {
  const normalizedEdition = Number(edition);
  return apiFetch(
    `/career-saves/state`,
    { edition: normalizedEdition, team: team ?? "", profileId: profileId ?? "" },
    { timeoutMs: 30000 },
  );
}

export async function saveCareerSaveState(payload) {
  return apiFetch(`/career-saves/state`, {}, { method: "POST", body: payload, timeoutMs: 30000 });
}

export async function fetchRandomClub(edition) {
  const normalizedEdition = Number(edition);
  return apiFetch(`/editions/${normalizedEdition}/random-club`, {}, { timeoutMs: 30000 });
}

export async function fetchRandomPlayer(edition) {
  const normalizedEdition = Number(edition);
  return apiFetch(`/editions/${normalizedEdition}/random-player`, {}, { timeoutMs: 30000 });
}

export async function fetchAllPlayersForEdition(edition) {
  const normalizedEdition = Number(edition);
  return apiFetch(`/editions/${normalizedEdition}/all-players`, {}, { timeoutMs: 120000 });
}

export async function fetchGenAiStatus() {
  return apiFetch("/genai/status", {}, { timeoutMs: 10000 });
}

/** Elige el modelo de Ollama para todas las funciones de IA. Devuelve el estado nuevo. */
export async function saveGenAiModel(model) {
  return apiFetch("/genai/model", {}, { method: "POST", timeoutMs: 15000, body: { model } });
}

export async function fetchGenAiEnhance({
  edition,
  team,
  profileId,
  scope = "temporada",
  maxValue = null,
  maxWage = null,
  position = null,
  playerId = null,
  situation = null,
  ...filters // filtros del Mercado para el Director deportivo (positionMode, nationality, edad…)
}) {
  const extra = Object.fromEntries(Object.entries(filters).filter(([, v]) => v !== null && v !== undefined && v !== ""));
  return apiFetch(
    "/genai/enhance",
    {},
    {
      method: "POST",
      body: {
        edition: Number(edition),
        team: team ?? "",
        profileId: profileId ?? undefined,
        scope: scope ?? "temporada",
        maxValue: maxValue ?? undefined,
        maxWage: maxWage ?? undefined,
        position: position ?? undefined,
        playerId: playerId ?? undefined,
        situation: situation ?? undefined,
        ...extra,
      },
      timeoutMs: 300000,
    },
  );
}


// ---------------------------------------------------------------------------------------
// Editor de plantilla (solo cambia la partida guardada)
// ---------------------------------------------------------------------------------------

// Contexto de la partida (clasificación, cambios, goleadores, progresión y reglas).
export async function fetchGameContext(career) {
  return memoized(`game-context|${career.edition}|${career.team}|${career.profileId ?? "default"}`, () =>
    apiFetch(
      "/game-context",
      { edition: Number(career.edition), team: career.team, profileId: career.profileId ?? "default" },
      { timeoutMs: 120000 },
    ),
  );
}

export async function fetchSquadEditor(edition, team, profileId) {
  return apiFetch("/squad-editor", { edition: Number(edition), team, profileId: profileId ?? "default" }, { timeoutMs: 60000 });
}

// Página de cantera: juveniles apuntados, sub-21 del primer equipo y regla de cantera.
export async function apiFetchAcademy(career) {
  return apiFetch(
    "/academy",
    { edition: Number(career.edition), team: career.team, profileId: career.profileId ?? "default" },
    { timeoutMs: 60000 },
  );
}

export async function postSquadEditor(career, action, extra = {}) {
  const result = await apiFetch(
    "/squad-editor",
    {},
    {
      method: "POST",
      timeoutMs: 60000,
      body: {
        edition: Number(career.edition),
        team: career.team,
        profileId: career.profileId ?? "default",
        action,
        ...extra,
      },
    },
  );
  // Todo lo demás (plantilla, realismo, narrativa, mercado, IA) debe recalcularse.
  clearApiMemo();
  window.dispatchEvent(new CustomEvent("career-data-changed"));
  return result;
}

// ---------------------------------------------------------------------------------------
// IA en segundo plano
// ---------------------------------------------------------------------------------------

export async function startAiBackground(career, force = false) {
  return apiFetch(
    "/genai/background",
    {},
    {
      method: "POST",
      timeoutMs: 20000,
      body: { edition: Number(career.edition), team: career.team, profileId: career.profileId ?? "default", force },
    },
  );
}

export async function fetchAiBackground(career) {
  return apiFetch(
    "/genai/background",
    { edition: Number(career.edition), team: career.team, profileId: career.profileId ?? "default" },
    { timeoutMs: 20000 },
  );
}

// ---------------------------------------------------------------------------------------
// Dificultad de las reglas
// ---------------------------------------------------------------------------------------

export async function saveRulesSettings(career, patch) {
  const result = await apiFetch(
    "/rules-settings",
    {},
    {
      method: "POST",
      timeoutMs: 60000,
      body: { edition: Number(career.edition), team: career.team, profileId: career.profileId ?? "default", ...patch },
    },
  );
  clearApiMemo();
  window.dispatchEvent(new CustomEvent("career-data-changed"));
  return result;
}

/** Retos del club: estatus, deber y temporadas épicas de su historia real. */
export async function fetchClubChallenges(career) {
  return apiFetch("/club-challenges", saveBody(career), { timeoutMs: 60000 });
}

/** patch: { duty: true|false } o { feat: id, active: true|false }. */
export async function saveClubChallenge(career, patch) {
  const result = await apiFetch("/club-challenges", {}, { method: "POST", timeoutMs: 60000, body: { ...saveBody(career), ...patch } });
  clearApiMemo();
  window.dispatchEvent(new CustomEvent("career-data-changed"));
  return result;
}

// ---------------------------------------------------------------------------------------
// Chat de la carrera
// ---------------------------------------------------------------------------------------

export async function fetchCareerChat(career) {
  return apiFetch(
    "/career-chat",
    { edition: Number(career.edition), team: career.team, profileId: career.profileId ?? "default" },
    { timeoutMs: 20000 },
  );
}

export async function askCareerChat(career, question) {
  return apiFetch(
    "/career-chat",
    {},
    {
      method: "POST",
      timeoutMs: 300000,
      body: { edition: Number(career.edition), team: career.team, profileId: career.profileId ?? "default", question },
    },
  );
}

export async function clearCareerChat(career) {
  return apiFetch(
    "/career-chat",
    {},
    {
      method: "POST",
      timeoutMs: 20000,
      body: { edition: Number(career.edition), team: career.team, profileId: career.profileId ?? "default", action: "clear" },
    },
  );
}

// ---------------------------------------------------------------------------------------
// Resumen IA de los retos activos
// ---------------------------------------------------------------------------------------

export async function fetchChallengeSummary(career) {
  return apiFetch(
    "/challenge-summary",
    { edition: Number(career.edition), team: career.team, profileId: career.profileId ?? "default" },
    { timeoutMs: 15000 },
  );
}

export async function generateChallengeSummary(career) {
  return apiFetch(
    "/challenge-summary",
    {},
    {
      method: "POST",
      timeoutMs: 260000,
      body: { edition: Number(career.edition), team: career.team, profileId: career.profileId ?? "default" },
    },
  );
}

// ---------------------------------------------------------------------------------------
// Preselección de fichajes (Mercado) e Informe fichaje (Despacho IA)
// ---------------------------------------------------------------------------------------

const saveBody = (career) => ({ edition: Number(career.edition), team: career.team, profileId: career.profileId ?? "default" });

export async function fetchShortlist(career) {
  return apiFetch("/shortlist", saveBody(career), { timeoutMs: 60000 });
}

/** action: "add" | "remove" | "clear". Avisa al resto de la app (Mercado y Despacho IA) con «shortlist-changed». */
export async function updateShortlist(career, action, playerId = null, origin = null) {
  const result = await apiFetch(
    "/shortlist",
    {},
    { method: "POST", timeoutMs: 60000, body: { ...saveBody(career), action, playerId: playerId ?? undefined, origin: origin ?? undefined } },
  );
  window.dispatchEvent(new CustomEvent("shortlist-changed", { detail: result }));
  return result;
}

export async function fetchTransferReports(career) {
  return apiFetch("/transfer-reports", saveBody(career), { timeoutMs: 30000 });
}

/** action: "create" (playerIds) | "evaluate" (reportId, playerId, useAi) | "delete" (reportId). */
/** Simula fichar una combinación de la preselección: reglas antes y después (no guarda nada). */
export async function postMarketSim(career, signings, adjustBudget = true) {
  return apiFetch("/market-sim", {}, { method: "POST", timeoutMs: 90000, body: { ...saveBody(career), signings, adjustBudget } });
}

export async function postTransferReport(career, action, extra = {}) {
  return apiFetch(
    "/transfer-reports",
    {},
    { method: "POST", timeoutMs: action === "evaluate" ? 300000 : 60000, body: { ...saveBody(career), action, ...extra } },
  );
}

// ---------------------------------------------------------------------------------------
// Bandeja del despacho (mensajes con consecuencias) y sucesos manuales
// ---------------------------------------------------------------------------------------

export async function fetchInbox(career, { sync = true } = {}) {
  const result = await apiFetch("/inbox", { ...saveBody(career), sync: sync ? "true" : "false" }, { timeoutMs: 90000 });
  if (typeof result?.pending === "number") window.dispatchEvent(new CustomEvent("inbox-count", { detail: { pending: result.pending } }));
  return result;
}

/** Solo el número de mensajes sin responder (no revisa la partida). */
export async function fetchInboxCount(career) {
  return apiFetch("/inbox/count", saveBody(career), { timeoutMs: 15000 });
}

/** action: "answer" (messageId, optionId) | "event" (type, fields) | "event_delete" (eventId) | "rewrite" | "template" (messageId). */
export async function postInbox(career, action, extra = {}) {
  const result = await apiFetch("/inbox", {}, { method: "POST", timeoutMs: 90000, body: { ...saveBody(career), action, ...extra } });
  window.dispatchEvent(new CustomEvent("inbox-changed", { detail: result }));
  return result;
}

// ---------------------------------------------------------------------------------------
// Historia de la carrera (arcos vivos y capítulos, a partir de la Bandeja)
// ---------------------------------------------------------------------------------------

export async function fetchStory(career) {
  return apiFetch("/story", saveBody(career), { timeoutMs: 90000 });
}

/** action: "follow" | "unfollow" (arcId) | "narrate" (chapterId, force). */
export async function postStory(career, action, extra = {}) {
  return apiFetch("/story", {}, { method: "POST", timeoutMs: action === "narrate" ? 480000 : 30000, body: { ...saveBody(career), action, ...extra } });
}

// ---------------------------------------------------------------------------------------
// Resumen de cierre de temporada (pop-up al pasar de temporada)
// ---------------------------------------------------------------------------------------

/** { pending, review, latest, index }: el pendiente de ver, uno concreto (reviewId) o el último. */
export async function fetchSeasonReview(career, reviewId) {
  return apiFetch("/season-review", { ...saveBody(career), reviewId: reviewId ?? undefined }, { timeoutMs: 30000 });
}

export async function markSeasonReviewSeen(career, reviewId) {
  return apiFetch("/season-review/seen", {}, { method: "POST", timeoutMs: 15000, body: { ...saveBody(career), reviewId } });
}

/** Preguntas de cierre de temporada (lo que la app no puede comprobar). */
export async function fetchSeasonClose(career) {
  return apiFetch("/season-close", saveBody(career), { timeoutMs: 120000 });
}

export async function answerSeasonClose(career, key, verdict) {
  return apiFetch("/season-close/answer", {}, { method: "POST", timeoutMs: 120000, body: { ...saveBody(career), key, verdict } });
}

// ---------------------------------------------------------------------------------------
// Ruta de la temporada (barra de hitos fija arriba)
// ---------------------------------------------------------------------------------------

export async function fetchSeasonPath(career) {
  return apiFetch("/season-path", saveBody(career), { timeoutMs: 15000 });
}

/** action: "visit" (section) | "done" | "skip" | "undo" (milestoneId) | "close_winter" | "reopen_winter" | "hide" | "show". */
export async function postSeasonPath(career, action, extra = {}) {
  return apiFetch("/season-path", {}, { method: "POST", timeoutMs: 15000, body: { ...saveBody(career), action, ...extra } });
}

// ---------------------------------------------------------------------------------------
// Copias de la partida (guardar y volver a un punto anterior)
// ---------------------------------------------------------------------------------------

/** { copies: las 3 más nuevas, undo: la automática de la última carga }. */
export async function fetchSaveCopies(career) {
  return apiFetch("/save-copies", saveBody(career), { timeoutMs: 20000 });
}

/** action: "save" | "load" (copyId). Tras "load" quien llama debe recargar la app entera. */
export async function postSaveCopy(career, action, extra = {}) {
  return apiFetch("/save-copies", {}, { method: "POST", timeoutMs: 90000, body: { ...saveBody(career), action, ...extra } });
}
