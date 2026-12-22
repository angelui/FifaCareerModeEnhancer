import {
  fetchAiBackground,
  fetchTransferReports,
  fetchClubArchive,
  fetchClubNarrative,
  fetchClubRealism,
  fetchSigningSuggestions,
  fetchSquadEditor,
  fetchStory,
} from "../api.js";
import { loadCareerData } from "../career-data.js";
import { getNarrativeVariant } from "../career-prefs.js";
import { escapeHtml, icon, ratingBadge, stars, positionTags } from "../ui.js";
import { assertCareerReady } from "../ui/section-loader.js";
import { errorState } from "../ui/components.js";
import { renderBoardList, roleTag } from "./home.js";
import { formatMoney, renderSectionShell } from "./section-shell.js";

/*
 * Resumen: una vista con lo esencial de todas las secciones de la partida.
 * Usa los mismos datos (endpoints) que cada sección y que la hoja resumen .xlsx, así que
 * las cifras coinciden. La IA ya no tiene tarjeta aquí: vive en Mercado (Ojeador, Director
 * deportivo e Informe de fichaje).
 */

const CARDS = [
  { id: "inicio", title: "Inicio", icon: "home", goto: "home" },
  { id: "club", title: "Club", icon: "shield", goto: "club-context" },
  { id: "plantilla", title: "Plantilla", icon: "table", goto: "squad-info" },
  { id: "editor", title: "Editor de plantilla y ventana", icon: "edit", goto: "squad-editor" },
  { id: "diario", title: "Diario de fichajes", icon: "swap", goto: "squad-info" },
  { id: "mercado", title: "Mercado", icon: "users", goto: "roster-tools" },
  { id: "director", title: "Director deportivo", icon: "spark", goto: "roster-tools:ai-director" },
  { id: "informe", title: "Informes de fichaje", icon: "table", goto: "roster-tools:ai-informe" },
  { id: "junta", title: "Junta y rivales", icon: "target", goto: "objectives-matches" },
  { id: "reglas", title: "Reglas", icon: "scale", goto: "realism" },
  { id: "historias", title: "Historia de la carrera", icon: "book", goto: "journal" },
  { id: "archivo", title: "Archivo de clubes", icon: "archive", goto: "club-archive" },
];

const TX_LABELS = { signing: "Fichaje", loan_in: "Cedido (llega)", loan_out: "Cedido (sale)", exit: "Salida" };
const MOVE_LABELS = { signing: "Fichaje", free_in: "Libre", loan_in: "Cesión (llega)", sale: "Venta", release: "Rescisión", loan_out: "Cesión (sale)", retire: "Retirada", youth: "Sube de la cantera" };

const fmtDate = (iso) => (iso ? new Date(iso).toLocaleString("es-ES", { dateStyle: "short", timeStyle: "short" }) : "");
const text = (value, fallback = "—") => escapeHtml(value === null || value === undefined || value === "" ? fallback : String(value));
const fact = (label, value) => `<div class="sum-fact"><span>${escapeHtml(label)}</span><strong>${value}</strong></div>`;
const facts = (items) => `<div class="sum-facts">${items.join("")}</div>`;
const miniList = (items, empty = "Nada que mostrar.") =>
  items.length ? `<ul class="sum-list">${items.map((i) => `<li>${i}</li>`).join("")}</ul>` : `<p class="muted small">${escapeHtml(empty)}</p>`;
const failed = (message) => errorState(message || "No se pudo cargar.");

function cardShell({ id, title, icon: iconName, goto }) {
  return `
    <article class="card sum-card" id="sum-${id}">
      <header class="card-head">
        <h2>${icon(iconName, "icon-inline")} ${escapeHtml(title)}</h2>
        <button type="button" class="link-btn" data-goto="${escapeHtml(goto)}">Abrir</button>
      </header>
      <div class="sum-body"><div class="skeleton skeleton-block"></div></div>
    </article>`;
}

function paint(id, html) {
  const body = document.querySelector(`#sum-${id} .sum-body`);
  if (body) body.innerHTML = html;
}

