import { fetchGameContext } from "../api.js";
import { errorState, tag } from "../ui/components.js";
import { escapeHtml, ratingBadge, positionTags } from "../ui.js";
import { assertCareerReady } from "../ui/section-loader.js";
import { bindSectionNav, renderSectionNav } from "../ui/section-nav.js";
import { formatMoney, renderSectionShell, renderStatus } from "./section-shell.js";
import { mountCareerStory, renderCareerStoryPane } from "./journal.js";

/*
 * Contexto de la partida: la información que usan las narrativas, la IA y el chat.
 * Datos de GET /api/game-context (backend/app/game_context.py).
 */

export async function renderGameContext({ career }) {
  return renderSectionShell({
    career,
    title: "Contexto de la partida",
    description:
      "Lo que la app sabe de cómo va tu carrera: clasificación en cada momento, cambios en la plantilla, goleadores, los que más juegan y progresan, y las reglas que dan contexto a la historia. Es lo que usan la Historia de la carrera, la IA y el chat.",
    content: `<div id="gctx-root"><div class="skeleton skeleton-block"></div></div>`,
  });
}

const STATE_CLASS = { ok: "ok", warn: "warn", bad: "bad", manual: "manual", done: "ok", pending: "warn" };

function kpi(label, value, sub = "", cls = "") {
  return `<div class="kpi ${cls}"><span class="kpi-label">${escapeHtml(label)}</span><span class="kpi-value">${value}</span><span class="kpi-sub">${escapeHtml(sub)}</span></div>`;
}

function empty(text) {
  return `<p class="muted small">${escapeHtml(text)}</p>`;
}

export function formatMeasure(m, value) {
  if (value == null) return "—";
  if (m.unit === "money") return formatMoney(value);
  if (m.unit === "pct") return `${Math.round(Number(value) * 100)}%`;
  if (m.unit === "decimal") return String(value).replace(".", ",");
  return escapeHtml(String(value));
}

// ---------------------------------------------------------------------------------------
// Clasificación
// ---------------------------------------------------------------------------------------

function renderStandings(ctx) {
  const st = ctx.standings ?? {};
  const moments = st.moments ?? [];
  const predicted = st.predicted ?? [];
  const mine = (club) => club.toLowerCase() === ctx.team.toLowerCase();
  const posIn = (list, club) => {
    const i = list.findIndex((c) => c.toLowerCase() === club.toLowerCase());
    return i >= 0 ? i + 1 : null;
  };
  // Filas: orden del momento más reciente (o el previsto si no hay ninguno).
  const order = moments.length && moments[moments.length - 1].standings.length
    ? [...moments[moments.length - 1].standings]
    : predicted.map((r) => r.club);
  predicted.forEach((r) => { if (!order.some((c) => c.toLowerCase() === r.club.toLowerCase())) order.push(r.club); });
  const predictedPos = (club) => predicted.find((r) => r.club.toLowerCase() === club.toLowerCase())?.position ?? null;

  const head = `<tr><th>Club</th><th title="Por la media del once ideal">Prevista</th>${moments
    .map((m) => `<th title="${escapeHtml(m.momentLabel)}">${escapeHtml(m.season)}<span class="table-sub">${m.moment === "winter" ? "Invierno" : "Final"}</span></th>`)
    .join("")}</tr>`;
  const rows = order
    .map((club) => {
      const cells = moments.map((m) => {
        const pos = posIn(m.standings ?? [], club) ?? (mine(club) ? m.position : null);
        return `<td>${pos ?? "—"}</td>`;
      });
      return `<tr class="${mine(club) ? "row-highlight" : ""}"><td>${mine(club) ? `<strong>${escapeHtml(club)}</strong>` : escapeHtml(club)}</td><td>${predictedPos(club) ?? "—"}</td>${cells.join("")}</tr>`;
    })
    .join("");

  const cur = st.current;
  const trendText = st.trend === "sube" ? `Subes ${st.trendDiff} puesto(s) desde el cierre anterior` : st.trend === "baja" ? `Bajas ${Math.abs(st.trendDiff)} puesto(s) desde el cierre anterior` : st.trend === "igual" ? "Mismo puesto que en el cierre anterior" : "";
  const matches = ctx.matches ?? {};
  return `
    <section class="kpi-row">
      ${kpi("Posición actual", cur?.position ? `${cur.position}º<small>/${cur.teams ?? "?"}</small>` : "—", cur ? `${cur.momentLabel} ${cur.season}` : "Aún no has apuntado ningún cierre")}
      ${kpi("Posición prevista", st.predictedPosition ? `${st.predictedPosition}º` : "—", "por la media del once ideal")}
      ${kpi("Tendencia", st.trend ? escapeHtml(st.trend) : "—", trendText)}
      ${matches.played ? kpi("Partidos apuntados", `${matches.wins}-${matches.draws}-${matches.losses}`, `${matches.played} jugados (G-E-P)`) : ""}
    </section>
    <section class="card">
      <header class="card-head"><h2>Clasificación en cada momento</h2></header>
      <p class="muted small">Una columna por cada cierre que apuntas en el Editor (al abrir el invierno o al pasar de temporada), más la tabla prevista por la media del once.</p>
      ${order.length ? `<div class="table-wrap"><table class="data-table gctx-table"><thead>${head}</thead><tbody>${rows}</tbody></table></div>` : empty("No hay clubes de tu liga en la base.")}
    </section>
    ${renderCupHistory(ctx)}`;
}

