import { fetchClubRealism, fetchGenAiEnhance, fetchGenAiStatus, fetchNationalities, fetchPlayerSearch, fetchShortlist, updateShortlist } from "../api.js";
import { bindPositionFilter, renderPositionFilter } from "../ui/position-filter.js";
import { escapeHtml, icon, ratingBadge, positionTags } from "../ui.js";
import { notice, tag } from "../ui/components.js";
import { assertCareerReady } from "../ui/section-loader.js";
import { formatMoney, renderSectionShell, renderStatus } from "./section-shell.js";
import { getAiBackground, refreshAiBackground } from "../ui/ai-background.js";
import { mountTransferReport } from "./transfer-report.js";

// Avisos de la IA con la pieza común (error en rojo, aviso en naranja).
const aiFailed = (message) => notice({ tone: "bad", title: "La IA ha fallado", body: `<p>${escapeHtml(message)}</p>` });
const aiWarn = (message) => notice({ tone: "warn", body: `<p>${escapeHtml(message)}</p>` });

// Narrador, Sala de prensa y Presidente pasaron a la Bandeja del despacho (mensajes con
// consecuencias). Su código de render sigue aquí para mostrar generaciones antiguas.
const RETIRED_TOOLS = new Set(["temporada", "prensa", "junta"]);
const TOOLS = [
  {
    id: "ojeador",
    title: "Ojeador",
    role: "Informe de un jugador",
    text: "Elige cualquier jugador de la base y recibe un informe: fortalezas, riesgos, encaje y cómo negociar.",
  },
  {
    id: "director",
    title: "Director deportivo",
    role: "Plan de mercado",
    text: "Jugadores viables (filtrados por el motor de realismo y tus filtros) y a quién vender o ceder: 4 con IA local, 8 sin ella. Con la IA local tarda; sin ella el plan sale al instante, calculado con los datos de la partida.",
  },
  {
    id: "informe",
    title: "Informe fichaje",
    role: "Evaluación de la preselección",
    text: "Elige uno o varios jugadores de tu preselección del Mercado y el ojeador, el director deportivo, el cuerpo técnico, la junta, el vestuario, la afición y la prensa evalúan el fichaje. Sin IA local se usa una evaluación automática con los datos de la partida.",
  },
];

function toolForm(tool, career) {
  if (tool === "ojeador") {
    return `
      <label class="field-label">Jugador a observar (FIFA ${career.edition})
        <input id="ai-player-search" type="search" placeholder="Escribe un nombre…" autocomplete="off" />
      </label>
      <div id="ai-player-results" class="pick-list"></div>
      <input id="ai-player-id" type="hidden" />`;
  }
  if (tool === "director") {
    // Mismos filtros que Mercado › Sugerencias (y el mismo filtro de posiciones AND/OR).
    return `
      <div class="filter-bar" id="ai-director-filters">
        <label>Presupuesto (€)<input id="ai-max-value" type="number" min="0" step="100000" /></label>
        <label>Sueldo máx. semanal (€)<input id="ai-max-wage" type="number" min="0" step="1000" /></label>
        ${renderPositionFilter("ai-director")}
        <label>Nacionalidad<select id="ai-nationality"><option value="">Todas</option></select></label>
        <label class="age-range">Edad
          <span class="age-inputs"><input id="ai-min-age" type="number" min="14" max="50" placeholder="mín" /><span>a</span><input id="ai-max-age" type="number" min="14" max="50" placeholder="máx" /></span>
        </label>
        <span class="nat-priority">
          <label class="check"><input id="ai-nat-priority" type="checkbox" /> Priorizar nacionalidades del club</label>
          <select id="ai-nat-threshold" aria-label="Cuántos compatriotas">
            <option value="2">con más de 1 jugador</option>
            <option value="1">con más de 0 jugadores</option>
          </select>
        </span>
        <label class="check"><input id="ai-hide-improbable" type="checkbox" checked /> Ocultar improbables</label>
        <label class="check"><input id="ai-exclude-free" type="checkbox" /> Sin agentes libres</label>
        <label class="check"><input id="ai-director-use-ai" type="checkbox" checked /> <span id="ai-director-ai-label">Usar IA local</span></label>
      </div>`;
  }
  if (tool === "prensa") {
    return `<label class="field-label">Situación
      <textarea id="ai-situation" rows="3" placeholder="Ej.: Hemos perdido el derbi 0-3 y el delantero estrella pide salir."></textarea></label>`;
  }
  if (tool === "junta") {
    return `<label class="field-label">¿Cómo va la temporada?
      <textarea id="ai-situation" rows="3" placeholder="Ej.: Vamos 6º en liga a 4 puntos de Europa, eliminados en copa en octavos, he subido a dos canteranos."></textarea></label>`;
  }
  return `<p class="muted small">No necesita datos: usa la plantilla, el prestigio y los objetivos del club.</p>`;
}