/* Contenido del Resumen sin marco de sección: se usa dentro de la pestaña «Resumen» del Mapa del club. */
export function renderSummaryContent() {
  return `
    <p class="muted view-description">Lo esencial de todas las secciones de tu partida en una sola vista. Pulsa «Abrir» para ir al detalle.</p>
    <div class="sum-grid">${CARDS.map(cardShell).join("")}</div>`;
}

export async function renderSummary({ career }) {
  return renderSectionShell({
    career,
    title: "Resumen",
    description: "Lo esencial de todas las secciones de tu partida en una sola vista. Pulsa «Abrir» para ir al detalle.",
    content: renderSummaryContent(),
  });
}

/* ---------------------------------------------------------------- tarjetas */

function paintInicio(real) {
  const prestige = real.prestige ?? {};
  const league = real.league ?? {};
  const budget = real.budget ?? {};
  const rules = real.marketRules ?? {};
  const market = real.rules?.market ?? {};
  const rank = prestige.leagueRank ? `${prestige.leagueRank}º de ${prestige.leagueSize}` : "—";
  paint(
    "inicio",
    `<p class="muted small">Temporada ${text(real.season, "")} · ${text(league.short, "")} ${stars(league.stars)}</p>
    ${facts([
      fact("Prestigio", `${text(prestige.value)}/10 · ${text(prestige.label)}`),
      fact("Once ideal", `${ratingBadge(prestige.best11)} <small>${escapeHtml(rank)} en su liga</small>`),
      fact("Presupuesto de fichajes", formatMoney(budget.maxTransfer)),
      fact("Presupuesto usable restante", formatMoney(market.budgetLeft)),
      fact("Máx. por fichaje", formatMoney(rules.maxSingleFee)),
      fact("Tope salarial", `${formatMoney(rules.wageCap)} <small>/sem</small>`),
    ])}`,
  );
}

function paintClub(narrative) {
  const philosophy = narrative.philosophy ?? {};
  const profile = narrative.profile ?? {};
  const budget = narrative.budget ?? {};
  const nats = Object.entries(profile.nationalityCounts ?? {})
    .sort((a, b) => b[1] - a[1])
    .slice(0, 4)
    .map(([nat, n]) => `${nat} (${n})`)
    .join(", ");
  paint(
    "club",
    `<p><strong>${text(philosophy.title, "")}</strong> · ${text(philosophy.tierLabel, "")}</p>
    <p class="small">${text(philosophy.summary, "")}</p>
    ${facts([
      fact("Jugadores", text(profile.count)),
      fact("Edad media", text(profile.avgAge)),
      fact("Media / once / suplentes", `${text(profile.avgOverall)} / ${text(profile.best11Overall)} / ${text(profile.subsOverall)}`),
      fact("Potencial medio", text(profile.avgPotential)),
      fact("Valor de la plantilla", formatMoney(profile.totalSquadValue)),
      fact("Presupuesto estimado", formatMoney(budget.maxTransfer)),
    ])}
    <p class="muted small">Nacionalidades (${text(profile.nationalityCount)}): ${escapeHtml(nats || "—")}</p>`,
  );
}

function paintPlantilla(real) {
  const roles = real.roles ?? [];
  const counts = {};
  roles.forEach((r) => (counts[r.role] = (counts[r.role] ?? 0) + 1));
  const order = ["Crucial", "Importante", "Rotación", "Promesa", "Suplente", "Transferible"];
  const flagged = roles.filter((r) => r.flags?.length).slice(0, 5);
  paint(
    "plantilla",
    `<p class="sum-roles">${order
      .filter((role) => counts[role])
      .map((role) => `${roleTag(role)} <strong>${counts[role]}</strong>`)
      .join(" ")}</p>
    <h3 class="sum-sub">Avisos</h3>
    ${miniList(
      flagged.map(
        (r) => `${ratingBadge(r.overall)} <strong>${escapeHtml(r.name)}</strong> <span class="muted small">${positionTags(r.positions)} · ${r.age} años · ${escapeHtml(r.flags.join(" · "))}</span>`,
      ),
      "Ningún jugador con avisos.",
    )}`,
  );
}