// Copas y competición continental por temporada (lo que apuntas en el cierre del Editor).
function renderCupHistory(ctx) {
  const list = ctx.cupHistory ?? [];
  const word = (r) => (r === "Campeón" ? "Campeón" : r === "Final" ? "Subcampeón" : r);
  return `<section class="card">
      <header class="card-head"><h2>Copas por temporada</h2></header>
      ${list.length
        ? `<div class="table-wrap"><table class="data-table"><thead><tr><th>Temporada</th><th>Liga</th><th>Competición</th><th>Hasta dónde</th></tr></thead><tbody>${list
            .flatMap((e) => e.cups.map((c, i) => `<tr><td>${i ? "" : `${escapeHtml(e.season ?? "")}${e.moment === "winter" ? " <span class=\"table-sub\">invierno</span>" : ""}`}</td><td>${i ? "" : `${escapeHtml(e.league ?? "")}${e.position ? ` · ${e.position}º` : ""}`}</td><td>${escapeHtml(c.name)}</td><td>${escapeHtml(word(c.result))}</td></tr>`))
            .join("")}</tbody></table></div>`
        : empty("Apunta en el cierre de temporada del Editor hasta dónde llegaste en cada copa y en Europa.")}
    </section>`;
}

// ---------------------------------------------------------------------------------------
// Cambios en la plantilla
// ---------------------------------------------------------------------------------------

function moveTable(rows, { season = false } = {}) {
  if (!rows.length) return empty("Sin movimientos.");
  return `<div class="table-wrap"><table class="data-table"><thead><tr>${season ? "<th>Temporada</th>" : ""}<th>Jugador</th><th>Tipo</th><th>Ventana</th><th>Traspaso</th><th>Sueldo</th></tr></thead><tbody>${rows
    .map(
      (m) => `<tr>${season ? `<td>${escapeHtml(m.season ?? "")}</td>` : ""}<td><strong>${escapeHtml(m.name ?? "")}</strong>${m.from ? `<span class="table-sub">de ${escapeHtml(m.from)}</span>` : ""}</td><td>${escapeHtml(m.kindLabel ?? "")}</td><td>${m.window === "winter" ? "Invierno" : "Verano"}</td><td>${formatMoney(m.fee)}</td><td>${formatMoney(m.wage)}</td></tr>`,
    )
    .join("")}</tbody></table></div>`;
}