/** Texto legible aunque el modelo devuelva un objeto ({ titulo: "…" }) en vez de una cadena. */
function asText(value) {
  if (value == null) return "";
  if (typeof value === "string") return value;
  if (Array.isArray(value)) return value.map(asText).filter(Boolean).join(" ");
  if (typeof value === "object") {
    const key = ["texto", "text", "titular", "titulo", "title", "respuesta", "pregunta"].find((k) => typeof value[k] === "string");
    return key ? value[key] : Object.values(value).filter((v) => typeof v === "string").join(" ");
  }
  return String(value);
}

const list = (items) => (items?.length ? `<ul class="narrative-list">${items.map((i) => `<li>${escapeHtml(asText(i))}</li>`).join("")}</ul>` : "");

const HEADLINE_TONES = ["Elogioso", "Crítico", "Rumores"];
const ANSWER_TONES = ["Calmada", "Ambiciosa", "Polémica"];

function renderPress(result) {
  const headlines = (result.titulares ?? []).map(asText).filter(Boolean);
  const questions = (result.preguntas ?? []).filter((q) => q && asText(q.pregunta ?? q));
  if (!headlines.length && !questions.length) return aiWarn("La IA no devolvió titulares legibles. Pulsa «Ejecutar IA» otra vez.");
  return `
    <article class="ai-paper press-room">
      ${
        headlines.length
          ? `<h2>Titulares</h2>
            <div class="press-headlines">${headlines
              .map(
                (h, i) => `<div class="press-headline"><span class="press-tone">${escapeHtml(HEADLINE_TONES[i] ?? "Titular")}</span><p>${escapeHtml(h)}</p></div>`,
              )
              .join("")}</div>`
          : ""
      }
      ${
        questions.length
          ? `<h2>Rueda de prensa</h2>
            ${questions
              .map(
                (q) => `<div class="press-q"><p class="eyebrow">${escapeHtml(asText(q.periodista) || "Periodista")}</p><p><strong>${escapeHtml(asText(q.pregunta ?? q))}</strong></p>
                  ${(q.respuestas ?? []).length ? `<ul class="press-answers">${(q.respuestas ?? [])
                    .map((r, i) => `<li><span class="press-tone">${escapeHtml(ANSWER_TONES[i] ?? "Respuesta")}</span> ${escapeHtml(asText(r))}</li>`)
                    .join("")}</ul>` : ""}</div>`,
              )
              .join("")}`
          : ""
      }
    </article>`;
}

// Preselección del Mercado (ids): el Director deportivo ofrece meter a cada jugador en ella.
let shortlistIds = new Set();

function shortlistButton(p) {
  const id = String(p.id ?? "");
  if (!id) return "";
  const inList = shortlistIds.has(id);
  return `<button type="button" class="btn ${inList ? "btn-ghost" : "btn-primary"} btn-xs" data-director-short="${escapeHtml(id)}" data-reason="${escapeHtml(p.reason ?? "")}" title="${inList ? "Quitar de la preselección" : "Añadir a la preselección del Mercado"}">${inList ? "✓ En preselección" : "+ Preselección"}</button>`;
}