function paintEditor(view) {
  const moves = view.movements ?? {};
  const arrivals = moves.arrivals ?? [];
  const departures = moves.departures ?? [];
  const rules = view.rules ?? {};
  const log = [...(view.log ?? [])].slice(-3).reverse();
  paint(
    "editor",
    `${facts([
      fact("Temporada", text(view.season)),
      fact("Presupuesto", `${formatMoney(view.budget?.maxTransfer)}${view.customBudget ? " <small>(fijado por ti)</small>" : ""}`),
      fact("Llegadas / salidas", `${arrivals.length} / ${departures.length}`),
      fact("Gastado / ingresado", `${formatMoney(moves.spent)} / ${formatMoney(moves.earned)}`),
      fact("Gasto neto", (() => {
        const net = (moves.spent ?? 0) - (moves.earned ?? 0);
        return net < 0 ? `−${formatMoney(-net)} <small>(ingresas más de lo que gastas)</small>` : net ? formatMoney(net) : "0 €";
      })()),
      fact("Reglas rotas", text(rules.violations?.length ?? 0)),
      fact("Recorte de la junta si fallas", rules.board?.cut != null ? `${Math.round(rules.board.cut * 100)}%` : "—"),
      view.marketReview
        ? fact(view.marketReview.label, view.marketReview.done ? `Hecha · ${escapeHtml(view.marketReview.advice)}` : `Pendiente (hacia el ${escapeHtml(view.marketReview.date)})`)
        : "",
    ])}
    <h3 class="sum-sub">Últimos movimientos</h3>
    ${miniList(
      // Los movimientos llegan del más reciente al más antiguo: se muestran los 4 últimos.
      (moves.recent ?? [...arrivals, ...departures])
        .slice(0, 4)
        .map((m) => `<strong>${escapeHtml(m.name)}</strong> <span class="muted small">${escapeHtml(MOVE_LABELS[m.kind] ?? m.kind ?? "")}${m.fee ? ` · ${formatMoney(m.fee)}` : ""}</span>`),
      "Sin movimientos esta temporada.",
    )}
    ${log.length ? `<p class="muted small">Último cambio: ${escapeHtml(log[0].text)}${log[0].at ? ` (${escapeHtml(fmtDate(log[0].at))})` : ""}</p>` : ""}`,
  );
}

function paintDiario(careerData) {
  const season = careerData.season ?? 1;
  const all = careerData.transactions ?? [];
  const current = all.filter((tx) => (tx.season ?? season) === season);
  paint(
    "diario",
    `${facts([fact("Movimientos esta temporada", text(current.length)), fact("Total en la partida", text(all.length))])}
    ${miniList(
      current
        .slice(-5)
        .reverse()
        .map(
          (tx) =>
            `<strong>${escapeHtml(tx.playerName)}</strong> <span class="muted small">${escapeHtml(TX_LABELS[tx.type] ?? tx.type ?? "")}${tx.details ? ` · ${escapeHtml(tx.details)}` : ""}${tx.fee && tx.fee !== "—" ? ` · ${escapeHtml(tx.fee)}` : ""}</span>`,
        ),
      "Aún no hay movimientos apuntados.",
    )}`,
  );
}

function paintMercado(payload, real) {
  const counts = payload.counts ?? {};
  const market = real?.rules?.market ?? {};
  const allowed = market.allowedVerdicts ?? ["Viable", "Difícil"];
  const seen = new Set();
  const pool = [...(payload.exPlayers ?? []), ...(payload.futurePlayers ?? []), ...(payload.otherPlayers ?? [])].filter(
    (p) => !seen.has(p.id) && seen.add(p.id) && allowed.includes(p.feasibility?.verdict),
  );
  const top = pool.sort((a, b) => (Number(b.overall) || 0) - (Number(a.overall) || 0)).slice(0, 5);
  paint(
    "mercado",
    `${facts([
      fact("Exjugadores", text(counts.exPlayers ?? 0)),
      fact("Fichajes futuros", text(counts.futurePlayers ?? 0)),
      fact("De mercado", text(counts.otherPlayers ?? 0)),
      fact("Viabilidades permitidas", escapeHtml(allowed.join(", "))),
    ])}
    <h3 class="sum-sub">Mejores opciones que permiten tus reglas</h3>
    ${miniList(
      top.map(
        (p) =>
          `${ratingBadge(p.overall)} <strong>${escapeHtml(p.name)}</strong> <span class="muted small">${escapeHtml(p.nationality || "—")} · ${escapeHtml(p.isFreeAgent ? "Agente libre" : p.club)} · ${positionTags(p.positions)} · ${p.age} años · ${formatMoney(p.feasibility?.estimatedFee ?? p.value)}</span> <span class="verdict verdict-${escapeHtml(p.feasibility?.tone ?? "")}">${escapeHtml(p.feasibility?.verdict ?? "")}</span>`,
      ),
      "Nadie encaja ahora mismo con tu presupuesto y tus reglas.",
    )}`,
  );
}