function renderChanges(ctx) {
  const ch = ctx.squadChanges ?? {};
  const windows = ch.windows ?? [];
  const balance = ch.seasonBalance ?? [];
  const size = ch.size ?? {};
  return `
    <section class="kpi-row">
      ${kpi("Mercado abierto", escapeHtml(ch.windowLabel ?? "—"), `temporada ${ctx.game?.season ?? ""}`)}
      ${kpi("Gastado", formatMoney(ch.spent), "esta temporada")}
      ${kpi("Ingresado", formatMoney(ch.earned), "esta temporada")}
      ${kpi("Plantilla", escapeHtml(String(size.now ?? "—")), size.seasonStart != null ? `${size.seasonStart} al empezar la temporada` : "")}
    </section>
    <div class="dash-grid">
      ${windows
        .map(
          (w) => `<section class="card"><header class="card-head"><h2>Mercado de ${escapeHtml(w.label)}</h2>${w.open ? tag("Abierto", "ok") : ""}</header>
            <h3 class="gctx-sub">Llegadas (${w.arrivals.length})</h3>${moveTable(w.arrivals)}
            <h3 class="gctx-sub">Salidas (${w.departures.length})</h3>${moveTable(w.departures)}</section>`,
        )
        .join("") || `<section class="card">${empty("Plantilla sin editar: aún no hay movimientos en esta partida.")}</section>`}
    </div>
    ${(ch.loanedOut ?? []).length ? `<p class="muted small">Cedidos fuera: ${escapeHtml(ch.loanedOut.map((p) => p.name).join(", "))}.</p>` : ""}
    ${
      (ch.upcoming ?? []).length
        ? `<section class="card"><header class="card-head"><h2>Salidas previstas</h2>${tag(String(ch.upcoming.length), "warn")}</header>
            <p class="muted small">Jugadores que se retiran, están en la lista de traspasos o cesiones, vuelven de cesión o acaban contrato esta temporada.</p>
            <div class="table-wrap"><table class="data-table"><thead><tr><th>Jugador</th><th>Pos.</th><th>Edad</th><th>MED</th><th>Sueldo</th><th>Motivo</th></tr></thead><tbody>${ch.upcoming
              .map((p) => `<tr><td><strong>${escapeHtml(p.name ?? "")}</strong></td><td>${positionTags(p.positions)}</td><td>${escapeHtml(String(p.age ?? "—"))}</td><td>${escapeHtml(String(p.overall ?? "—"))}</td><td>${formatMoney(p.wage)}</td><td>${escapeHtml((p.reasons ?? []).join(" · "))}</td></tr>`)
              .join("")}</tbody></table></div></section>`
        : ""
    }
    ${
      ch.seasonChange && ((ch.seasonChange.departures ?? []).length || (ch.seasonChange.renewed ?? []).length)
        ? `<section class="card"><header class="card-head"><h2>Al empezar la temporada ${escapeHtml(ch.seasonChange.season ?? "")}</h2></header>
            ${(ch.seasonChange.departures ?? []).length ? `<p><strong>Se fueron:</strong> ${escapeHtml(ch.seasonChange.departures.map((r) => `${r.name} (${r.kindLabel.toLowerCase()})`).join(", "))}.</p>` : `<p class="muted small">No se fue nadie por fin de contrato, retirada o fin de cesión.</p>`}
            ${(ch.seasonChange.renewed ?? []).length ? `<p class="muted small">Renovaron: ${escapeHtml(ch.seasonChange.renewed.join(", "))}.</p>` : ""}
          </section>`
        : ""
    }
    <section class="card">
      <header class="card-head"><h2>Saldo por temporada</h2></header>
      ${balance.length ? `<div class="table-wrap"><table class="data-table"><thead><tr><th>Temporada</th><th>Llegadas</th><th>Salidas</th><th>Compras</th><th>Ventas</th><th>Saldo</th><th>Masa salarial</th></tr></thead><tbody>${balance
        .map((b) => `<tr class="${b.current ? "row-highlight" : ""}"><td>${escapeHtml(b.season)}</td><td>${b.arrivals}</td><td>${b.departures}</td><td>${formatMoney(b.spent)}</td><td>${formatMoney(b.earned)}</td><td>${b.net >= 0 ? "+" : "−"}${formatMoney(Math.abs(b.net))}</td><td>${b.wageDelta >= 0 ? "+" : "−"}${formatMoney(Math.abs(b.wageDelta))}/sem</td></tr>`)
        .join("")}</tbody></table></div>` : empty("Sin movimientos registrados.")}
    </section>
    <section class="card">
      <header class="card-head"><h2>Todos los movimientos de la carrera</h2></header>
      ${moveTable(ch.career ?? [], { season: true })}
    </section>`;
}

// ---------------------------------------------------------------------------------------
// Goleadores, minutos y progresión
// ---------------------------------------------------------------------------------------

