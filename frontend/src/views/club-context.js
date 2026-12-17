import { fetchClubNarrative, fetchClubRealism, fetchGameContext, fetchSeasonReview, fetchFixtureHints } from "../api.js";
import { getNarrativeVariant } from "../career-prefs.js";
import { escapeHtml, positionTags, ratingBadge } from "../ui.js";
import { emptyState, notice, panel, tag } from "../ui/components.js";
import { playerLink } from "../ui/player-detail.js";
import { renderBoardList } from "./home.js";
import { assertCareerReady, runSectionLoader } from "../ui/section-loader.js";
import { bindSectionNav } from "../ui/section-nav.js";
import { formatMoney, renderSectionShell } from "./section-shell.js";

function renderTags(tags = []) {
  if (!tags.length) return "";
  return `<div class="tag-row">${tags.map((t) => tag(t, "accent")).join("")}</div>`;
}

function renderProfileStats(profile) {
  return `
    <div class="stat-grid">
      <div><span class="stat-label">Jugadores</span><span class="stat-value">${profile.count}</span></div>
      <div><span class="stat-label">Edad media</span><span class="stat-value">${profile.avgAge ?? "—"}</span></div>
      <div><span class="stat-label">Media</span><span class="stat-value">${profile.avgOverall ?? "—"}</span></div>
      <div><span class="stat-label">Sub-23</span><span class="stat-value">${profile.youngUnder23Count ?? profile.youthCount ?? "—"}</span></div>
      <div><span class="stat-label">Mayores de 32</span><span class="stat-value">${profile.seniorOver32Count ?? profile.veteranCount ?? "—"}</span></div>
      <div><span class="stat-label">Estrellas (85+)</span><span class="stat-value">${profile.starCount}</span></div>
      <div><span class="stat-label">Promesas</span><span class="stat-value">${profile.prospectCount}</span></div>
    </div>
  `;
}

function renderPhilosophy(philosophy) {
  const pillars = (philosophy.pillars ?? [])
    .map((pillar) => `<li>${escapeHtml(pillar)}</li>`)
    .join("");

  return panel({
    title: philosophy.title ?? "Identidad del club",
    sub: "Filosofía del club",
    tone: "accent",
    body: `
      ${renderTags(philosophy.tags)}
      <p class="narrative-body">${escapeHtml(philosophy.summary ?? "")}</p>
      ${pillars ? `<ul class="narrative-list">${pillars}</ul>` : ""}`,
  });
}

function renderBudget(budget) {
  return panel({
    title: "Límites de presupuesto",
    sub: "Lo que el club puede gastar en el mercado",
    body: `
      <div class="stat-grid stat-grid-compact">
        <div><span class="stat-label">Máx. traspaso</span><span class="stat-value">${formatMoney(budget.maxTransfer)}</span></div>
        <div><span class="stat-label">Máx. sueldo semanal</span><span class="stat-value">${formatMoney(budget.maxWage)}</span></div>
      </div>
      <p class="narrative-body">${escapeHtml(budget.rationale ?? "")}</p>`,
  });
}

function renderEraTimeline(eras, activeEdition) {
  const cards = eras
    .map((era) => {
      const activeClass = Number(era.edition) === Number(activeEdition) ? " era-card-active" : "";
      const delta =
        era.deltaOverall == null
          ? ""
          : tag(`${era.deltaOverall > 0 ? "+" : ""}${era.deltaOverall} MED`, era.deltaOverall > 0 ? "ok" : era.deltaOverall < 0 ? "bad" : "");

      return `
        <article class="era-card${activeClass}">
          <div class="era-card-head">
            <div class="era-card-title">
              <strong>FIFA ${era.edition}</strong>
              <span class="era-league">${escapeHtml(era.league ?? "Liga desconocida")}</span>
            </div>
            ${delta}
          </div>
          <h4>${escapeHtml(era.headline ?? "")}</h4>
          <p class="narrative-body">${escapeHtml(era.narrative ?? "")}</p>
        </article>
      `;
    })
    .join("");

  return `<section class="era-grid">${cards}</section>`;
}