function paintJunta(real, careerData) {
  const table = real.leagueTable ?? [];
  const pos = table.findIndex((row) => row.club === real.club);
  const around = pos >= 0 ? table.slice(Math.max(0, pos - 2), pos + 3) : table.slice(0, 5);
  const season = careerData?.season ?? 1;
  const own = (careerData?.objectives ?? []).filter((o) => (o.season ?? season) === season);
  const done = own.filter((o) => o.done).length;
  paint(
    "junta",
    `${renderBoardList(real.boardObjectives ?? [], { compact: true })}
    ${own.length ? `<p class="muted small">Objetivos apuntados en la partida: ${done} de ${own.length} cumplidos.</p>` : ""}
    <h3 class="sum-sub">Tu zona de la tabla prevista (media del once)</h3>
    ${miniList(
      around.map((row) => {
        const n = table.indexOf(row) + 1;
        const mine = row.club === real.club;
        return `${mine ? "<strong>" : ""}${n}º ${escapeHtml(row.club)}${mine ? "</strong>" : ""} <span class="muted small">${text(row.best11)}</span>`;
      }),
      "Sin tabla de liga.",
    )}`,
  );
}

function paintReglas(real) {
  const block = real.rules ?? {};
  const rules = (block.rules ?? []).filter((r) => r.active);
  const states = { ok: 0, warn: 0, bad: 0, manual: 0 };
  rules.forEach((r) => (states[r.status?.state] = (states[r.status?.state] ?? 0) + 1));
  const problems = [...(block.violations ?? []).map((v) => ({ ...v, tone: "bad" })), ...(block.warnings ?? []).map((v) => ({ ...v, tone: "warn" }))];
  const levelLabel = block.levelLabels?.[block.settings?.global] ?? block.settings?.global ?? "—";
  paint(
    "reglas",
    `${facts([
      fact("Dificultad", `${escapeHtml(levelLabel)}${block.modeLabel ? ` <small>(${escapeHtml(block.modeLabel)})</small>` : ""}`),
      fact("Historia de carrera", text(block.story?.title, "Ninguna")),
      fact("Reglas activas", text(block.activeCount ?? rules.length)),
      fact("Cumples / avisos / rotas", `${states.ok ?? 0} / ${states.warn ?? 0} / ${states.bad ?? 0}`),
    ])}
    ${block.story?.tagline ? `<p class="muted small">${escapeHtml(block.story.tagline)}</p>` : ""}
    ${
      problems.length
        ? `<h3 class="sum-sub">Atención</h3>${miniList(
            problems.map((p) => `<span class="sum-dot sum-dot-${p.tone}"></span><strong>${escapeHtml(p.title)}</strong> <span class="muted small">${escapeHtml(p.text)}</span>`),
          )}`
        : `<p class="small">Cumples todas las reglas activas.</p>`
    }`,
  );
}