function topList(rows, unit) {
  if (!rows?.length) return empty("Sin datos apuntados.");
  return `<ol class="gctx-top">${rows.map((r) => `<li><span>${escapeHtml(r.name)}</span><strong>${escapeHtml(String(r.count))} ${escapeHtml(unit)}</strong></li>`).join("")}</ol>`;
}

function renderStats(ctx) {
  const stats = ctx.stats ?? {};
  const latest = stats.latest;
  const career = stats.career;
  const prog = ctx.progression ?? {};
  const blocks = [
    ["scorers", "Goleadores", "goles"],
    ["appearances", "Los que más juegan", "partidos"],
    ["assists", "Asistentes", "asist."],
  ];
  const progRow = (r) => `<tr><td><strong>${escapeHtml(r.name)}</strong><span class="table-sub">${positionTags(r.positions)} · ${escapeHtml(String(r.age ?? ""))} años</span></td><td>${ratingBadge(r.startOverall)} → ${ratingBadge(r.overall)}</td><td class="${r.delta > 0 ? "gctx-up" : "gctx-down"}">${r.delta > 0 ? "+" : ""}${r.delta}</td><td>${ratingBadge(r.startPotential)} → ${ratingBadge(r.potential)}</td><td>${formatMoney(r.startValue)} → ${formatMoney(r.value)}</td></tr>`;
  const progTable = (rows) => rows.length
    ? `<div class="table-wrap"><table class="data-table"><thead><tr><th>Jugador</th><th>Media</th><th>±</th><th>Potencial</th><th>Valor</th></tr></thead><tbody>${rows.map(progRow).join("")}</tbody></table></div>`
    : empty("Nadie todavía.");
  const last = prog.lastAdvance;
  return `
    <section class="card">
      <header class="card-head"><h2>Último cierre apuntado</h2>${latest ? tag(`${latest.momentLabel ?? ""} ${latest.season ?? ""}`, "accent") : ""}</header>
      ${latest ? `<div class="dash-grid">${blocks.map(([k, label, unit]) => `<div><h3 class="gctx-sub">${label}</h3>${topList(latest[k], unit)}</div>`).join("")}</div>` : empty("Apunta tus 5 máximos goleadores, los 5 con más partidos y los 5 con más asistencias al abrir el invierno o al pasar de temporada (Editor › Temporada y ventanas).")}
    </section>
    ${career ? `<section class="card"><header class="card-head"><h2>Total de la carrera</h2>${tag(`${stats.seasonsCounted} temporadas`)}</header><div class="dash-grid">${blocks.map(([k, label, unit]) => `<div><h3 class="gctx-sub">${label}</h3>${topList(career[k], unit)}</div>`).join("")}</div></section>` : ""}
    <div class="dash-grid">
      <section class="card"><header class="card-head"><h2>Los que más progresan</h2></header><p class="muted small">Media de hoy frente a la de la base al ${escapeHtml(prog.since ?? "inicio")}.</p>${progTable(prog.risers ?? [])}</section>
      <section class="card"><header class="card-head"><h2>Los que bajan</h2></header>${progTable(prog.fallers ?? [])}
        ${last ? `<h3 class="gctx-sub">Al pasar a ${escapeHtml(last.season ?? "")}</h3><p class="small">${[...(last.risers ?? []).map((r) => `${escapeHtml(r.name)} ${r.from}→${r.to}`), ...(last.fallers ?? []).map((r) => `${escapeHtml(r.name)} ${r.from}→${r.to}`)].join(" · ") || "Sin cambios destacados."}</p>` : ""}
        ${(prog.academy ?? []).length ? `<h3 class="gctx-sub">Canteranos subidos</h3><p class="small">${prog.academy.map((p) => `${escapeHtml(p.name)} (${p.overall}/${p.potential})`).join(" · ")}</p>` : ""}
      </section>
    </div>`;
}

// ---------------------------------------------------------------------------------------
// Reglas y objetivos que dan contexto
// ---------------------------------------------------------------------------------------