// ---------------------------------------------------------------------------------------
// Datos de la partida (historia, palmarés, plantilla, finanzas). Todo es opcional: una partida
// nueva, sin cierres apuntados, también se ve bien y explica qué falta.
// ---------------------------------------------------------------------------------------

const kpi = (label, value, sub = "", cls = "") =>
  `<div class="kpi ${cls}"><span class="kpi-label">${escapeHtml(label)}</span><span class="kpi-value">${value}</span><span class="kpi-sub">${escapeHtml(sub)}</span></div>`;

const ordinal = (n) => (n ? `${n}º` : "—");
const startYear = (label) => Number(String(label ?? "").slice(0, 4)) || 0;
const settled = (r) => (r.status === "fulfilled" ? r.value : null);

/** Une los cierres de temporada (resúmenes) con lo apuntado en el Editor, una fila por temporada. */
function buildSeasons(ctx, reviews) {
  const rows = new Map();
  const get = (season) => {
    if (!season) return null;
    if (!rows.has(season)) rows.set(season, { season, cups: [], titles: [] });
    return rows.get(season);
  };
  for (const m of ctx?.standings?.moments ?? []) {
    if (m.moment !== "end") continue;
    const r = get(m.season);
    if (r) Object.assign(r, { position: m.position, teams: m.teams });
  }
  for (const c of ctx?.cupHistory ?? []) {
    if (c.moment !== "end") continue;
    const r = get(c.season);
    if (!r) continue;
    r.league = r.league ?? c.league;
    r.position = r.position ?? c.position;
    r.teams = r.teams ?? c.teams;
    r.cups = c.cups ?? [];
  }
  for (const rv of reviews) {
    const r = get(rv.closedSeason);
    if (!r) continue;
    const st = rv.standings ?? {};
    r.review = rv;
    r.league = rv.league ?? r.league;
    r.position = st.position ?? r.position;
    r.teams = st.teams ?? r.teams;
    r.predicted = st.predicted ?? null;
    if (rv.cups?.length) r.cups = rv.cups;
    r.boardMet = rv.boardMet;
    r.scorer = rv.stats?.scorers?.[0] ?? null;
    r.continental = rv.celebration?.continental ?? null;
  }
  for (const r of rows.values()) {
    if (r.position === 1) r.titles.push({ name: r.league || "Liga", kind: "league" });
    for (const c of r.cups) if (c.result === "Campeón") r.titles.push({ name: c.name, kind: "cup" });
  }
  return [...rows.values()].sort((a, b) => startYear(a.season) - startYear(b.season));
}

function renderHero(career, real, ctx, seasons) {
  const prestige = real?.prestige ?? ctx?.game?.prestige ?? {};
  const league = ctx?.game?.league ?? real?.league?.official ?? real?.league?.name ?? "";
  const st = ctx?.standings ?? {};
  const titles = seasons.reduce((n, s) => n + s.titles.length, 0);
  const best = seasons.map((s) => s.position).filter(Boolean).sort((a, b) => a - b)[0];
  const budget = real?.budget ?? {};
  const wb = ctx?.wageBill ?? {};
  const club = [
    league ? tag(league, "info") : "",
    prestige.label ? tag(`Prestigio: ${prestige.label}`, "accent") : "",
    prestige.leagueRank ? tag(`${prestige.leagueRank}º de ${prestige.leagueSize} en la liga por once ideal`) : "",
    ctx?.game?.windowLabel ? tag(ctx.game.windowLabel, "ok") : "",
  ].join("");
  const kpis = [
    kpi("Temporada", escapeHtml(ctx?.game?.season ?? real?.season ?? "—"), ctx?.game?.careerSeason ? `Temporada ${ctx.game.careerSeason} de tu carrera` : `FIFA ${career.edition}`),
    kpi("Prestigio", prestige.value != null ? `${Number(prestige.value).toFixed(1).replace(".", ",")}<small>/10</small>` : "—", prestige.leagueStars ? `liga de ${prestige.leagueStars} ★` : "según el once ideal"),
    kpi("Posición", st.current?.position ? `${st.current.position}º<small>/${st.current.teams ?? "?"}</small>` : st.predictedPosition ? `${st.predictedPosition}º` : "—", st.current ? `${st.current.momentLabel} ${st.current.season}` : "prevista por la media del once"),
    kpi("Títulos", String(titles), seasons.length ? `${seasons.length} temporada(s) en el historial` : "Aún sin temporadas cerradas"),
    kpi("Mejor puesto", best ? ordinal(best) : "—", "en liga, de tu historial"),
    kpi("Presupuesto", formatMoney(budget.maxTransfer), `sueldos hasta ${formatMoney(budget.maxWage)}/sem.`),
    kpi("Masa salarial", wb.total ? formatMoney(wb.total) : "—", (wb.limits ?? []).length
      ? (wb.limits).map((l) => `${l.kind === "rule" ? "Regla" : l.kind === "board" ? "Junta" : "Tope"} ${formatMoney(l.limit)}`).join(" · ")
      : wb.limit ? `tope ${formatMoney(wb.limit)}` : "por semana"),
    kpi("Plantilla", String(ctx?.game?.squadSize ?? "—"), prestige.best11 ? `once ideal ${prestige.best11}` : "jugadores"),
  ].join("");
  return {
    hero: `
    <section class="club-hero">
      <div class="club-hero-main">
        <p class="eyebrow">${escapeHtml(career.team)}</p>
        <div class="tag-row">${club}</div>
      </div>
    </section>`,
    kpis: `<section class="kpi-row">${kpis}</section>`,
  };
}