function paintHistorias(story) {
  // Historia de la carrera: arcos vivos (sale de la Bandeja y de tu partida) y último capítulo.
  const arcs = story.arcs ?? [];
  const chapter = (story.chapters ?? []).find((c) => !c.current);
  paint(
    "historias",
    `<h3 class="sum-sub">Arcos de tu carrera</h3>
    ${miniList(arcs.slice(0, 6).map((a) => `<strong>${escapeHtml(a.title)}</strong> <span class="muted small">${escapeHtml(a.statusLabel)} · ${escapeHtml(a.progressLabel)}</span>`), "Aún no hay arcos: responde mensajes en la Bandeja y apunta sucesos.")}
    <h3 class="sum-sub">Último capítulo</h3>
    ${miniList(chapter ? [`<strong>${escapeHtml(chapter.label)}</strong> <span class="muted small">${escapeHtml(chapter.summary ?? "")}</span>`] : [], "Todavía no hay ningún cierre.")}`,
  );
}

function paintArchivo(archive) {
  const timeline = archive.timeline ?? [];
  const rows = timeline
    .map((entry) => {
      const s = entry.summary ?? {};
      if (!s.count) return `<tr><td>FIFA ${entry.edition}</td><td colspan="3" class="muted">No está</td></tr>`;
      return `<tr><td>FIFA ${entry.edition}</td><td>${s.count}</td><td>${text(s.avgOverall)}</td><td>${text(s.best11Overall)}</td></tr>`;
    })
    .join("");
  paint(
    "archivo",
    `<p class="small">Aparece en ${text(archive.presentInEditions)} de ${text(archive.totalEditions)} ediciones.</p>
    <div class="table-wrap"><table class="data-table sum-table">
      <thead><tr><th>Edición</th><th>Jugadores</th><th>Media</th><th>Once</th></tr></thead>
      <tbody>${rows}</tbody>
    </table></div>`,
  );
}

/* ---------------------------------------------------------------- IA */

function aiDigest(tool, r) {
  switch (tool) {
    case "temporada":
      return `<p><strong>${text(r.titular, "")}</strong></p><p class="small sum-clamp">${text(r.apertura, "")}</p>${
        r.claves?.length ? miniList(r.claves.slice(0, 3).map((c) => escapeHtml(c))) : ""
      }`;
    case "ojeador": {
      const p = r.player ?? {};
      const f = r.feasibility ?? {};
      return `<p>${ratingBadge(p.overall)} <strong>${text(p.name, "")}</strong> <span class="muted small">${text(p.club, "")} · ${positionTags(p.positions, { empty: "" })}</span> <span class="verdict verdict-${escapeHtml(f.tone ?? "")}">${text(f.verdict, "")}</span></p>
        <p class="small"><strong>${text(r.veredicto, "")}.</strong> ${text(r.resumen, "")}</p>`;
    }
    case "director":
      return `<p class="small sum-clamp">${text(r.plan, "")}</p>${miniList(
        (r.fichajes ?? []).slice(0, 5).map((p) => `<strong>${escapeHtml(p.name)}</strong> <span class="muted small">${escapeHtml(p.club ?? "")} · ${positionTags(p.positions)} · ${formatMoney(p.feasibility?.estimatedFee ?? p.value)}</span>`),
      )}`;
    case "prensa":
      return miniList((r.titulares ?? []).slice(0, 4).map((t) => escapeHtml(t)));
    case "junta":
      return `<p>Confianza de la junta: <strong>${text(r.confianza)}%</strong></p><p class="small">${text(r.valoracion, "")}</p>${
        r.exigencia ? `<p class="small"><strong>Exige:</strong> ${escapeHtml(r.exigencia)}</p>` : ""
      }`;
    default:
      return "";
  }
}


/* Director deportivo e Informes de fichaje: viven en Mercado, pero su última generación se resume aquí con su fecha. */
function paintDirector(status) {
  const result = status?.results?.director;
  if (!result) {
    paint("director", `<p class="muted small">Todavía no has ejecutado el Director deportivo en esta partida. Puedes hacerlo en Mercado.</p>`);
    return;
  }
  const info = status.meta?.director ?? {};
  const when = fmtDate(info.generatedAt);
  paint(
    "director",
    `<p class="${info.stale ? "ai-stale-note" : "ai-gen-note"}">${info.stale ? "Desactualizado: has cambiado datos desde que se generó" : "Al día"}${when ? ` · Última actualización: ${escapeHtml(when)}` : ""}</p>
    ${aiDigest("director", result)}`,
  );
}