export function renderRiskList(risk, { emptyText = "Ningún reto activo está en peligro." } = {}) {
  const failing = risk?.failing ?? [];
  const atRisk = risk?.atRisk ?? [];
  if (!failing.length && !atRisk.length) return empty(emptyText);
  const item = (r, state) => `
    <li class="gctx-risk gctx-risk-${state}">
      <div class="gctx-risk-head"><strong>${escapeHtml(r.title)}</strong><span class="rule-state rule-state-${state === "bad" ? "bad" : "warn"}">${state === "bad" ? "No se cumple" : "En peligro"}</span></div>
      ${(r.measures ?? []).map((m) => `<div class="gctx-measure"><span>${escapeHtml(m.label)}</span><span><strong>${formatMeasure(m, m.current)}</strong> / ${m.kind === "max" ? "máx." : "mín."} ${formatMeasure(m, m.limit)}</span></div>`).join("")}
      <p class="muted small">${escapeHtml(r.text ?? "")}</p>
    </li>`;
  return `<ul class="gctx-risk-list">${failing.map((r) => item(r, "bad")).join("")}${atRisk.map((r) => item(r, "risk")).join("")}</ul>`;
}

function renderRules(ctx) {
  const rules = ctx.rules ?? {};
  const wage = ctx.wageBill ?? {};
  const market = rules.market ?? {};
  const story = rules.story;
  const wageCls = wage.limit == null ? "" : wage.total > wage.limit ? "kpi-bad" : wage.margin <= wage.limit * 0.1 ? "kpi-warn" : "";
  return `
    <section class="kpi-row">
      ${kpi("Dificultad", escapeHtml(rules.difficulty ?? "—"), `${(rules.active ?? []).length} retos activos`)}
      ${kpi("Historia", escapeHtml(story?.title ?? "Sin historia"), story?.tagline ?? "")}
      ${kpi("Masa salarial", `${formatMoney(wage.total)}<small>/sem</small>`, wage.limit != null ? `máx. ${formatMoney(wage.limit)}/sem · margen ${wage.margin >= 0 ? "" : "−"}${formatMoney(Math.abs(wage.margin))}` : "Ninguna regla fija un máximo", wageCls)}
      ${kpi("Presupuesto usable", formatMoney(market.budgetLeft ?? market.budget), market.maxArrivals != null ? `${market.arrivals ?? 0} de ${market.maxArrivals} fichajes en ${market.window === "winter" ? "invierno" : "verano"}` : "")}
    </section>
    <div class="dash-grid">
      <section class="card"><header class="card-head"><h2>Retos en peligro</h2></header>${renderRiskList(rules.risk)}<p class="muted small">${escapeHtml(rules.risk?.margin?.text ?? "")}</p></section>
      <section class="card"><header class="card-head"><h2>Objetivos de la junta</h2></header>
        <ul class="gctx-plain">${(rules.board ?? []).map((o) => `<li><span class="rule-state rule-state-${STATE_CLASS[o.state] ?? "manual"}">${escapeHtml(o.stateLabel)}</span> <strong>${escapeHtml(o.category ?? "")}</strong> (${escapeHtml(o.importance ?? "")}): ${escapeHtml(o.text ?? "")}${o.detail ? `<span class="table-sub">${escapeHtml(o.detail)}</span>` : ""}</li>`).join("") || "<li>Sin objetivos.</li>"}</ul>
      </section>
    </div>
    <section class="card"><header class="card-head"><h2>Retos activos</h2><a href="#/section?id=realism" class="small">Cambiar en Reglas</a></header>
      ${(rules.active ?? []).length ? `<div class="table-wrap"><table class="data-table"><thead><tr><th>Reto</th><th>Nivel</th><th>Límite</th><th>Estado</th></tr></thead><tbody>${rules.active
        .map((r) => `<tr><td><strong>${escapeHtml(r.title)}</strong>${r.story ? `<span class="table-sub">Historia</span>` : ""}</td><td>${escapeHtml(r.level ?? "")}</td><td class="small">${escapeHtml(r.limit ?? "")}</td><td><span class="rule-state rule-state-${STATE_CLASS[r.state] ?? "manual"}">${escapeHtml(r.stateLabel ?? "")}</span><span class="table-sub">${escapeHtml(r.text ?? "")}</span></td></tr>`)
        .join("")}</tbody></table></div>` : empty("No juegas ningún reto.")}
      ${(rules.off ?? []).length ? `<p class="muted small">No juegas: ${escapeHtml(rules.off.join(", "))}.</p>` : ""}
    </section>
    <div class="dash-grid">
      ${rules.foreign ? `<section class="card"><header class="card-head"><h2>${escapeHtml(rules.foreign.title)}</h2></header><p class="small">${escapeHtml(rules.foreign.limit ?? "")}</p><p class="small"><strong>Ahora:</strong> ${escapeHtml(rules.foreign.status ?? "")}</p><p class="muted small">${escapeHtml(rules.foreign.condition ?? "")}</p></section>` : ""}
      <section class="card"><header class="card-head"><h2>Masa salarial</h2></header>
        <p class="small">Total: <strong>${formatMoney(wage.total)}/sem</strong>${wage.onLoan ? ` (de ellos ${formatMoney(wage.onLoan)} de cedidos)` : ""}${wage.seasonStart ? ` · al empezar la temporada ${formatMoney(wage.seasonStart)}/sem` : ""}.</p>
        ${(wage.sources ?? []).length ? `<ul class="gctx-plain">${wage.sources.map((s) => `<li>${escapeHtml(s.source)}: máx. <strong>${formatMoney(s.limit)}/sem</strong></li>`).join("")}</ul><p class="muted small">Manda la más estricta: ${escapeHtml(wage.limitSource ?? "")}.</p>` : empty("Ninguna regla ni objetivo fija una masa salarial máxima.")}
      </section>
      ${story ? `<section class="card"><header class="card-head"><h2>Historia: ${escapeHtml(story.title)}</h2></header><p class="small">${escapeHtml(story.description ?? story.tagline ?? "")}</p></section>` : ""}
    </div>`;
}