function renderResult(result) {
  switch (result.tool) {
    case "temporada":
      return `
        <article class="ai-paper">
          <p class="eyebrow">Enfoque: ${escapeHtml(result.angle ?? "")}</p>
          <h2 class="paper-headline">${escapeHtml(result.titular || "Arranca la temporada")}</h2>
          <p class="paper-lead">${escapeHtml(result.apertura)}</p>
          <div class="story-grid">${(result.historias ?? [])
            .map((h) => `<article class="story-card"><h3>${escapeHtml(h.titulo ?? "")}</h3><p>${escapeHtml(h.texto ?? "")}</p></article>`)
            .join("")}</div>
          ${result.claves?.length ? `<h3>Claves de la temporada</h3>${list(result.claves)}` : ""}
        </article>`;
    case "ojeador": {
      const p = result.player ?? {};
      const f = result.feasibility ?? {};
      return `
        <article class="ai-paper">
          <div class="scout-head">${ratingBadge(p.overall, { size: "lg" })}
            <div><h2>${escapeHtml(p.name ?? "")}</h2><p class="muted">${escapeHtml(p.club ?? "")} · ${positionTags(p.positions)} · ${p.age} años · POT ${ratingBadge(p.potential)}</p></div>
            <span class="verdict verdict-${escapeHtml(f.tone ?? "")}">${escapeHtml(f.verdict ?? "")}</span>
          </div>
          <p class="paper-lead"><strong>${escapeHtml(result.veredicto ?? "")}.</strong> ${escapeHtml(result.resumen ?? "")}</p>
          <div class="two-col">
            <div><h3>Fortalezas</h3>${list(result.fortalezas)}</div>
            <div><h3>Riesgos</h3>${list(result.riesgos)}</div>
          </div>
          ${result.encaje ? `<p><strong>Encaje:</strong> ${escapeHtml(result.encaje)}</p>` : ""}
          ${result.negociacion ? `<p><strong>Negociación:</strong> ${escapeHtml(result.negociacion)}</p>` : ""}
          <p class="muted small">Precio estimado ${formatMoney(f.estimatedFee)} · ${escapeHtml([...(f.reasons ?? []), ...(f.notes ?? [])].join(" · "))}</p>
        </article>`;
    }
    case "director":
      return `
        <article class="ai-paper">
          <h2>Plan de mercado</h2>
          <p class="paper-lead">${escapeHtml(result.plan)}</p>
          <ul class="director-grid">${(result.fichajes ?? [])
            .map(
              (p) => `<li class="director-card">
                <div class="dc-head">${ratingBadge(p.overall)}<div class="dc-who"><strong>${escapeHtml(p.name)}</strong><span class="muted small">${escapeHtml(p.club)} · ${positionTags(p.positions)} · ${p.age} años${p.nationality ? ` · ${escapeHtml(p.nationality)}` : ""} · ${formatMoney(p.feasibility?.estimatedFee ?? p.value)}</span></div></div>
                ${p.aiReason ? `<p class="small dc-reason">${escapeHtml(p.aiReason)}</p>` : ""}
                <div class="dc-foot"><span class="verdict verdict-${escapeHtml(p.feasibility?.tone ?? "")}">${escapeHtml(p.feasibility?.verdict ?? "")}</span>${shortlistButton(p)}</div>
              </li>`,
            )
            .join("")}</ul>
          ${(result.fichajes ?? []).length ? `<div class="form-actions"><button type="button" class="btn btn-primary" data-director-more>+ Generar más</button><span class="muted small" data-director-more-msg aria-live="polite"></span></div>` : ""}
          ${result.ventas?.length ? `<h3>Salidas</h3>${list(result.ventas)}` : ""}
          ${result.note ? `<p class="muted small">${escapeHtml(result.note)}</p>` : ""}
        </article>`;
    case "prensa":
      return renderPress(result);
    case "junta":
      return `
        <article class="ai-paper">
          <div class="confidence"><span>Confianza de la junta</span><div class="meter"><span style="width:${Number(result.confianza) || 0}%"></span></div><strong>${result.confianza ?? "—"}%</strong></div>
          <p class="paper-lead">${escapeHtml(result.valoracion)}</p>
          <ul class="board-list">${(result.porObjetivo ?? [])
            .map((o) => `<li>${tag(o.estado ?? "")}<span class="board-text">${escapeHtml(o.objetivo ?? "")}</span></li>`)
            .join("")}</ul>
          ${result.exigencia ? `<p><strong>La junta exige:</strong> ${escapeHtml(result.exigencia)}</p>` : ""}
        </article>`;
    default:
      return aiWarn("El modelo no devolvió nada útil. Prueba otra vez.");
  }
}

export async function renderAiLab({ career }) {
  return renderSectionShell({
    career,
    title: "Despacho IA",
    description: "Ojeador, director deportivo e informe de fichaje con IA local (Ollama). Nada se ejecuta solo: elige una parte y pulsa «Ejecutar IA». La última generación de cada parte queda guardada en la partida. El Narrador, la Sala de prensa y el Presidente ahora te escriben en la Bandeja del despacho.",
    content: renderAiLabBody(),
  });
}

/**
 * Cuerpo del Despacho IA (estado, «Ejecutar todas», herramientas y resultado). Mercado lo monta
 * dentro de sus secciones Ojeador, Director deportivo e Informe de fichaje; bindAiLab lo enlaza.
 */