function renderLastSeason(seasons) {
  const last = [...seasons].reverse().find((s) => s.review);
  if (!last) {
    return panel({
      title: "Última temporada cerrada",
      body: emptyState("Todavía no has cerrado ninguna temporada. Al pasar de temporada desde el Editor, aquí aparecerá su resumen."),
    });
  }
  const rv = last.review;
  const bits = [
    last.position ? `Terminaste ${ordinal(last.position)}${last.teams ? ` de ${last.teams}` : ""} en ${escapeHtml(last.league ?? "liga")}${last.predicted ? ` (previsto ${ordinal(last.predicted)})` : ""}.` : "",
    last.cups.length ? `Copas: ${last.cups.map((c) => `${escapeHtml(c.name)} (${escapeHtml(c.result)})`).join(", ")}.` : "",
    last.scorer ? `Máximo goleador: ${escapeHtml(last.scorer.name)} (${last.scorer.count}).` : "",
    last.boardMet === true ? "La junta quedó satisfecha." : last.boardMet === false ? "La junta no quedó satisfecha." : "",
  ].filter(Boolean);
  const lines = (rv.bridge ?? []).map((t) => `<p class="narrative-body">${escapeHtml(t)}</p>`).join("");
  return panel({
    title: `Última temporada cerrada · ${last.season}`,
    sub: "Lo que recuerda el club de su último cierre",
    tone: last.titles.length ? "ok" : "",
    body: `${last.titles.length ? `<div class="tag-row">${last.titles.map((t) => tag(`Campeón: ${t.name}`, "ok")).join("")}</div>` : ""}
      <p class="narrative-body">${bits.join(" ")}</p>${lines}`,
  });
}

function renderRivals(hints) {
  const rivals = (hints ?? []).filter((h) => h.isRivalry).slice(0, 5);
  if (!rivals.length) return "";
  return panel({
    title: "Rivales",
    sub: "Los que más pican en tu zona",
    body: `<ul class="club-list">${rivals
      .map((r) => `<li><strong>${escapeHtml(r.club)}</strong><span class="table-sub">${r.distanceKm != null ? `${r.distanceKm} km` : ""}${r.best11Overall ? ` · once ${r.best11Overall}` : ""}</span></li>`)
      .join("")}</ul>`,
  });
}