function renderAiPane(ctx) {
  return `
    <section class="card">
      <header class="card-head"><h2>Lo que reciben las narrativas y la IA</h2></header>
      <p class="muted small">La Bandeja del despacho, el Despacho IA (Ojeador, Director deportivo e Informe fichaje) y el chat de la carrera reciben este resumen de la partida además de los datos del club.</p>
      ${(ctx.facts ?? []).length ? `<ul class="gctx-plain">${ctx.facts.map((f) => `<li>${escapeHtml(f)}</li>`).join("")}</ul>` : empty("Aún no hay datos de la partida.")}
      <details class="gctx-json"><summary>Ver el resumen tal cual (JSON)</summary><pre>${escapeHtml(JSON.stringify(ctx.aiSummary ?? {}, null, 2))}</pre></details>
    </section>
    ${(ctx.notes ?? []).map((n) => `<p class="muted small">${escapeHtml(n)}</p>`).join("")}`;
}

export function bindGameContext({ career, scope, params = {} }) {
  const root = document.getElementById("gctx-root");
  if (!assertCareerReady(career, root)) return;
  fetchGameContext(career)
    .then((ctx) => {
      if (!scope.isActive()) return;
      const panes = [
        { id: "gctx-story", label: "Historia de la carrera", content: renderCareerStoryPane() },
        { id: "gctx-standings", label: "Clasificación", content: renderStandings(ctx) },
        { id: "gctx-changes", label: "Cambios en la plantilla", content: renderChanges(ctx) },
        { id: "gctx-stats", label: "Goleadores y progresión", content: renderStats(ctx) },
        { id: "gctx-rules", label: "Reglas y objetivos", content: renderRules(ctx) },
        { id: "gctx-ai", label: "Para la IA", content: renderAiPane(ctx) },
      ];
      const initial = panes.some((p) => p.id === params.pane) ? params.pane : "gctx-story";
      root.innerHTML = renderSectionNav(panes, initial, "gctx-nav");
      // La Historia de la carrera se carga al abrir su pestaña (o directamente si llegas con pane=gctx-story).
      bindSectionNav("gctx-nav", {
        defaultPane: initial,
        onActivate: (paneId) => {
          if (paneId !== "gctx-story") return;
          const pane = root.querySelector('[data-pane-panel="gctx-story"]');
          mountCareerStory(pane.querySelector(".cs-root"), { career, scope, params, host: pane });
        },
      });
    })
    .catch((error) => {
      if (!scope.isActive()) return;
      root.innerHTML = errorState(error.message || "No se pudo cargar el contexto de la partida.");
    });
}