export function renderAiLabBody() {
  return `
      <div id="ai-status" class="ai-status"></div>
      <div class="ai-run-all">
        <button type="button" id="ai-run-all" class="btn btn-ghost" disabled>${icon("spark", "icon-inline")} Ejecutar todas</button>
        <span id="ai-run-all-progress" class="muted small">Lanza una detrás de otra todas las partes del Despacho y guarda cada resultado.</span>
      </div>
      <div id="ai-bg-banner" class="ai-bg-banner"></div>
      <div class="ai-layout">
        <nav class="ai-tools" aria-label="Herramientas de IA">
          ${TOOLS.map(
            (t, i) => `
            <button type="button" class="ai-tool${i === 0 ? " active" : ""}" data-tool="${t.id}">
              <strong>${escapeHtml(t.title)} <span class="ai-tool-flag" data-flag="${t.id}"></span></strong><span>${escapeHtml(t.role)}</span>
            </button>`,
          ).join("")}
        </nav>
        <section class="card ai-panel">
          <p id="ai-tool-text" class="muted"></p>
          <div id="ai-form"></div>
          <button type="button" id="ai-run" class="btn btn-primary" disabled>${icon("spark", "icon-inline")} Ejecutar IA</button>
          <div id="ai-result"></div>
        </section>
      </div>`;
}

// Partes que tienen su propia pantalla (no usan «Ejecutar IA» ni entran en «Ejecutar todas»).
const OWN_PANEL = new Set(["informe"]);