function renderHistory(seasons, ctx) {
  const titles = seasons.flatMap((s) => s.titles.map((t) => ({ ...t, season: s.season })));
  const byName = new Map();
  for (const t of titles) {
    const e = byName.get(t.name) ?? { name: t.name, kind: t.kind, seasons: [] };
    e.seasons.push(t.season);
    byName.set(t.name, e);
  }
  const trophies = byName.size
    ? `<div class="club-trophies">${[...byName.values()]
        .sort((a, b) => b.seasons.length - a.seasons.length)
        .map((t) => `<article class="club-trophy"><span class="club-trophy-count">${t.seasons.length}</span><strong>${escapeHtml(t.name)}</strong><span class="table-sub">${t.seasons.map(escapeHtml).join(" · ")}</span></article>`)
        .join("")}</div>`
    : emptyState("La vitrina está vacía. Cada liga o copa ganada que apuntes al cerrar la temporada se guarda aquí.");

  const table = seasons.length
    ? `<div class="table-wrap"><table class="data-table"><thead><tr><th>Temporada</th><th>Liga</th><th>Puesto</th><th>Previsto</th><th>Copas</th><th>Junta</th><th>Máx. goleador</th></tr></thead><tbody>${[...seasons]
        .reverse()
        .map(
          (s) => `<tr class="${s.titles.length ? "row-highlight" : ""}"><td><strong>${escapeHtml(s.season)}</strong>${s.continental ? `<span class="table-sub">${escapeHtml(typeof s.continental === "string" ? s.continental : s.continental.label ?? s.continental.name ?? "Plaza continental")}</span>` : ""}</td><td>${escapeHtml(s.league ?? "—")}</td><td>${s.position ? `${s.position}º${s.teams ? `<span class="table-sub">de ${s.teams}</span>` : ""}` : "—"}</td><td>${ordinal(s.predicted)}</td><td>${s.cups.length ? s.cups.map((c) => `${escapeHtml(c.name)}: ${escapeHtml(c.result)}`).join("<br>") : "—"}</td><td>${s.boardMet === true ? tag("Cumplida", "ok") : s.boardMet === false ? tag("No cumplida", "bad") : "—"}</td><td>${s.scorer ? `${escapeHtml(s.scorer.name)} <span class="table-sub">${s.scorer.count} goles</span>` : "—"}</td></tr>`,
        )
        .join("")}</tbody></table></div>`
    : emptyState("Sin historial todavía. Apunta el cierre de cada temporada en el Editor (Temporada y ventanas) y se irá rellenando solo.");

  return [
    panel({ title: "Palmarés", sub: "Ligas y copas ganadas con tu club", tone: titles.length ? "accent" : "", body: trophies }),
    panel({ title: "Temporada a temporada", sub: "Posición, copas, junta y goleadores de cada cierre", body: table }),
  ].join("");
}