function paintInformes(payload) {
  const reports = [...(payload?.reports ?? [])].sort((a, b) => String(b.updatedAt ?? "").localeCompare(String(a.updatedAt ?? "")));
  if (!reports.length) {
    paint("informe", `<p class="muted small">Todavía no has creado ningún informe de fichaje. Puedes crearlos en Mercado.</p>`);
    return;
  }
  const last = fmtDate(reports[0].updatedAt);
  paint(
    "informe",
    `<p class="ai-gen-note">${reports.length} ${reports.length === 1 ? "informe" : "informes"}${last ? ` · Última actualización: ${escapeHtml(last)}` : ""}</p>
    ${miniList(
      reports.slice(0, 4).map((r) => {
        const n = (r.players ?? []).length;
        const when = fmtDate(r.updatedAt);
        return `<strong>${escapeHtml(r.title ?? "Informe")}</strong> <span class="muted small">${n} ${n === 1 ? "jugador" : "jugadores"}${when ? ` · ${escapeHtml(when)}` : ""}</span> <span class="${r.stale ? "ai-stale-note" : "ai-gen-note"}">${r.stale ? "Desactualizado" : "Al día"}</span>`;
      }),
    )}`,
  );
}

/* ---------------------------------------------------------------- bind */

export function bindSummary({ career, scope }) {
  const root = document.querySelector(".sum-grid");
  if (!assertCareerReady(career, root)) return;

  // El contenedor de la vista se sustituye al navegar, así que el listener no se acumula.
  root.closest(".view")?.addEventListener("click", (event) => {
    const btn = event.target.closest("[data-goto]");
    if (!btn || !scope.isActive()) return;
    const [target, pane] = btn.getAttribute("data-goto").split(":");
    window.location.hash = target === "home" ? "/home" : `/section?id=${encodeURIComponent(target)}${pane ? `&pane=${encodeURIComponent(pane)}` : ""}`;
  });

  const guard = (fn) => (value) => scope.isActive() && fn(value);
  const fail = (ids) => (error) => scope.isActive() && ids.forEach((id) => paint(id, failed(error?.message)));

  const realP = fetchClubRealism(career.edition, career.team);
  const careerDataP = loadCareerData(career).catch(() => ({ transactions: [], objectives: [], season: 1 }));

  realP
    .then(
      guard((real) => {
        paintInicio(real);
        paintPlantilla(real);
        paintReglas(real);
      }),
    )
    .catch(fail(["inicio", "plantilla", "reglas"]));

  Promise.all([realP, careerDataP])
    .then(guard(([real, careerData]) => paintJunta(real, careerData)))
    .catch(fail(["junta"]));

  careerDataP.then(guard(paintDiario));

  fetchClubNarrative(career.edition, career.team, getNarrativeVariant(career))
    .then(
      guard((narrative) => {
        paintClub(narrative);
      }),
    )
    .catch(fail(["club"]));

  fetchStory(career).then(guard(paintHistorias)).catch(fail(["historias"]));

  fetchSquadEditor(career.edition, career.team, career.profileId).then(guard(paintEditor)).catch(fail(["editor"]));

  fetchClubArchive(career.team).then(guard(paintArchivo)).catch(fail(["archivo"]));

  // Mercado: mismo presupuesto y tope salarial que usa la sección Mercado al abrirse.
  realP
    .catch(() => null)
    .then((real) =>
      fetchSigningSuggestions(
        career.edition,
        career.team,
        real?.budget?.maxTransfer ?? null,
        real?.marketRules?.wageCap ?? real?.budget?.maxWage ?? null,
        60,
        null,
      ).then(guard((payload) => paintMercado(payload, real))),
    )
    .catch(fail(["mercado"]));

  // Director deportivo e Informes de fichaje: lo último generado y cuándo.
  fetchAiBackground(career)
    .then(guard(paintDirector))
    .catch(fail(["director"]));
  fetchTransferReports(career)
    .then(guard(paintInformes))
    .catch(fail(["informe"]));
}