export function bindAiLab({ career, scope, params = {} }) {
  const statusRoot = document.getElementById("ai-status");
  const form = document.getElementById("ai-form");
  const text = document.getElementById("ai-tool-text");
  const run = document.getElementById("ai-run");
  const resultRoot = document.getElementById("ai-result");
  if (!assertCareerReady(career, statusRoot)) return;

  let tool = "ojeador";
  let lastScoutId = "";
  let ready = false;
  let budget = null;
  const results = {};

  fetchClubRealism(career.edition, career.team)
    .then((real) => {
      budget = { value: real.budget?.maxTransfer, wage: real.marketRules?.wageCap };
      if (tool === "director") prefillDirector();
    })
    .catch(() => {});

  // Filtros del Director: se guardan al cambiar para que «Ejecutar todas» los use aunque
  // estés en otra parte, y se restauran al volver.
  const director = { maxValue: null, maxWage: null, positions: [], positionMode: "or", nationality: "", minAge: null, maxAge: null, natPriority: false, natThreshold: "2", hideImprobable: true, excludeFree: false, useAi: true };
  let directorPos = null;
  let nationalityOptions = null;
  // El Director deportivo también funciona sin IA local (plan automático, al instante).
  const runEnabled = () => ready || tool === "director";
  const directorUsesAi = () => ready && director.useAi;
  // Los planes del Director se guardan y se muestran por separado: con IA y sin IA.
  const keyOf = (id) => (id === "director" && !directorUsesAi() ? "director_auto" : id);
  const syncRun = () => {
    run.disabled = !runEnabled();
    run.innerHTML = `${icon("spark", "icon-inline")} ${tool === "director" && !directorUsesAi() ? "Generar plan (sin IA)" : "Ejecutar IA"}`;
  };
  const syncDirectorAi = () => {
    const box = document.getElementById("ai-director-use-ai");
    const label = document.getElementById("ai-director-ai-label");
    if (box && label) {
      box.disabled = !ready;
      box.checked = ready && director.useAi;
      label.textContent = ready
        ? "Usar IA local (sin ella el plan sale al instante, con los datos de la partida)"
        : "IA local no disponible: el plan se calcula con los datos de la partida";
    }
    if (tool === "director" && resultRoot && !running.has("director")) resultRoot.innerHTML = results[keyOf("director")] ?? "";
    syncRun();
  };
  const readDirector = () => {
    const box = document.getElementById("ai-director-filters");
    if (!box) return director;
    const n = (id) => {
      const v = Number(document.getElementById(id)?.value);
      return Number.isFinite(v) && v > 0 ? v : null;
    };
    const pos = directorPos?.get() ?? { positions: [], mode: "or" };
    Object.assign(director, {
      maxValue: n("ai-max-value"),
      maxWage: n("ai-max-wage"),
      positions: pos.positions,
      positionMode: pos.mode,
      nationality: document.getElementById("ai-nationality")?.value ?? "",
      minAge: n("ai-min-age"),
      maxAge: n("ai-max-age"),
      natPriority: Boolean(document.getElementById("ai-nat-priority")?.checked),
      natThreshold: document.getElementById("ai-nat-threshold")?.value ?? "2",
      hideImprobable: Boolean(document.getElementById("ai-hide-improbable")?.checked),
      excludeFree: Boolean(document.getElementById("ai-exclude-free")?.checked),
      // Con la casilla desactivada (IA no disponible) se conserva la preferencia guardada.
      useAi: (() => {
        const box = document.getElementById("ai-director-use-ai");
        return box && !box.disabled ? box.checked : director.useAi;
      })(),
    });
    return director;
  };
  const directorPayload = () => {
    const d = readDirector();
    return {
      maxValue: d.maxValue ?? budget?.value ?? null,
      maxWage: d.maxWage ?? budget?.wage ?? null,
      position: d.positions.join(",") || null,
      positionMode: d.positionMode,
      nationality: d.nationality || null,
      minAge: d.minAge,
      maxAge: d.maxAge,
      natMin: d.natPriority ? Number(d.natThreshold) || 2 : 0,
      includeImprobable: !d.hideImprobable,
      excludeFree: d.excludeFree,
      useAi: d.useAi && ready,
    };
  };
  const fillNationalities = () => {
    const select = document.getElementById("ai-nationality");
    if (!select || !nationalityOptions) return;
    select.innerHTML = nationalityOptions;
    select.value = director.nationality;
  };
  const prefillDirector = () => {
    const box = document.getElementById("ai-director-filters");
    if (!box) return;
    const set = (id, v) => {
      const el = document.getElementById(id);
      if (el && v != null && v !== "") el.value = v;
    };
    set("ai-max-value", director.maxValue ?? budget?.value);
    set("ai-max-wage", director.maxWage ?? budget?.wage);
    set("ai-min-age", director.minAge);
    set("ai-max-age", director.maxAge);
    set("ai-nat-threshold", director.natThreshold);
    document.getElementById("ai-nat-priority").checked = director.natPriority;
    document.getElementById("ai-hide-improbable").checked = director.hideImprobable;
    document.getElementById("ai-exclude-free").checked = director.excludeFree;
    syncDirectorAi();
    if (!box.dataset.bound) {
      box.dataset.bound = "1";
      director.positions = [];
      directorPos = bindPositionFilter(box, "ai-director", readDirector);
      box.addEventListener("change", () => {
        readDirector();
        syncDirectorAi();
      });
    }
    fillNationalities();
    if (nationalityOptions == null) {
      // Primero las nacionalidades con representación en tu plantilla, como en el Mercado.
      fetchNationalities(career.edition, career.team)
        .then((items) => {
          const opt = (x) => `<option value="${escapeHtml(x.name)}">${escapeHtml(x.name)}${x.inSquad ? ` (${x.inSquad} en tu plantilla)` : ""}</option>`;
          const mine = items.filter((x) => x.inSquad);
          const rest = items.filter((x) => !x.inSquad);
          nationalityOptions = `<option value="">Todas</option>${mine.length ? `<optgroup label="En tu plantilla">${mine.map(opt).join("")}</optgroup>` : ""}<optgroup label="Resto">${rest.map(opt).join("")}</optgroup>`;
          if (scope.isActive()) fillNationalities();
        })
        .catch(() => {});
    }
  };

  const bindPlayerPicker = () => {
    const input = document.getElementById("ai-player-search");
    const out = document.getElementById("ai-player-results");
    const hidden = document.getElementById("ai-player-id");
    let timer = null;
    input?.addEventListener("input", () => {
      window.clearTimeout(timer);
      hidden.value = "";
      timer = window.setTimeout(async () => {
        const q = input.value.trim();
        if (q.length < 2) {
          out.innerHTML = "";
          return;
        }
        const players = await fetchPlayerSearch(career.edition, q, 8).catch(() => []);
        out.innerHTML = players
          .map(
            (p) => `<button type="button" class="pick" data-id="${escapeHtml(p.id)}" data-name="${escapeHtml(p.name)}">${ratingBadge(p.overall)} <span><strong>${escapeHtml(p.name)}</strong> <span class="muted small">${escapeHtml(p.club)} · ${positionTags(p.positions)}</span></span></button>`,
          )
          .join("");
      }, 200);
    });
    out?.addEventListener("click", (event) => {
      const btn = event.target.closest(".pick");
      if (!btn) return;
      hidden.value = btn.getAttribute("data-id");
      lastScoutId = hidden.value;
      input.value = btn.getAttribute("data-name");
      out.innerHTML = "";
    });
  };

  const selectTool = (id) => {
    tool = id;
    document.querySelectorAll(".ai-tool").forEach((b) => b.classList.toggle("active", b.getAttribute("data-tool") === id));
    text.textContent = TOOLS.find((t) => t.id === id)?.text ?? "";
    run.hidden = OWN_PANEL.has(id);
    syncRun();
    // El Informe fichaje necesita ancho: el menú de partes pasa a una fila encima.
    document.querySelector(".ai-layout")?.classList.toggle("is-wide", OWN_PANEL.has(id));
    if (id === "informe") {
      form.innerHTML = "";
      mountTransferReport(resultRoot, { career });
      return;
    }
    form.innerHTML = toolForm(id, career);
    resultRoot.innerHTML = running.has(id) ? `<div class="ai-thinking"><span class="spinner"></span> Pensando en local…</div>` : results[keyOf(id)] ?? "";
    if (id === "ojeador") bindPlayerPicker();
    if (id === "director") prefillDirector();
  };

  // Últimas generaciones guardadas en la partida. La IA no se ejecuta sola.
  const bgBanner = document.getElementById("ai-bg-banner");
  const fmtDate = (iso) => (iso ? new Date(iso).toLocaleString("es-ES", { dateStyle: "short", timeStyle: "short" }) : "");
  const applyBackground = (status) => {
    if (!scope.isActive() || !status) return;
    const labels = status.labels ?? {};
    const staleNames = (status.staleTools ?? []).filter((id) => !RETIRED_TOOLS.has(id)).map((id) => labels[id] ?? id);
    bgBanner.className = `ai-bg-banner ${staleNames.length ? "ai-bg-stale" : status.done?.length ? "ai-bg-ok" : "ai-bg-off"}`;
    bgBanner.innerHTML = `
      <span class="ai-bg-dot"></span>
      <span>${
        staleNames.length
          ? `<strong>Las generaciones no están actualizadas.</strong> Has cambiado datos de la partida desde la última ejecución de: ${escapeHtml(staleNames.join(", "))}. Puedes seguir viendo lo último que se generó; pulsa «Ejecutar IA» en cada parte para actualizarla.`
          : status.done?.length
            ? "Se muestra la última generación guardada de cada parte. Pulsa «Ejecutar IA» para crear otra."
            : "Todavía no has ejecutado la IA en esta partida. Elige una parte y pulsa «Ejecutar IA»."
      }</span>`;
    document.querySelectorAll("[data-flag]").forEach((flag) => {
      const meta = status.meta?.[flag.getAttribute("data-flag")];
      flag.className = `ai-tool-flag${meta ? (meta.stale ? " is-stale" : " is-ok") : ""}`;
      flag.title = meta ? (meta.stale ? "Generación desactualizada" : "Generación al día") : "Sin ejecutar";
    });
    let changed = false;
    for (const [id, result] of Object.entries(status.results ?? {})) {
      if (live.has(id) || RETIRED_TOOLS.has(id)) continue; // no tapar un error que el usuario acaba de ver
      const meta = status.meta?.[id] ?? {};
      const when = fmtDate(meta.generatedAt);
      const note = meta.stale
        ? `<p class="ai-stale-note">Generado${when ? ` el ${escapeHtml(when)}` : ""} con datos anteriores: no está actualizado.</p>`
        : when
          ? `<p class="ai-gen-note">Última ejecución: ${escapeHtml(when)}</p>`
          : "";
      const html = `${note}${renderResult(result)}`;
      if (results[id] !== html) {
        results[id] = html;
        changed = true;
      }
    }
    if (changed && resultRoot && !running.has(tool) && !OWN_PANEL.has(tool)) resultRoot.innerHTML = results[keyOf(tool)] ?? "";
  };
  const live = new Set();
  const running = new Set();
  const onBg = (event) => {
    if (!scope.isActive()) {
      window.removeEventListener("ai-background-status", onBg);
      return;
    }
    applyBackground(event.detail);
  };
  window.addEventListener("ai-background-status", onBg);

  document.querySelectorAll(".ai-tool").forEach((btn) => btn.addEventListener("click", () => selectTool(btn.getAttribute("data-tool"))));
  selectTool(TOOLS.some((t) => t.id === params.tool) ? params.tool : "ojeador");
  applyBackground(getAiBackground());
  refreshAiBackground();

  fetchGenAiStatus()
    .then((status) => {
      if (!scope.isActive()) return;
      ready = Boolean(status.available && status.modelReady);
      statusRoot.innerHTML = ready
        ? `<span class="dot dot-ok"></span> IA local lista · ${escapeHtml(status.model)}`
        : `<span class="dot dot-off"></span> ${escapeHtml(status.hint ?? "Ollama no está disponible.")} El resto de la app funciona sin IA.`;
      syncDirectorAi();
      if (runAllBtn) runAllBtn.disabled = !ready;
    })
    .catch(() => {
      statusRoot.innerHTML = `<span class="dot dot-off"></span> No se pudo comprobar el estado de la IA.`;
    });

  const num = (id) => {
    const v = Number(document.getElementById(id)?.value);
    return Number.isFinite(v) && v > 0 ? v : null;
  };

  // «Ejecutar todas»: una detrás de otra, en el orden del menú. Si una falla, sigue.
  const runAllBtn = document.getElementById("ai-run-all");
  const runAllProgress = document.getElementById("ai-run-all-progress");
  let runningAll = false;
  const payloadFor = (id) => {
    const payload = { edition: career.edition, team: career.team, profileId: career.profileId, scope: id };
    const onScreen = tool === id;
    if (id === "ojeador") {
      payload.playerId = (onScreen ? document.getElementById("ai-player-id")?.value : "") || lastScoutId || null;
      if (!payload.playerId) return null;
    }
    if (id === "director") Object.assign(payload, directorPayload());
    if ((id === "prensa" || id === "junta") && onScreen) payload.situation = document.getElementById("ai-situation")?.value.trim() || null;
    return payload;
  };
  runAllBtn?.addEventListener("click", async () => {
    if (!ready || runningAll) return;
    runningAll = true;
    runAllBtn.disabled = true;
    run.disabled = true;
    const order = TOOLS.map((t) => t.id).filter((id) => !OWN_PANEL.has(id));
    const failed = [];
    const skipped = [];
    let done = 0;
    for (const [index, id] of order.entries()) {
      const title = TOOLS.find((t) => t.id === id)?.title ?? id;
      const payload = payloadFor(id);
      if (!payload) {
        skipped.push(`${title} (elige antes un jugador)`);
        continue;
      }
      if (scope.isActive()) runAllProgress.textContent = `Ejecutando ${index + 1} de ${order.length}: ${title}…`;
      running.add(id);
      if (scope.isActive() && tool === id) resultRoot.innerHTML = `<div class="ai-thinking"><span class="spinner"></span> Pensando en local…</div>`;
      try {
        const result = await fetchGenAiEnhance(payload);
        live.delete(id);
        results[id === "director" && result.source === "auto" ? "director_auto" : id] = `<p class="ai-gen-note">Recién generado.</p>${renderResult(result)}`;
        done += 1;
      } catch (error) {
        live.add(id);
        results[keyOf(id)] = aiFailed(error?.message ?? "Error desconocido.");
        failed.push(title);
      } finally {
        running.delete(id);
      }
      if (scope.isActive() && tool === id && !OWN_PANEL.has(id)) resultRoot.innerHTML = results[keyOf(id)] ?? "";
      refreshAiBackground();
    }
    runningAll = false;
    if (!scope.isActive()) return;
    runAllBtn.disabled = !ready;
    syncRun();
    const parts = [`Terminado: ${done} de ${order.length} generadas.`];
    if (failed.length) parts.push(`Fallaron: ${failed.join(", ")}.`);
    if (skipped.length) parts.push(`Sin ejecutar: ${skipped.join(", ")}.`);
    runAllProgress.textContent = parts.join(" ");
    runAllProgress.classList.toggle("ai-run-all-warn", Boolean(failed.length || skipped.length));
  });

  // Director deportivo: meter jugadores en la preselección y pedir más.
  fetchShortlist(career)
    .then((r) => {
      shortlistIds = new Set((r.ids ?? (r.players ?? []).map((p) => p.id)).map(String));
      if (scope.isActive() && tool === "director" && resultRoot && results[keyOf("director")] && !running.has("director")) {
        resultRoot.innerHTML = results[keyOf("director")];
      }
    })
    .catch(() => {});
  const onShortlistChanged = (event) => {
    if (!scope.isActive()) {
      window.removeEventListener("shortlist-changed", onShortlistChanged);
      return;
    }
    const ids = event.detail?.ids ?? (event.detail?.players ?? []).map((p) => p.id);
    if (ids) shortlistIds = new Set(ids.map(String));
    resultRoot?.querySelectorAll("[data-director-short]").forEach((btn) => {
      const inList = shortlistIds.has(btn.getAttribute("data-director-short"));
      btn.textContent = inList ? "✓ En preselección" : "+ Preselección";
      btn.classList.toggle("btn-ghost", inList);
      btn.classList.toggle("btn-primary", !inList);
      btn.disabled = false;
    });
  };
  window.addEventListener("shortlist-changed", onShortlistChanged);
  resultRoot?.addEventListener("click", async (event) => {
    const add = event.target.closest("[data-director-short]");
    if (add) {
      const id = add.getAttribute("data-director-short");
      const remove = shortlistIds.has(id);
      add.disabled = true;
      try {
        await updateShortlist(career, remove ? "remove" : "add", id, remove ? null : { reason: add.getAttribute("data-reason") || null });
      } catch (error) {
        add.disabled = false;
        add.insertAdjacentHTML("afterend", `<span class="table-sub broken">${escapeHtml(error.message)}</span>`);
      }
      return;
    }
    const more = event.target.closest("[data-director-more]");
    if (!more || running.has("director") || runningAll) return;
    const msg = resultRoot.querySelector("[data-director-more-msg]");
    const shown = [...resultRoot.querySelectorAll("[data-director-short]")].map((b) => b.getAttribute("data-director-short"));
    const payload = { ...payloadFor("director"), excludeIds: shown };
    more.disabled = true;
    running.add("director");
    if (msg) msg.textContent = payload.useAi ? "Buscando más jugadores con la IA local…" : "Buscando más jugadores…";
    try {
      const result = await fetchGenAiEnhance(payload);
      const key = result.source === "auto" ? "director_auto" : "director";
      results[key] = renderResult(result);
      if (scope.isActive() && tool === "director") resultRoot.innerHTML = results[key];
      const added = Number(result.newCount) || 0;
      const note = resultRoot.querySelector("[data-director-more-msg]");
      if (note) note.textContent = added ? `Se han añadido ${added} jugadores más.` : "No hay más candidatos con estos filtros.";
    } catch (error) {
      more.disabled = false;
      if (msg) msg.textContent = /No hay candidatos/i.test(error?.message ?? "") ? "No quedan más candidatos con estos filtros: amplíalos para ver más." : (error?.message ?? "No se pudo generar más.");
    } finally {
      running.delete("director");
    }
  });

  run.addEventListener("click", async () => {
    if (!runEnabled() || runningAll || OWN_PANEL.has(tool)) return;
    const current = tool;
    const payload = { edition: career.edition, team: career.team, profileId: career.profileId, scope: current };
    if (current === "ojeador") {
      payload.playerId = document.getElementById("ai-player-id")?.value || null;
      if (!payload.playerId) {
        resultRoot.innerHTML = aiWarn("Elige un jugador de la lista primero.");
        return;
      }
    }
    if (current === "director") Object.assign(payload, directorPayload());
    if (current === "prensa" || current === "junta") payload.situation = document.getElementById("ai-situation")?.value.trim() || null;

    run.disabled = true;
    running.add(current);
    let shownKey = keyOf(current);
    resultRoot.innerHTML =
      current === "director" && !directorUsesAi()
        ? `<div class="ai-thinking"><span class="spinner"></span> Calculando el plan con los datos de la partida…</div>`
        : `<div class="ai-thinking"><span class="spinner"></span> Pensando en local… en CPU puede tardar 1-3 minutos. Puedes seguir usando otras secciones.</div>`;
    try {
      const result = await fetchGenAiEnhance(payload);
      live.delete(current);
      shownKey = current === "director" && result.source === "auto" ? "director_auto" : current;
      results[shownKey] = `<p class="ai-gen-note">Recién generado.</p>${renderResult(result)}`;
    } catch (error) {
      live.add(current);
      results[shownKey] = aiFailed(error?.message ?? "Error desconocido.");
    } finally {
      running.delete(current);
      syncRun();
    }
    if (scope.isActive() && tool === current) resultRoot.innerHTML = results[shownKey] ?? "";
    refreshAiBackground(); // actualiza fecha y avisos de desactualizado
  });
}