function renderSquadPane(ctx) {
  const squad = ctx?.squad ?? [];
  if (!squad.length) return panel({ title: "Plantilla y leyendas", body: emptyState("No se pudo leer la plantilla de la partida.") });
  const row = (p, extra = "") =>
    `<tr><td>${playerLink(p)}<span class="table-sub">${positionTags(p.positions)} · ${escapeHtml(String(p.age ?? "—"))} años</span></td><td>${ratingBadge(p.overall)}</td><td>${ratingBadge(p.potential)}</td><td>${extra}</td></tr>`;
  const head = (last) => `<thead><tr><th>Jugador</th><th>Media</th><th>Pot.</th><th>${last}</th></tr></thead>`;
  const top = [...squad].sort((a, b) => b.overall - a.overall).slice(0, 6);
  const young = squad.filter((p) => Number(p.age) <= 21).sort((a, b) => b.potential - a.potential).slice(0, 6);
  const academy = squad.filter((p) => p.fromAcademy);
  const endYear = startYear(ctx?.game?.season) + 1;
  const expiring = squad.filter((p) => !p.onLoan && Number(p.contract) && Number(p.contract) <= endYear).sort((a, b) => b.overall - a.overall).slice(0, 6);
  const career = ctx?.stats?.career ?? null;
  const latest = ctx?.stats?.latest ?? null;
  const labels = ctx?.stats?.labels ?? { scorers: "Goleadores", appearances: "Más partidos", assists: "Asistentes" };
  const tops = (career ?? latest);
  const topCards = tops
    ? Object.keys(labels)
        .filter((k) => (tops[k] ?? []).length)
        .map((k) => `<article class="club-top"><h4>${escapeHtml(labels[k])}</h4><ol>${tops[k].slice(0, 5).map((r) => `<li><span>${escapeHtml(r.name)}</span><strong>${r.count}</strong></li>`).join("")}</ol></article>`)
        .join("")
    : "";
  const roles = squad.reduce((m, p) => ((m[p.role ?? "Sin rol"] = (m[p.role ?? "Sin rol"] ?? 0) + 1), m), {});
  return [
    panel({
      title: "Estrellas del club",
      sub: "Los seis con más media",
      body: `<div class="table-wrap"><table class="data-table">${head("Rol")}<tbody>${top.map((p) => row(p, escapeHtml(p.role ?? "—"))).join("")}</tbody></table></div>`,
    }),
    panel({
      title: "Promesas",
      sub: "Hasta 21 años, por potencial",
      body: young.length ? `<div class="table-wrap"><table class="data-table">${head("Origen")}<tbody>${young.map((p) => row(p, p.fromAcademy ? tag("Cantera", "ok") : escapeHtml(p.joinedFrom ?? "—"))).join("")}</tbody></table></div>` : emptyState("No hay jugadores de 21 años o menos."),
    }),
    panel({
      title: "Salidos de la cantera",
      body: academy.length ? `<div class="table-wrap"><table class="data-table">${head("Rol")}<tbody>${academy.map((p) => row(p, escapeHtml(p.role ?? "—"))).join("")}</tbody></table></div>` : emptyState("Aún no has subido a nadie de la cantera."),
    }),
    panel({
      title: "Contratos que terminan",
      sub: `Hasta ${endYear}`,
      tone: expiring.length ? "warn" : "",
      body: expiring.length ? `<div class="table-wrap"><table class="data-table">${head("Contrato")}<tbody>${expiring.map((p) => row(p, escapeHtml(String(p.contract)))).join("")}</tbody></table></div>` : emptyState("Nadie acaba contrato esta temporada."),
    }),
    panel({
      title: career ? "Leyendas del club" : "Líderes del último cierre",
      sub: career ? `Suma de ${ctx.stats.seasonsCounted} temporadas apuntadas` : latest ? `${latest.season} · ${latest.momentLabel}` : "",
      body: topCards ? `<div class="club-tops">${topCards}</div>` : emptyState("Apunta goleadores, asistentes y partidos en el cierre de temporada (Editor) para ver aquí a las leyendas."),
    }),
    panel({
      title: "Roles del vestuario",
      body: `<div class="tag-row">${Object.entries(roles).map(([r, n]) => tag(`${r}: ${n}`)).join("")}</div>`,
    }),
  ].join("");
}

function renderFinance(real, ctx, budgetNarr) {
  const budget = real?.budget ?? {};
  const wb = ctx?.wageBill ?? {};
  const pct = wb.limit ? Math.min(100, Math.round((wb.total / wb.limit) * 100)) : null;
  const balance = real?.seasonBalance ?? [];
  const bar = pct != null
    ? `<div class="club-bar" role="img" aria-label="Masa salarial al ${pct}% del tope"><span class="club-bar-fill${pct >= 95 ? " is-bad" : pct >= 80 ? " is-warn" : ""}" style="width:${pct}%"></span></div>
       <p class="table-sub">${pct}% del tope (${escapeHtml(wb.limitSource ?? "regla")}). Margen: ${formatMoney(wb.margin)}.</p>`
    : `<p class="table-sub">Sin tope de masa salarial activo. Se fija con retos y objetivos de la junta.</p>`;
  // Cada límite por separado (regla y junta) con cuánto le queda o en cuánto se pasa.
  const limitList = (wb.limits ?? []).length
    ? `<ul class="wage-limits-list" style="list-style:none;margin:0.6rem 0 0;padding:0;display:grid;gap:0.35rem">${wb.limits
        .map((l) => {
          const margin = Number(l.limit) - Number(wb.total ?? 0);
          const color = margin < 0 ? "#ff6b6b" : margin <= Number(l.limit) * 0.1 ? "#ffb547" : "#3ee38f";
          const label = l.kind === "rule" ? "Regla" : l.kind === "board" ? "Junta" : "Límite";
          return `<li><strong>${escapeHtml(label)}: <span style="color:${color}">${formatMoney(l.limit)}/sem</span></strong> · ${margin >= 0 ? "Te quedan" : "Te pasas en"} <span style="color:${color}">${formatMoney(Math.abs(margin))}/sem</span><br><small class="table-sub">${escapeHtml(l.source ?? "")}</small></li>`;
        })
        .join("")}</ul>`
    : "";
  const table = balance.length
    ? `<div class="table-wrap"><table class="data-table"><thead><tr><th>Temporada</th><th>Compras</th><th>Ventas</th><th>Neto</th><th>Altas / bajas</th><th>Δ sueldos</th></tr></thead><tbody>${[...balance]
        .reverse()
        .map((b) => `<tr class="${b.current ? "row-highlight" : ""}"><td><strong>${escapeHtml(b.season)}</strong>${b.current ? '<span class="table-sub">en curso</span>' : ""}</td><td>${formatMoney(b.spent)}</td><td>${formatMoney(b.earned)}</td><td class="${b.net >= 0 ? "gctx-up" : "gctx-down"}">${b.net >= 0 ? "+" : "−"}${formatMoney(Math.abs(b.net)) === "—" ? "0 €" : formatMoney(Math.abs(b.net))}</td><td>${b.arrivals} / ${b.departures}</td><td>${b.wageDelta ? `${b.wageDelta > 0 ? "+" : "−"}${formatMoney(Math.abs(b.wageDelta))}` : "—"}</td></tr>`)
        .join("")}</tbody></table></div>`
    : emptyState("Aún no hay fichajes ni ventas apuntados en el Editor.");
  return [
    `<section class="kpi-row">${[
      kpi("Presupuesto de fichajes", formatMoney(budget.maxTransfer), budget.custom ? "fijado por ti en el Editor" : "calculado por el club"),
      kpi("Sueldo semanal disponible", formatMoney(budget.maxWage), "para nuevos fichajes"),
      kpi("Masa salarial", wb.total ? formatMoney(wb.total) : "—", wb.onLoan ? `incluye ${formatMoney(wb.onLoan)} de cedidos` : "por semana"),
      kpi("Tope de masa", wb.limit ? formatMoney(wb.limit) : "—", wb.limit ? "regla más estricta" : "sin tope"),
    ].join("")}</section>`,
    panel({ title: "Masa salarial", sub: "Cuánto queda hasta cada tope: el de tus reglas y el de la junta", body: bar + limitList }),
    panel({ title: "Balance por temporada", sub: "Compras, ventas y sueldos que entran o salen", body: table }),
    budgetNarr ? renderBudget(budgetNarr) : "",
  ].join("");
}

function renderBoard(real, ctx) {
  const objectives = real?.boardObjectives ?? [];
  const rules = (real?.rules?.rules ?? []).filter((r) => r.active);
  return [
    panel({
      title: "Objetivos de la junta",
      sub: "Lo que se espera de ti esta temporada",
      body: objectives.length ? renderBoardList(objectives, { compact: true }) : emptyState("La junta aún no ha fijado objetivos."),
      foot: `<a href="#/section?id=objectives-matches" class="btn btn-ghost">Ver Junta y rivales</a>`,
    }),
    panel({
      title: "Retos activos",
      sub: "Reglas de realismo que has elegido",
      body: rules.length
        ? `<ul class="club-list">${rules.map((r) => `<li><strong>${escapeHtml(r.title)}</strong>${tag(r.levelLabel ?? "", "accent")}</li>`).join("")}</ul>`
        : emptyState("No tienes retos activos. Puedes activarlos en Reglas."),
    }),
  ].join("");
}

export async function renderClubContext({ career }) {
  return renderSectionShell({
    career,
    title: "Club",
    description: "Todo sobre tu club: historia y palmarés, plantilla y leyendas, finanzas, junta e identidad.",
    defaultPane: "overview",
    panes: [
      { id: "overview", label: "Resumen", icon: "shield", content: `<div id="context-loading"></div><div id="club-overview-root" class="club-stack" hidden></div>` },
      { id: "history", label: "Historia y palmarés", icon: "archive", content: `<div id="club-history-root" class="club-stack"></div>` },
      { id: "squad", label: "Plantilla y leyendas", icon: "table", content: `<div id="club-squad-root" class="club-stack"></div>` },
      { id: "finance", label: "Finanzas", icon: "target", content: `<div id="club-finance-root" class="club-stack"></div>` },
      { id: "board", label: "Junta y retos", icon: "scale", content: `<div id="club-board-root" class="club-stack"></div>` },
      { id: "identity", label: "Identidad", icon: "book", content: `<div id="context-philosophy-root" class="club-stack"></div><div id="context-profile-root" class="club-stack"></div>` },
      { id: "eras", label: "Evolución por ediciones", icon: "archive", content: `<div id="context-eras-root"></div>` },
    ],
  });
}

export function bindClubContext({ career, scope }) {
  const loading = document.getElementById("context-loading");
  const root = (id) => document.getElementById(id);

  if (!assertCareerReady(career, loading)) return;

  bindSectionNav("section-nav");

  const paint = (id, html) => {
    const el = root(id);
    if (el) el.innerHTML = html;
  };

  runSectionLoader(scope, loading, async ({ setStep }) => {
    setStep("Leyendo la partida y la base de datos…");
    const [narr, ctxR, realR, revR, hintsR] = await Promise.allSettled([
      fetchClubNarrative(career.edition, career.team, getNarrativeVariant(career)),
      fetchGameContext(career),
      fetchClubRealism(career.edition, career.team),
      fetchSeasonReview(career),
      fetchFixtureHints(career.edition, career.team, 30),
    ]);
    if (!scope.isActive()) return null;
    const payload = settled(narr);
    const ctx = settled(ctxR);
    const real = settled(realR);
    const hints = settled(hintsR)?.hints ?? [];

    // Resúmenes de todas las temporadas cerradas (el índice solo trae los ids).
    const index = settled(revR)?.index ?? [];
    const reviews = (await Promise.allSettled(index.slice(-12).map((r) => fetchSeasonReview(career, r.id))))
      .map((r) => settled(r)?.review)
      .filter(Boolean);
    if (!scope.isActive()) return null;
    const seasons = buildSeasons(ctx, reviews);

    loading.innerHTML = "";
    const overview = root("club-overview-root");
    if (overview) {
      overview.hidden = false;
      const warn = !ctx && !real
        ? notice({ tone: "warn", title: "No se pudo leer la partida", body: "<p>Se muestran solo los datos de la base. Comprueba que el backend está en marcha.</p>" })
        : "";
      // La filosofía va justo debajo del nombre del equipo, antes de las cifras.
      const hero = renderHero(career, real, ctx, seasons);
      overview.innerHTML = `${warn}${hero.hero}
        ${payload ? renderPhilosophy(payload.philosophy ?? {}) : ""}
        ${hero.kpis}
        <div class="club-grid">${renderLastSeason(seasons)}${renderRivals(hints)}</div>`;
    }
    paint("club-history-root", renderHistory(seasons, ctx));
    paint("club-squad-root", renderSquadPane(ctx));
    paint("club-finance-root", renderFinance(real, ctx, payload?.budget));
    paint("club-board-root", renderBoard(real, ctx));
    if (payload) {
      paint("context-philosophy-root", renderPhilosophy(payload.philosophy ?? {}));
      paint("context-profile-root", panel({
        title: `Perfil de plantilla · FIFA ${career.edition}`,
        sub: "Edades, medias y talento de la plantilla actual",
        body: renderProfileStats(payload.profile ?? {}),
      }));
      paint("context-eras-root", panel({
        title: "Evolución por ediciones",
        sub: `Cómo cambia ${career.team} de una edición de FIFA a otra.`,
        body: renderEraTimeline(payload.eraNarratives ?? [], career.edition),
      }));
    } else {
      for (const id of ["context-philosophy-root", "context-eras-root"]) paint(id, emptyState("No se pudo cargar la narrativa del club."));
    }
    return payload;
  }, {
    message: "Preparando el club…",
    detail: "Historia, plantilla, finanzas y junta.",
    step: "Empezando…",
  });
}
