import { fetchClubArchive, fetchClubRealism, fetchNationalities, fetchPlayerSearch, fetchShortlist, fetchSigningSuggestions, postMarketSim, postSquadEditor, updateShortlist } from "../api.js";
import { loadStoryState, storyNoticeParts } from "../ui/story-notices.js";
import { bindAiLab, renderAiLabBody } from "./ai-lab.js";
import { emptyState, errorState, notice, panel, setViewNotice, toast } from "../ui/components.js";
import { escapeHtml, foldText, icon, ratingBadge, positionTags } from "../ui.js";
import { nextSort, orderRows, sortButton } from "../ui/table-sort.js";
import { bindPositionFilter, renderPositionFilter } from "../ui/position-filter.js";
import { assertCareerReady } from "../ui/section-loader.js";
import { bindSectionNav } from "../ui/section-nav.js";
import { formatMoney, renderPlayerTable, renderSectionShell, renderStatus } from "./section-shell.js";
import { playerLink } from "../ui/player-detail.js";

const SOURCE_LABEL = {
  "ex-player": "Exjugador",
  "future-player": "Fichaje futuro real",
  "other-player": "Mercado",
};

function verdictBadge(feas) {
  if (!feas) return `<span class="verdict">—</span>`;
  return `<span class="verdict verdict-${escapeHtml(feas.tone)}">${escapeHtml(feas.verdict)}</span>`;
}

/** Reglas de dificultad que rompería fichar a este jugador (límites vigentes de tu partida). */
function brokenChallenges(player, market) {
  if (!market) return [];
  const feas = player.feasibility ?? {};
  const free = Boolean(player.isFreeAgent);
  const fee = free ? 0 : Number(feas.estimatedFee ?? player.value) || 0;
  const broken = [];
  if (market.maxArrivals != null && market.arrivals >= market.maxArrivals) broken.push(`Ventanas (llevas ${market.arrivals}/${market.maxArrivals})`);
  if (market.budgetLeft != null && fee > market.budgetLeft) broken.push("Presupuesto usable");
  if (market.wageCap != null && Number(player.wage) > market.wageCap) broken.push("Jerarquía salarial");
  if (market.maxSingleFee != null && fee > market.maxSingleFee) broken.push("Fichaje estrella");
  if (market.allowedVerdicts && feas.verdict && !market.allowedVerdicts.includes(feas.verdict)) broken.push("Respeta el prestigio");
  if (market.rivals?.length && market.rivals.includes(player.club)) broken.push("Rival directo (solo pagando cláusula o valor)");
  if (market.squadMax != null && market.squadSize >= market.squadMax) broken.push("Plantilla llena");
  if (market.nonEuFull && feas.nonEu && !(feas.nonEuExtra && market.nonEuExtraOpen)) broken.push(`Cupo de ${market.nonEuLabel ?? "extracomunitarios"}`);
  return broken;
}

/** Límites de dinero de la partida: lo que queda del presupuesto y el tope de sueldo semanal. */
function moneyLimits(real) {
  if (!real) return null;
  const market = real.rules?.market ?? {};
  const usable = market.budgetLeft != null;
  return {
    budget: usable ? market.budgetLeft : real.budget?.maxTransfer ?? null,
    budgetLabel: usable ? "presupuesto usable" : "presupuesto",
    wage: market.wageCap ?? real.marketRules?.wageCap ?? real.budget?.maxWage ?? null,
  };
}

// Retos que no limitan lo que puedes fichar (se deciden al pasar de temporada o a tu criterio).
const LIMIT_BAR_SKIP = new Set(["vender", "renovaciones", "junta"]);

const fmtUnit = (value, unit) =>
  unit === "money" ? (Number(value) > 0 ? formatMoney(value) : "0 €") : unit === "pct" ? `${Math.round(Number(value) * 100)}%` : String(value ?? "—");

/** ok / risk / bad de un valor frente a su límite (mismo criterio que «Retos en peligro»). */
function gaugeState(current, limit, kind) {
  const c = Number(current) || 0;
  const l = Number(limit) || 0;
  if (kind === "min") return c < l ? "bad" : c <= l * 1.15 ? "risk" : "ok";
  if (l <= 0) return c > 0 ? "bad" : "ok";
  return c > l ? "bad" : c / l >= 0.85 ? "risk" : "ok";
}

/**
 * Una barra por límite. «max»: se llena según lo que llevas gastado/usado hasta el tope.
 * «min»: se llena hasta el mínimo exigido (marca en la barra) y más allá si lo superas.
 */
function gauge({ title, current, limit, kind = "max", unit = "count", sub = "", tip = "", min = null, prev = undefined, prevLimit = undefined }) {
  const c = Number(current) || 0;
  const l = Number(limit) || 0;
  // Simulación: «prev» es el valor de ahora; la barra muestra a dónde llegaría con los fichajes.
  const simulated = prev !== undefined;
  const p = Number(prev) || 0;
  let fill;
  let prevFill = null;
  let mark = null;
  if (unit === "pct") {
    fill = c * 100;
    mark = l * 100;
  } else if (kind === "min") {
    const scale = Math.max(l * 1.5, c, 1);
    fill = (c / scale) * 100;
    mark = (l / scale) * 100;
  } else {
    fill = l > 0 ? (c / l) * 100 : c > 0 ? 100 : 0;
    if (min != null && l > 0) mark = (Number(min) / l) * 100;
  }
  if (simulated) {
    const scaleOf = (v) => {
      if (unit === "pct") return v * 100;
      if (kind === "min") return (v / Math.max(l * 1.5, c, p, 1)) * 100;
      return l > 0 ? (v / l) * 100 : v > 0 ? 100 : 0;
    };
    prevFill = scaleOf(p);
    if (kind === "min" && unit !== "pct") {
      const scale = Math.max(l * 1.5, c, p, 1);
      fill = (c / scale) * 100;
      mark = (l / scale) * 100;
    }
  }
  const state = gaugeState(c, l, kind);
  const changed = simulated && (p !== c || (prevLimit !== undefined && Number(prevLimit) !== l));
  const prevState = simulated ? gaugeState(p, prevLimit ?? l, kind) : state;
  const shown = simulated && changed ? `${fmtUnit(p, unit)} → ${fmtUnit(c, unit)}` : fmtUnit(c, unit);
  const value =
    kind === "min"
      ? `${shown} <small>/ mín. ${fmtUnit(l, unit)}</small>`
      : `${shown} <small>/ ${fmtUnit(l, unit)}</small>`;
  const left = kind === "max" && unit !== "pct" ? l - c : null;
  const over = kind === "min" ? c - l : null;
  const leftText =
    over != null
      ? over >= 0
        ? `Cumple el mínimo${unit === "pct" ? "" : ` (+${fmtUnit(over, unit)})`}`
        : `Faltan ${unit === "pct" ? `${Math.round(-over * 100)} puntos` : fmtUnit(-over, unit)}`
      : left == null ? "" : left > 0 ? `Te ${left === 1 ? "queda" : "quedan"} ${fmtUnit(left, unit)}` : left === 0 ? "Al límite" : `Te pasas en ${fmtUnit(-left, unit)}`;
  return `
    <li class="gauge gauge-${state}${changed ? " gauge-changed" : ""}${simulated && prevState !== state ? ` gauge-was-${prevState}` : ""}" title="${escapeHtml(tip)}">
      <div class="gauge-top"><span class="gauge-title">${escapeHtml(title)}</span><span class="gauge-value">${value}</span></div>
      <div class="gauge-track" role="meter" aria-valuenow="${c}" aria-valuemin="0" aria-valuemax="${l}" aria-label="${escapeHtml(title)}">
        <span class="gauge-fill" style="width:${Math.max(0, Math.min(100, fill)).toFixed(1)}%"></span>
        ${prevFill != null && changed ? `<span class="gauge-prev" style="width:${Math.max(0, Math.min(100, prevFill)).toFixed(1)}%" title="Ahora"></span>` : ""}
        ${mark != null ? `<span class="gauge-mark" style="left:${Math.max(0, Math.min(100, mark)).toFixed(1)}%"></span>` : ""}
      </div>
      <div class="gauge-sub">${escapeHtml(sub || leftText)}${simulated && prevState !== state ? ` <span class="gauge-flip">${state === "bad" ? "· la incumplirías" : prevState === "bad" ? "· la cumplirías" : ""}</span>` : ""}</div>
    </li>`;
}

/** Aviso sin número que medir (p. ej. «solo Viables y Difíciles»). */
const infoTile = (title, text, tip = "", state = "info", prevText = null, prevState = null) => {
  const changed = prevText != null && prevText !== text;
  return `
    <li class="gauge gauge-${state} gauge-text${changed ? " gauge-changed" : ""}" title="${escapeHtml(tip)}">
      <div class="gauge-top"><span class="gauge-title">${escapeHtml(title)}</span></div>
      ${changed ? `<div class="gauge-sub gauge-before">Ahora: ${escapeHtml(prevText)}</div>` : ""}
      <div class="gauge-sub">${changed ? "Con los fichajes: " : ""}${escapeHtml(text)}${changed && prevState !== state && state === "bad" ? " · la incumplirías" : ""}</div>
    </li>`;
};

/** Franja de arriba: reglas de fichaje activas y límites de plantilla y de tipos de jugador, como barras. */
function renderLimitBar(real, before = null, simInfo = null) {
  if (!real) return "";
  const rules = (real.rules?.rules ?? []).filter((r) => r.active && !LIMIT_BAR_SKIP.has(r.id));
  const market = real.rules?.market ?? {};
  // Con simulación: valores de ahora para dibujarlos debajo de los simulados.
  const sim = Boolean(before);
  const prevRules = new Map((before?.rules?.rules ?? []).map((r) => [r.id, r]));
  const prevMarket = before?.rules?.market ?? {};
  const prevMeasure = (rid, i) => (sim ? (prevRules.get(rid)?.measures ?? [])[i] ?? null : null);
  const prevOf = (rid, i) => (sim ? prevMeasure(rid, i)?.current ?? 0 : undefined);
  const money = moneyLimits(real);
  const tiles = [];
  const ids = new Set(rules.map((r) => r.id));
  for (const r of rules) {
    const status = r.status ?? {};
    const ruleText = r.levels?.[r.level]?.text ?? "";
    const tip = [ruleText, ...(status.details ?? [])].filter(Boolean).join(" · ");
    const measures = r.measures ?? [];
    if (r.id === "plantilla" && measures.length >= 2) {
      const [lo, hi, old] = measures;
      tiles.push(gauge({ title: "Jugadores en plantilla", current: hi.current, limit: hi.limit, min: lo.limit, prev: prevOf(r.id, 1), sub: `Entre ${lo.limit} y ${hi.limit}${hi.current > hi.limit ? ` · sobran ${hi.current - hi.limit}` : hi.current < lo.limit ? ` · faltan ${lo.limit - hi.current}` : ` · caben ${hi.limit - hi.current} más`}`, tip }));
      if (old) tiles.push(gauge({ title: "Mayores de 30", current: old.current, limit: old.limit, tip, prev: prevOf(r.id, 2) }));
      continue;
    }
    if (r.id === "presupuesto" && measures[0]) {
      const m = measures[0];
      tiles.push(gauge({ title: "Presupuesto usable", current: m.current, limit: m.limit, unit: "money", prev: prevOf(r.id, 0), prevLimit: prevMeasure(r.id, 0)?.limit, sub: `Gastado ${fmtUnit(m.current, "money")} · quedan ${fmtUnit(Math.max(m.limit - m.current, 0), "money")}`, tip }));
      continue;
    }
    if (r.id === "jerarquia" && market.wageCap != null) {
      const m = measures[0];
      tiles.push(gauge({ title: "Sueldo máx. de un fichaje", current: m?.current ?? 0, limit: market.wageCap, unit: "money", prev: prevOf(r.id, 0), prevLimit: sim ? prevMarket.wageCap : undefined, sub: m ? "El fichaje mejor pagado frente al tope" : `Tope ${formatMoney(market.wageCap)}/sem · aún sin fichajes`, tip }));
      continue;
    }
    if (r.id === "estrella" && market.maxSingleFee != null) {
      const m = measures[0];
      tiles.push(gauge({ title: "Traspaso más caro", current: m?.current ?? 0, limit: market.maxSingleFee, unit: "money", prev: prevOf(r.id, 0), prevLimit: sim ? prevMarket.maxSingleFee : undefined, sub: m ? "Tu fichaje más caro frente al tope" : `Tope ${formatMoney(market.maxSingleFee)} · aún sin traspasos`, tip }));
      continue;
    }
    if (measures.length) {
      measures.forEach((m, i) => {
        tiles.push(gauge({ title: r.id === "cantera" ? "Sub-21 (cantera)" : m.label, current: m.current, limit: m.limit, kind: m.kind, unit: m.unit, tip, prev: prevOf(r.id, i), prevLimit: prevMeasure(r.id, i)?.limit }));
      });
      continue;
    }
    const toneOf = (st) => ({ ok: "ok", warn: "risk", bad: "bad" })[st?.state] ?? "info";
    const prevStatus = sim ? prevRules.get(r.id)?.status ?? null : null;
    tiles.push(infoTile(r.title ?? r.id, status.text || ruleText, tip, toneOf(status), prevStatus ? prevStatus.text || ruleText : null, prevStatus ? toneOf(prevStatus) : null));
  }
  // Objetivos de la junta sobre la masa salarial (además de los topes de las reglas).
  const boardWage = (src) =>
    (src?.boardObjectives ?? []).flatMap((o) =>
      (o.measures ?? []).filter((m) => m.unit === "money" && m.kind === "max" && /masa salarial/i.test(String(m.label))).map((m) => ({ m, text: o.text })),
    );
  const prevBoard = sim ? boardWage(before) : [];
  boardWage(real).forEach(({ m, text }, i) => {
    tiles.push(gauge({
      title: "Masa salarial (objetivo de la junta)", current: m.current, limit: m.limit, unit: "money", tip: text ?? "",
      prev: sim ? prevBoard[i]?.m.current ?? 0 : undefined, prevLimit: sim ? prevBoard[i]?.m.limit : undefined,
    }));
  });
  // Sin reglas de dinero o de plantilla, al menos los datos de la partida.
  if (!ids.has("presupuesto") && money?.budget != null) tiles.unshift(infoTile("Presupuesto", formatMoney(Math.max(money.budget, 0))));
  if (!ids.has("jerarquia") && money?.wage != null) tiles.splice(1, 0, infoTile("Salario disponible", `${formatMoney(money.wage)}/sem`));
  if (!ids.has("plantilla") && market.squadSize != null) tiles.push(infoTile("Plantilla", `${market.squadSize} jugadores`));
  if (!tiles.length) return "";
  const bad = tiles.filter((t) => t.includes("gauge-bad")).length;
  const risk = tiles.filter((t) => t.includes("gauge-risk")).length;
  const simHead = simInfo
    ? `<div class="limit-sim-head"><span>${icon("spark", "icon-inline")} Simulación: si fichas a <strong>${escapeHtml(simInfo.names)}</strong>. La parte clara de cada barra es lo que tienes ahora.</span><button type="button" class="btn btn-ghost btn-xs" data-sim-clear>Quitar simulación</button></div>`
    : "";
  return `${simHead}
    <div class="limit-bar-head">
      <span>${sim ? "Limitaciones con los fichajes simulados" : "Limitaciones activas"}${bad ? ` · <span class="limit-count-bad">${bad} incumplida${bad === 1 ? "" : "s"}</span>` : ""}${risk ? ` · <span class="limit-count-risk">${risk} al límite</span>` : ""}</span>
      <a class="link-btn" href="#/section?id=realism">Cambiar reglas</a>
    </div>
    <ul class="gauges">${tiles.join("")}</ul>`;
}

/** Cuántas limitaciones se incumplen: el mismo recuento que enseña la franja del Mercado. */
export function countBrokenLimits(real) {
  return (renderLimitBar(real).match(/class="gauge gauge-bad/g) ?? []).length;
}

/**
 * Avisos (no excluyen) si el jugador supera el dinero disponible o el tope de sueldo.
 * Solo avisan: el precio y el sueldo de la base pueden no ser exactos.
 */
function limitWarnings(player, limits) {
  if (!limits) return [];
  const feas = player.feasibility ?? {};
  const fee = player.isFreeAgent ? 0 : Number(feas.estimatedFee ?? player.value) || 0;
  const wage = Number(player.wage) || 0;
  const out = [];
  if (limits.budget != null && fee > limits.budget) {
    out.push({ key: "budget", text: `Precio por encima de tu ${limits.budgetLabel} (${formatMoney(fee)} de ${formatMoney(Math.max(limits.budget, 0))})` });
  }
  if (limits.wage != null && wage > limits.wage) {
    out.push({ key: "wage", text: `Sueldo por encima de tu tope (${formatMoney(wage)} de ${formatMoney(limits.wage)}/sem)` });
  }
  return out;
}

/**
 * Botón de la preselección (fichajes a punto de firmar). En la propia pestaña «Preselección»
 * sirve para quitarlo; en el resto, para añadirlo o quitarlo.
 */
function shortlistButton(player, ids, scope) {
  if (!ids || !player?.id) return "";
  const id = String(player.id);
  const on = ids.has(id);
  const label = scope === "shortlist" ? "✕ Quitar" : on ? "★ En preselección" : "☆ Preseleccionar";
  const title = on
    ? "Quitar de la preselección (también desaparece del Informe fichaje del Despacho IA)"
    : "Añadir a la preselección de fichajes a punto de firmar (se guarda en la partida y aparece en el Informe fichaje)";
  return `<button type="button" class="shortlist-btn${on ? " is-on" : ""}" data-shortlist="${escapeHtml(id)}" data-reason="${escapeHtml(player.reason ?? "")}" data-last="${escapeHtml(String(player.lastAtClubEdition ?? ""))}" data-joins="${escapeHtml(String(player.joinsClubEdition ?? ""))}" title="${escapeHtml(title)}">${label}</button>`;
}

/** Fila de un jugador que ya es tuyo (aparece en «Buscar jugador»): no tiene sentido valorar su fichaje. */
// «Antes / Ahora» de la preselección: precio o situación que cambió desde el último cambio de mercado.
const CHANGE_MONEY = new Set(["value", "wage", "releaseClause"]);
function changeValue(field, value) {
  if (typeof value === "boolean") return value ? "Sí" : "No";
  if (value === "" || value == null) return "—";
  return CHANGE_MONEY.has(field.key) ? formatMoney(value) : String(value);
}
function renderChange(player) {
  const fields = player.change?.fields ?? [];
  if (!fields.length) return "";
  const since = player.change.since ? ` Desde: ${player.change.since}.` : "";
  return `<span class="table-sub review-change" title="Lo que ha cambiado desde el último cambio de mercado.${escapeHtml(since)}"><strong>Antes / Ahora</strong> · ${fields
    .map((f) => `${escapeHtml(f.label)}: ${escapeHtml(changeValue(f, f.before))} → <strong>${escapeHtml(changeValue(f, f.now))}</strong>`)
    .join(" · ")}</span>`;
}

function renderOwnPlayerRow(player, { shortlistIds = null, scope = "" } = {}) {
  const inShortlist = scope === "shortlist" || shortlistIds?.has(String(player.id));
  return `
    <tr class="row-highlight">
      <td class="cell-player">${playerLink(player)}${inShortlist ? `<span class="table-sub">Ya fichado: puedes quitarlo de la preselección.</span>${shortlistButton(player, shortlistIds ?? new Set([String(player.id)]), "shortlist")}` : ""}</td>
      <td>${escapeHtml(player.nationality || "—")}</td>
      <td>${escapeHtml(player.club)}</td>
      <td>${escapeHtml(player.leagueShort || "—")}</td>
      <td>${positionTags(player.positions)}</td>
      <td>${escapeHtml(String(player.age ?? "—"))}</td>
      <td>${ratingBadge(player.overall)}</td>
      <td>${ratingBadge(player.potential)}</td>
      <td>${formatMoney(player.value)}</td>
      <td>${formatMoney(player.wage)}</td>
      <td>${escapeHtml(player.contract || "—")}</td>
      <td class="cell-verdict"><span class="verdict">Ya en tu plantilla</span></td>
    </tr>`;
}

// Columnas ordenables de las listas del Mercado (misma lógica que el Editor).
const MARKET_SORT = [
  { key: "name", label: "Jugador", type: "text" },
  { key: "nationality", label: "Nacionalidad", type: "text" },
  { key: "club", label: "Club actual", type: "text" },
  { key: "league", label: "Liga", type: "text" },
  { key: "positions", label: "Pos.", type: "position" },
  { key: "age", label: "Edad", type: "number" },
  { key: "overall", label: "MED", type: "number" },
  { key: "potential", label: "POT", type: "number" },
  { key: "fee", label: "Precio est.", type: "number" },
  { key: "wage", label: "Sueldo", type: "number" },
  { key: "contract", label: "Contrato", type: "number" },
  { key: "verdict", label: "Viabilidad", type: "status" },
];
const VERDICT_RANK = { Viable: 3, "Difícil": 2, Improbable: 1 };

function marketSortValue(player, column) {
  const feas = player.feasibility ?? {};
  switch (column.key) {
    case "club":
      return foldText(player.isFreeAgent ? "Agente libre" : player.club);
    case "league":
      return foldText(player.leagueShort ?? "");
    case "fee":
      return player.isFreeAgent ? 0 : Number(feas.estimatedFee ?? player.value) || 0;
    case "verdict":
      return VERDICT_RANK[feas.verdict] ?? 0;
    case "positions":
      return String(player.positions ?? "");
    case "age":
    case "overall":
    case "potential":
    case "wage":
    case "contract":
      return Number(player[column.key]) || 0;
    default:
      return foldText(player[column.key] ?? "");
  }
}

function renderSuggestionTable(
  players,
  { market = null, limits = null, empty = "Sin jugadores.", scope = "suggestions", sort = null, limit = Infinity, shortlistIds = null } = {},
) {
  if (!players.length) return emptyState(empty);
  const rows = orderRows(players, sort, MARKET_SORT, marketSortValue)
    .slice(0, limit)
    .map((player) => {
      if (player.inMySquad) return renderOwnPlayerRow(player, { shortlistIds, scope });
      const feas = player.feasibility ?? {};
      const warnings = limitWarnings(player, limits);
      const warned = new Set(warnings.map((w) => w.key));
      // El aviso con cifras ya cubre estas dos reglas: no se repiten en «Rompe».
      const broken = brokenChallenges(player, market).filter(
        (rule) => !(warned.has("budget") && rule === "Presupuesto usable") && !(warned.has("wage") && rule === "Jerarquía salarial"),
      );
      const source =
        player.customReason ??
        (player.reason === "ex-player"
          ? `Exjugador · estuvo hasta FIFA ${player.lastAtClubEdition}`
          : player.reason === "future-player"
            ? `En la realidad llega en FIFA ${player.joinsClubEdition}`
            : SOURCE_LABEL[player.reason] ?? "");
      const detail = [...(feas.reasons ?? []), ...(feas.notes ?? [])].slice(0, 3).join(" · ");
      return `
        <tr class="${broken.length ? "row-broken" : ""}">
          <td class="cell-player">
            ${playerLink(player)}
            <span class="table-sub">${escapeHtml(source)}</span>
            ${renderChange(player)}
            <span class="row-actions"><span class="signed-slot"><button type="button" class="signed-btn" data-signed="${escapeHtml(player.id)}" data-fee="${escapeHtml(String(player.isFreeAgent ? 0 : feas.estimatedFee ?? player.value ?? 0))}" data-free="${player.isFreeAgent ? "1" : ""}" data-wage="${escapeHtml(String(player.wage ?? 0))}" data-name="${escapeHtml(player.name ?? "")}" title="Apúntalo en tu plantilla (Editor) y descuenta el traspaso del presupuesto y el sueldo del salario disponible">+ Ya lo he fichado</button></span>${shortlistButton(player, shortlistIds, scope)}</span>
          </td>
          <td>${escapeHtml(player.nationality || "—")}</td>
          <td>${escapeHtml(player.isFreeAgent ? "Agente libre" : player.club)}</td>
          <td>${escapeHtml(player.leagueShort || "—")}</td>
          <td>${positionTags(player.positions)}</td>
          <td>${escapeHtml(String(player.age ?? "—"))}</td>
          <td>${ratingBadge(player.overall)}</td>
          <td>${ratingBadge(player.potential)}</td>
          <td>${formatMoney(feas.estimatedFee ?? player.value)}</td>
          <td>${formatMoney(player.wage)}</td>
          <td>${escapeHtml(player.contract || "—")}</td>
          <td class="cell-verdict">
            ${verdictBadge(feas)}${feas.expectedRole ? `<span class="table-sub">Rol: ${escapeHtml(feas.expectedRole)}</span>` : ""}
            ${detail ? `<span class="table-sub">${escapeHtml(detail)}</span>` : ""}
            ${warnings.map((w) => `<span class="table-sub limit-warn" title="Solo es un aviso: el precio y el sueldo de la base de datos pueden no ser exactos.">⚠ ${escapeHtml(w.text)}</span>`).join("")}
            ${broken.length ? `<span class="table-sub broken">Rompe: ${escapeHtml(broken.join(", "))}</span>` : ""}
          </td>
        </tr>`;
    })
    .join("");
  return `
    <div class="table-wrap">
      <table class="data-table" data-sort-scope="${escapeHtml(scope)}">
        <thead><tr>${MARKET_SORT.map((c) => `<th>${sortButton(c, sort)}</th>`).join("")}</tr></thead>
        <tbody>${rows}</tbody>
      </table>
    </div>`;
}

// Ojeador, Director deportivo e Informe de fichaje (antes en el Despacho IA): secciones de Mercado.
// Comparten un único panel del Despacho que se mueve a la sección abierta.
const AI_PANES = { "ai-ojeador": "ojeador", "ai-director": "director", "ai-informe": "informe" };
const aiPane = (id) => `<div class="market-ai" data-ai-slot="${id}">${id === "ai-ojeador" ? `<div id="market-ai-host">${renderAiLabBody()}</div>` : ""}</div>`;

export async function renderRosterTools({ career, params = {} }) {
  return renderSectionShell({
    career,
    title: "Mercado",
    description: "Fichajes con su viabilidad real según el prestigio de tu club, tu presupuesto y tu estructura salarial.",
    defaultPane: AI_PANES[params.pane] || ["suggestions", "special", "shortlist", "search"].includes(params.pane) ? params.pane : "suggestions",
    panes: [
      {
        id: "suggestions",
        label: "Sugerencias",
        content: panel({
          title: "Sugerencias de fichajes",
          sub: "Jugadores que podrías fichar con tu presupuesto, ordenados por viabilidad. Ajusta los filtros y pulsa Buscar.",
          body: `
            <form id="market-filters" class="filter-bar">
              <label>Presupuesto (€)<input id="suggestion-budget" type="number" min="0" step="100000" /></label>
              <label>Sueldo máx. semanal (€)<input id="suggestion-wage" type="number" min="0" step="1000" /></label>
              ${renderPositionFilter("suggest")}
              <label>Nacionalidad<select id="suggestion-nationality"><option value="">Todas</option></select></label>
              <label class="age-range">Edad
                <span class="age-inputs"><input id="suggestion-min-age" type="number" min="14" max="50" placeholder="mín" /><span>a</span><input id="suggestion-max-age" type="number" min="14" max="50" placeholder="máx" /></span>
              </label>
              <span class="nat-priority">
                <label class="check"><input id="nat-priority" type="checkbox" /> Priorizar nacionalidades del club</label>
                <select id="nat-threshold" aria-label="Cuántos compatriotas">
                  <option value="2">con más de 1 jugador</option>
                  <option value="1">con más de 0 jugadores</option>
                </select>
              </span>
              <label class="check"><input id="hide-improbable" type="checkbox" checked /> Ocultar improbables</label>
              <label class="check"><input id="exclude-free-agents" type="checkbox" /> Sin agentes libres</label>
              <button type="submit" class="btn btn-primary">Buscar</button>
            </form>
            <div class="segmented" id="source-tabs">
              <button type="button" class="active" data-source="all">Todos</button>
              <button type="button" data-source="ex">Exjugadores</button>
              <button type="button" data-source="future">Fichajes futuros</button>
              <button type="button" data-source="other">Mercado</button>
            </div>
            <p id="suggestions-status" class="muted small" aria-live="polite"></p>
            <div id="suggestions-root"><div class="skeleton skeleton-block"></div></div>`,
        }),
      },
      {
        id: "special",
        label: "Recomendados",
        content: panel({
          title: "Recomendados",
          sub: "Los 8 que mejor encajan: viabilidad, vínculo con el club, nacionalidades históricas del club y margen de mejora.",
          body: `<div id="special-root"><div class="skeleton skeleton-block"></div></div>`,
        }),
      },
      {
        id: "shortlist",
        label: "Preselección",
        content: `
          ${panel({
            title: "Preselección",
            sub: "Fichajes a punto de firmar. Añádelos con «☆ Preseleccionar» en Sugerencias, Recomendados o Buscar jugador. Son los mismos que evalúa el Informe fichaje del Despacho IA.",
            actions: `
              <button type="button" class="btn btn-primary" data-open-pane="ai-informe">${icon("spark", "icon-inline")} Informe fichaje</button>
              <button type="button" class="btn btn-ghost" id="shortlist-clear">Vaciar</button>`,
            body: `
              <p id="shortlist-status" class="muted small" aria-live="polite"></p>
              <div id="shortlist-root"><div class="skeleton skeleton-block"></div></div>`,
          })}
          ${panel({
            title: "Simular fichajes",
            sub: "Marca una combinación de jugadores de la preselección, ajusta su media, el traspaso y el sueldo, y pulsa «Simular». Las barras de limitaciones de arriba muestran cómo quedarían. No se guarda nada en la partida.",
            cls: "sim-card",
            body: `<div id="sim-root"></div>`,
          })}`,
      },
      {
        id: "search",
        label: "Buscar jugador",
        content: panel({
          title: "Buscar jugador",
          sub: `Cualquier jugador de FIFA ${career.edition} por nombre, club o nacionalidad.`,
          body: `
            <div class="filter-bar">
              <label class="field-grow">Buscar
                <input id="roster-search" type="search" placeholder="Nombre, club o nacionalidad · FIFA ${career.edition}" autocomplete="off" />
              </label>
              <label>Nacionalidad
                <select id="roster-nationality"><option value="">Todas</option></select>
              </label>
              ${renderPositionFilter("search")}
            </div>
            <p id="roster-status" class="muted small" aria-live="polite">Escribe al menos 2 letras o elige una nacionalidad o posición.</p>
            <div id="roster-results"></div>`,
        }),
      },
      { id: "ai-ojeador", label: "Ojeador", badge: "IA", content: aiPane("ai-ojeador") },
      { id: "ai-director", label: "Director deportivo", badge: "IA", content: aiPane("ai-director") },
      { id: "ai-informe", label: "Informe de fichaje", badge: "IA", content: aiPane("ai-informe") },
    ],
  });
}

/**
 * Secciones IA de Mercado: el panel del Despacho (un solo juego de ids) se mueve a la sección
 * abierta y elige la parte correspondiente. Se enlaza la primera vez que se abre una de ellas.
 */
function bindMarketAi({ career, scope, params }) {
  const nav = document.getElementById("section-nav");
  const host = document.getElementById("market-ai-host");
  if (!nav || !host) return;
  let bound = false;
  const show = (paneId) => {
    const tool = AI_PANES[paneId];
    if (!tool) return;
    nav.querySelector(`[data-ai-slot="${paneId}"]`)?.appendChild(host);
    if (!bound) {
      bound = true;
      bindAiLab({ career, scope, params: { tool } });
      return;
    }
    host.querySelector(`.ai-tool[data-tool="${tool}"]`)?.click();
  };
  nav.querySelectorAll("[data-section-pane]").forEach((btn) => btn.addEventListener("click", () => show(btn.getAttribute("data-section-pane"))));
  document.querySelectorAll("[data-open-pane]").forEach((btn) =>
    btn.addEventListener("click", () => nav.querySelector(`[data-section-pane="${btn.getAttribute("data-open-pane")}"]`)?.click()),
  );
  if (AI_PANES[params.pane]) show(params.pane);
}

export function bindRosterTools({ config, career, scope, params = {} }) {
  const root = document.getElementById("suggestions-root");
  if (!assertCareerReady(career, root)) return;
  // Bandeja del despacho: jugadores que no puedes vender y dinero extra que dura solo este mercado.
  loadStoryState(career).then((story) => {
    const parts = scope.isActive() ? storyNoticeParts(story, { where: "Mercado" }) : null;
    if (parts) setViewNotice("story", { tone: "warn", summary: parts.summary, body: parts.body });
  });
  bindSectionNav("section-nav");
  bindMarketAi({ career, scope, params });

  const status = document.getElementById("suggestions-status");
  const specialRoot = document.getElementById("special-root");
  const budgetInput = document.getElementById("suggestion-budget");
  const wageInput = document.getElementById("suggestion-wage");
  // Posiciones: multiselección con AND/OR; se filtra en el servidor (todas las listas).
  const suggestPos = bindPositionFilter(document, "suggest", () => load());
  const hideImprobable = document.getElementById("hide-improbable");
  const excludeFree = document.getElementById("exclude-free-agents");
  const minAgeInput = document.getElementById("suggestion-min-age");
  const maxAgeInput = document.getElementById("suggestion-max-age");
  const natPriority = document.getElementById("nat-priority");
  const natSuggest = document.getElementById("suggestion-nationality");
  const natThreshold = document.getElementById("nat-threshold");
  const natMin = () => (natPriority.checked ? Number(natThreshold.value) || 2 : 0);

  let payload = null;
  let market = null;
  let limits = null;
  // Orden de cada lista (clic en el título). Sugerencias, Recomendados y Buscar jugador son independientes.
  const sorts = { suggestions: { key: null, dir: "desc" }, special: { key: null, dir: "desc" }, search: { key: null, dir: "desc" }, shortlist: { key: null, dir: "desc" } };
  // Preselección de fichajes (se guarda en la partida y la comparte el Despacho IA › Informe fichaje).
  let shortlistIds = new Set();
  let shortlistPlayers = null;
  let lastSearch = null;
  let source = "all";
  let timeline = [];

  const pool = () => {
    if (!payload) return [];
    const buckets = {
      ex: payload.exPlayers ?? [],
      future: payload.futurePlayers ?? [],
      other: payload.otherPlayers ?? [],
    };
    let list = source === "all" ? [...buckets.ex, ...buckets.future, ...buckets.other] : buckets[source];
    if (hideImprobable.checked) list = list.filter((p) => p.feasibility?.verdict !== "Improbable");
    if (excludeFree.checked) list = list.filter((p) => !p.isFreeAgent);
    const seen = new Set();
    list = list.filter((p) => (seen.has(p.id) ? false : seen.add(p.id)));
    const min = natMin();
    if (min) {
      const nats = payload.clubNationalities ?? {};
      const hit = (p) => (nats[p.nationality] ?? 0) >= min;
      // Orden estable: primero los de nacionalidades ya presentes en el club.
      list = [...list.filter(hit), ...list.filter((p) => !hit(p))];
    }
    return list;
  };

  const paint = () => {
    const list = pool();
    root.innerHTML = renderSuggestionTable(list, {
      scope: "suggestions",
      sort: sorts.suggestions,
      limit: 60,
      market,
      limits,
      shortlistIds,
      empty: "Nadie encaja con esos filtros. Sube el presupuesto o desmarca «Ocultar improbables».",
    });
    paintSpecial();
  };

  const paintSpecial = () => {
    if (!payload) return;
    const hist = {};
    let total = 0;
    timeline.forEach((entry) => {
      Object.entries(entry.summary?.nationalityCounts ?? {}).forEach(([nat, n]) => {
        hist[nat] = (hist[nat] ?? 0) + n;
        total += n;
      });
    });
    const verdictScore = { Viable: 40, "Difícil": 15, Improbable: -60 };
    const all = [...(payload.exPlayers ?? []), ...(payload.futurePlayers ?? []), ...(payload.otherPlayers ?? [])];
    const seen = new Set();
    const scored = all
      .filter((p) => (seen.has(p.id) ? false : seen.add(p.id)))
      .map((p) => {
        const ovr = Number(p.overall) || 0;
        const pot = Number(p.potential) || ovr;
        let score = ovr * 2 + (pot - ovr) * 1.5 + (verdictScore[p.feasibility?.verdict] ?? 0);
        if (p.reason === "ex-player") score += 25;
        if (p.reason === "future-player") score += 20;
        if (total && hist[p.nationality]) score += (hist[p.nationality] / total) * 50;
        score -= brokenChallenges(p, market).length * 40;
        return { ...p, score };
      })
      .sort((a, b) => b.score - a.score);

    const perNation = {};
    const picked = [];
    for (const p of scored) {
      if (picked.length >= 8) break;
      const n = p.nationality || "?";
      if ((perNation[n] ?? 0) >= 3) continue;
      perNation[n] = (perNation[n] ?? 0) + 1;
      picked.push(p);
    }
    specialRoot.innerHTML = renderSuggestionTable(picked, { scope: "special", sort: sorts.special, market, limits, shortlistIds, empty: "Sin recomendaciones." });
  };

  const load = async () => {
    root.innerHTML = `<div class="skeleton skeleton-block"></div>`;
    status.textContent = "Buscando exjugadores, fichajes futuros y mercado…";
    const maxValue = Number(budgetInput.value) || null;
    const maxWage = Number(wageInput.value) || null;
    const pos = suggestPos.get();
    const position = pos.positions.join(",") || null;
    try {
      payload = await fetchSigningSuggestions(career.edition, career.team, maxValue, maxWage, 60, position, {
        minAge: Number(minAgeInput.value) || null,
        maxAge: Number(maxAgeInput.value) || null,
        natMin: natMin(),
        nationality: natSuggest.value || null,
        positionMode: pos.mode,
      });
      if (!scope.isActive()) return;
      const c = payload.counts ?? {};
      status.textContent = `${c.exPlayers ?? 0} exjugadores · ${c.futurePlayers ?? 0} fichajes futuros · ${c.otherPlayers ?? 0} de mercado${maxValue ? ` · hasta ${formatMoney(maxValue)}` : ""}`;
      paint();
    } catch (error) {
      if (!scope.isActive()) return;
      root.innerHTML = notice({ tone: "bad", title: "No se pudo buscar", body: `<p>${escapeHtml(error.message)}</p>` });
      status.textContent = "";
    }
  };

  document.getElementById("market-filters").addEventListener("submit", (event) => {
    event.preventDefault();
    load();
  });
  [hideImprobable, excludeFree].forEach((el) => el.addEventListener("change", paint));
  [natPriority, natThreshold, natSuggest].forEach((el) => el.addEventListener("change", load));
  document.querySelectorAll("#source-tabs [data-source]").forEach((btn) =>
    btn.addEventListener("click", () => {
      document.querySelectorAll("#source-tabs [data-source]").forEach((b) => b.classList.toggle("active", b === btn));
      source = btn.getAttribute("data-source");
      paint();
    }),
  );

  // "Ya lo he fichado": registra el fichaje en la plantilla de la partida (Editor), con los mismos
  // campos que «Añadir jugador» del Editor: tipo, traspaso pagado, sueldo, rol y si se descuenta
  // del presupuesto de fichajes y del salario disponible.
  const SIGNED_KINDS = [
    { value: "signing", label: "Traspaso" },
    { value: "loan_in", label: "Cesión de un año (vuelve a su club al acabar la temporada)" },
    { value: "loan_in_2", label: "Cesión de dos años (vuelve al acabar la temporada siguiente)" },
    { value: "free_in", label: "Libre / precontrato" },
  ];
  const SIGNED_ROLES = ["Crucial", "Importante", "Rotación", "Promesa", "Suplente"];
  const closeSignedForm = (formRow) => {
    const btn = formRow?.previousElementSibling?.querySelector("[data-signed]");
    if (btn) {
      btn.disabled = false;
      btn.classList.remove("is-open");
    }
    formRow?.remove();
  };
  const onSigned = (event) => {
    const btn = event.target.closest("[data-signed]");
    const ok = event.target.closest("[data-signed-ok]");
    const cancel = event.target.closest("[data-signed-cancel]");
    if (btn) {
      const row = btn.closest("tr");
      if (!row) return;
      const open = row.nextElementSibling?.classList.contains("signed-row");
      if (open) {
        closeSignedForm(row.nextElementSibling);
        return;
      }
      const free = btn.dataset.free === "1";
      const id = btn.dataset.signed;
      const formRow = document.createElement("tr");
      formRow.className = "signed-row";
      formRow.innerHTML = `
        <td colspan="${row.cells.length}">
          <div class="ed-pending signed-form" data-id="${escapeHtml(id)}" data-fee="${escapeHtml(btn.dataset.fee || "0")}" data-name="${escapeHtml(btn.dataset.name || "")}">
            <div class="ed-pending-head"><span><strong>Fichaje de ${escapeHtml(btn.dataset.name || "")}</strong><small>Se apunta en tu plantilla (Editor) igual que «Añadir jugador».</small></span></div>
            <div class="ed-pending-grid">
              <label class="field"><span>Tipo</span><select class="form-control" data-signed-kind>${SIGNED_KINDS.map((k) => `<option value="${k.value}" ${k.value === (free ? "free_in" : "signing") ? "selected" : ""}>${escapeHtml(k.label)}</option>`).join("")}</select></label>
              <label class="field"><span>Traspaso pagado (€)</span><input class="form-control" type="number" min="0" step="50000" data-signed-fee value="${escapeHtml(free ? "0" : btn.dataset.fee || "0")}" /></label>
              <label class="field"><span>Sueldo (€/semana)</span><input class="form-control" type="number" min="0" step="500" data-signed-wage value="${escapeHtml(btn.dataset.wage || "0")}" /></label>
              <label class="field"><span>Años de contrato</span><input class="form-control" type="number" min="1" max="6" data-signed-years value="3" /></label>
              <label class="field"><span>Rol en el equipo</span><select class="form-control" data-signed-role><option value="">Automático</option>${SIGNED_ROLES.map((r) => `<option value="${r}">${r}</option>`).join("")}</select></label>
            </div>
            <label class="check-inline"><input type="checkbox" data-signed-budget checked /> Descontar el traspaso del presupuesto de fichajes y el sueldo del salario disponible</label>
            <div class="form-actions">
              <button type="button" class="btn btn-primary" data-signed-ok>Confirmar llegada</button>
              <button type="button" class="btn btn-ghost" data-signed-cancel>Cancelar</button>
            </div>
          </div>
        </td>`;
      row.after(formRow);
      btn.classList.add("is-open");
      const kind = formRow.querySelector("[data-signed-kind]");
      const fee = formRow.querySelector("[data-signed-fee]");
      kind.addEventListener("change", () => {
        fee.value = kind.value === "signing" ? btn.dataset.fee || 0 : 0;
      });
      fee.focus();
      return;
    }
    if (cancel) {
      closeSignedForm(cancel.closest(".signed-row"));
      return;
    }
    if (ok) {
      const formRow = ok.closest(".signed-row");
      const form = ok.closest(".signed-form");
      const kindValue = form.querySelector("[data-signed-kind]").value;
      const amount = Math.max(0, Number(form.querySelector("[data-signed-fee]").value) || 0);
      const wageInput = form.querySelector("[data-signed-wage]");
      const wage = wageInput.value !== "" ? Math.max(0, Number(wageInput.value) || 0) : null;
      const adjust = form.querySelector("[data-signed-budget]").checked;
      const twoYears = kindValue === "loan_in_2";
      ok.disabled = true;
      form.querySelector(".broken")?.remove();
      postSquadEditor(career, "add", {
        playerId: form.dataset.id,
        kind: twoYears ? "loan_in" : kindValue,
        loanSeasons: twoYears ? 2 : kindValue === "loan_in" ? 1 : null,
        fee: amount,
        wage,
        squadRole: form.querySelector("[data-signed-role]").value || null,
        contractYears: Number(form.querySelector("[data-signed-years]")?.value) || null,
        adjustBudget: adjust,
      })
        .then((result) => {
          const view = result.view ?? {};
          const budget = view.budget ?? {};
          if (result.warning) toast(escapeHtml(result.warning), "info");
          fetchClubRealism(career.edition, career.team)
            .then((r) => {
              market = r.rules?.market ?? market;
              limits = moneyLimits(r) ?? limits;
              showLimitHints();
              paintLimitBar(r);
            })
            .catch(() => {});
          const inShortlist = Boolean(formRow.closest("#shortlist-root"));
          const slot = formRow.previousElementSibling?.querySelector(".signed-slot");
          if (slot) {
            slot.innerHTML = `<span class="signed-done">✓ En tu plantilla · presupuesto: ${formatMoney(budget.maxTransfer)}${budget.maxWage != null ? ` · salario disponible: ${formatMoney(budget.maxWage)}/sem` : ""}</span>`;
          }
          formRow.remove();
          if (!inShortlist) refreshShortlist();
        })
        .catch((error) => {
          ok.disabled = false;
          ok.closest(".form-actions").insertAdjacentHTML("afterend", `<span class="table-sub broken">${escapeHtml(error.message)}</span>`);
        });
    }
  };
  // Clic en el título de una columna: ordena esa lista (desc → asc → orden original).
  const onSort = (event) => {
    const btn = event.target.closest("[data-sort-scope] [data-sort]");
    if (!btn) return;
    const scope = btn.closest("[data-sort-scope]").getAttribute("data-sort-scope");
    sorts[scope] = nextSort(sorts[scope], btn.getAttribute("data-sort"));
    if (scope === "suggestions") paint();
    else if (scope === "special") paintSpecial();
    else if (scope === "shortlist") paintShortlist();
    else if (lastSearch) renderSearchResults(lastSearch);
  };
  root.addEventListener("click", onSigned);
  root.addEventListener("click", onSort);
  specialRoot.addEventListener("click", onSigned);
  specialRoot.addEventListener("click", onSort);

  // ---- Preselección -------------------------------------------------------------------
  const shortlistRoot = document.getElementById("shortlist-root");
  const shortlistStatus = document.getElementById("shortlist-status");
  const shortlistClear = document.getElementById("shortlist-clear");
  const paintShortlist = () => {
    if (!shortlistPlayers) return;
    const pending = shortlistPlayers.filter((p) => !p.inMySquad).length;
    shortlistStatus.textContent = shortlistPlayers.length
      ? `${shortlistPlayers.length} jugador${shortlistPlayers.length === 1 ? "" : "es"} en la preselección${pending !== shortlistPlayers.length ? ` · ${shortlistPlayers.length - pending} ya fichado${shortlistPlayers.length - pending === 1 ? "" : "s"}` : ""}. Mismos datos que «Buscar jugador»: viabilidad, precio estimado, rol, avisos y reglas que rompería.`
      : "";
    shortlistClear.disabled = !shortlistPlayers.length;
    shortlistRoot.innerHTML = renderSuggestionTable(shortlistPlayers, {
      scope: "shortlist",
      sort: sorts.shortlist,
      market,
      limits,
      shortlistIds,
      empty: "Todavía no has preseleccionado a nadie. Usa «☆ Preseleccionar» en Sugerencias, Recomendados o Buscar jugador.",
    });
    paintSim();
  };

  // ---- Simulador de la preselección ----------------------------------------------------
  const simRoot = document.getElementById("sim-root");
  const simPicked = new Map(); // id -> { kind, overall, fee, wage }
  let simAdjust = true;
  let simBusy = false;
  let simMessage = "";
  let simResult = null;
  const SIM_MAX = 8;
  const simDefaults = (p) => {
    const f = p.feasibility ?? {};
    return {
      kind: p.isFreeAgent ? "free_in" : "signing",
      overall: String(p.overall ?? ""),
      fee: String(p.isFreeAgent ? 0 : f.estimatedFee ?? p.value ?? 0),
      wage: String(p.wage ?? 0),
      years: "3",
    };
  };
  const simKinds = [
    { value: "signing", label: "Traspaso" },
    { value: "loan_in", label: "Cesión" },
    { value: "free_in", label: "Libre / precontrato" },
  ];
  const renderSimSummary = (r) => {
    const b = r.before.squad;
    const a = r.after.squad;
    const arrow = (x, y, fmt = (v) => String(v ?? "—")) => (x === y ? fmt(y) : `${fmt(x)} → <strong>${fmt(y)}</strong>`);
    const money = (v) => (Number(v) > 0 ? formatMoney(v) : Number(v) < 0 ? `−${formatMoney(-v)}` : "0 €");
    const lines = [
      `<li>Media del once ideal: ${arrow(b.best11, a.best11)}</li>`,
      `<li>Jugadores: ${arrow(b.size, a.size)}</li>`,
      `<li>Presupuesto de fichajes: ${arrow(b.maxTransfer, a.maxTransfer, money)}</li>`,
      `<li>Salario disponible: ${arrow(b.maxWage, a.maxWage, (v) => `${money(v)}/sem`)}</li>`,
      `<li>Masa salarial: ${arrow(b.wageBill, a.wageBill, (v) => `${money(v)}/sem`)}</li>`,
    ];
    const broken = r.newlyBroken ?? [];
    const fixed = r.fixed ?? [];
    return `
      <div class="sim-result">
        <ul class="sim-summary">${lines.join("")}</ul>
        ${broken.length ? `<p class="small sim-broken"><strong>Reglas que pasarías a incumplir:</strong> ${broken.map((x) => `${escapeHtml(x.title)} (${escapeHtml(x.text ?? "")})`).join(" · ")}</p>` : `<p class="small sim-ok">No incumplirías ninguna regla nueva.</p>`}
        ${fixed.length ? `<p class="small sim-ok"><strong>Dejarías de incumplir:</strong> ${fixed.map((x) => escapeHtml(x.title)).join(", ")}</p>` : ""}
        ${r.skipped?.length ? `<p class="small muted">No simulados (ya en tu plantilla o fuera de la base): ${escapeHtml(r.skipped.join(", "))}</p>` : ""}
      </div>`;
  };
  function paintSim() {
    if (!simRoot) return;
    const candidates = (shortlistPlayers ?? []).filter((p) => !p.inMySquad);
    const valid = new Set(candidates.map((p) => String(p.id)));
    [...simPicked.keys()].forEach((id) => valid.has(id) || simPicked.delete(id));
    if (!candidates.length) {
      simRoot.innerHTML = `<p class="muted small">Añade jugadores a la preselección para poder simular.</p>`;
      return;
    }
    const rows = candidates
      .map((p) => {
        const id = String(p.id);
        const t = simPicked.get(id);
        const head = `
          <label class="sim-pick ${t ? "is-on" : ""}">
            <input type="checkbox" data-sim-pick="${escapeHtml(id)}" ${t ? "checked" : ""} />
            ${ratingBadge(p.overall)}
            <span><strong>${escapeHtml(p.name ?? "")}</strong> <span class="muted small">${positionTags(p.positions)} · ${escapeHtml(String(p.age ?? "—"))} años · ${escapeHtml(p.isFreeAgent ? "Agente libre" : p.club ?? "")} · ${escapeHtml(p.feasibility?.verdict ?? "")}</span></span>
          </label>`;
        if (!t) return `<li>${head}</li>`;
        return `<li class="is-on">${head}
          <div class="sim-terms" data-sim-terms="${escapeHtml(id)}">
            <label class="field"><span>Tipo</span><select class="form-control" data-sim-field="kind">${simKinds.map((k) => `<option value="${k.value}" ${k.value === t.kind ? "selected" : ""}>${k.label}</option>`).join("")}</select></label>
            <label class="field"><span>Media</span><input class="form-control" type="number" min="1" max="99" data-sim-field="overall" value="${escapeHtml(t.overall)}" /></label>
            <label class="field"><span>Traspaso (€)</span><input class="form-control" type="number" min="0" step="50000" data-sim-field="fee" value="${escapeHtml(t.fee)}" /></label>
            <label class="field"><span>Sueldo (€/semana)</span><input class="form-control" type="number" min="0" step="500" data-sim-field="wage" value="${escapeHtml(t.wage)}" /></label>
            <label class="field"><span>Años de contrato</span><input class="form-control" type="number" min="1" max="6" data-sim-field="years" value="${escapeHtml(t.years ?? "3")}" /></label>
          </div></li>`;
      })
      .join("");
    const n = simPicked.size;
    simRoot.innerHTML = `
      <ul class="sim-list">${rows}</ul>
      <div class="sim-actions">
        <label class="check-inline"><input type="checkbox" data-sim-adjust ${simAdjust ? "checked" : ""} /> Descontar el traspaso del presupuesto y el sueldo del salario disponible</label>
        <button type="button" class="btn btn-primary" data-sim-run ${!n || simBusy ? "disabled" : ""}>${icon("spark", "icon-inline")} ${simBusy ? "Simulando…" : n > 1 ? `Simular ${n} fichajes` : "Simular fichaje"}</button>
        ${simView ? `<button type="button" class="btn btn-ghost" data-sim-clear>Quitar simulación</button>` : ""}
        <span class="muted small" aria-live="polite">${escapeHtml(simMessage || (n ? "" : `Marca hasta ${SIM_MAX} jugadores.`))}</span>
      </div>
      ${simView && simResult ? renderSimSummary(simResult) : ""}`;
  }
  const runSim = async () => {
    if (simBusy || !simPicked.size) return;
    const signings = [...simPicked.entries()].map(([id, t]) => ({
      id,
      kind: t.kind,
      overall: t.overall === "" ? null : Number(t.overall),
      fee: t.fee === "" ? null : Number(t.fee),
      wage: t.wage === "" ? null : Number(t.wage),
      years: t.years === "" || t.years == null ? null : Number(t.years),
    }));
    simBusy = true;
    simMessage = "";
    paintSim();
    try {
      const result = await postMarketSim(career, signings, simAdjust);
      if (!scope.isActive()) return;
      const asReal = (side) => ({ budget: side.budget, boardObjectives: side.boardObjectives, rules: { rules: side.rules, market: side.market } });
      simResult = result;
      simView = {
        after: asReal(result.after),
        before: asReal(result.before),
        figures: {
          budget: result.after.budget,
          market: result.after.market,
          wageBill: result.after.squad?.wageBill,
          broken: countBrokenLimits(asReal(result.after)),
        },
        info: { names: (result.players ?? []).map((p) => p.name).join(", ") },
      };
      paintLimitBar();
      limitBar.scrollIntoView({ behavior: "smooth", block: "start" });
    } catch (error) {
      simMessage = error.message;
    } finally {
      simBusy = false;
      if (scope.isActive()) paintSim();
    }
  };
  simRoot?.addEventListener("change", (event) => {
    const pick = event.target.closest("[data-sim-pick]");
    if (pick) {
      const id = pick.getAttribute("data-sim-pick");
      if (pick.checked) {
        if (simPicked.size >= SIM_MAX) {
          simMessage = `Como mucho ${SIM_MAX} jugadores por simulación.`;
        } else {
          const p = (shortlistPlayers ?? []).find((x) => String(x.id) === id);
          if (p) simPicked.set(id, simDefaults(p));
          simMessage = "";
        }
      } else {
        simPicked.delete(id);
        simMessage = "";
      }
      paintSim();
      return;
    }
    if (event.target.closest("[data-sim-adjust]")) {
      simAdjust = event.target.checked;
      return;
    }
    const field = event.target.closest("[data-sim-field]");
    if (field) {
      const id = field.closest("[data-sim-terms]")?.getAttribute("data-sim-terms");
      const t = simPicked.get(id);
      if (!t) return;
      const key = field.getAttribute("data-sim-field");
      t[key] = field.value;
      if (key === "kind") {
        const p = (shortlistPlayers ?? []).find((x) => String(x.id) === id);
        t.fee = t.kind === "signing" ? String(p?.feasibility?.estimatedFee ?? p?.value ?? 0) : "0";
        paintSim();
      }
    }
  });
  simRoot?.addEventListener("input", (event) => {
    const field = event.target.closest("[data-sim-field]");
    if (!field || field.tagName === "SELECT") return;
    const id = field.closest("[data-sim-terms]")?.getAttribute("data-sim-terms");
    const t = simPicked.get(id);
    if (t) t[field.getAttribute("data-sim-field")] = field.value;
  });
  simRoot?.addEventListener("click", (event) => {
    if (event.target.closest("[data-sim-run]")) runSim();
    else if (event.target.closest("[data-sim-clear]")) {
      simView = null;
      simResult = null;
      paintLimitBar();
      paintSim();
    }
  });
  // Marca o desmarca los botones ☆/★ de todas las listas sin volver a pintarlas.
  const syncShortlistButtons = () => {
    document.querySelectorAll("#roster-results [data-shortlist], #suggestions-root [data-shortlist], #special-root [data-shortlist]").forEach((btn) => {
      const on = shortlistIds.has(btn.dataset.shortlist);
      btn.classList.toggle("is-on", on);
      btn.textContent = on ? "★ En preselección" : "☆ Preseleccionar";
    });
  };
  const applyShortlist = (result) => {
    shortlistPlayers = result.players ?? [];
    shortlistIds = new Set((result.ids ?? shortlistPlayers.map((p) => p.id)).map(String));
    if (!scope.isActive()) return;
    paintShortlist();
    syncShortlistButtons();
  };
  const refreshShortlist = () =>
    fetchShortlist(career)
      .then(applyShortlist)
      .catch((error) => {
        if (scope.isActive()) shortlistRoot.innerHTML = errorState(error.message);
      });
  const onShortlist = (event) => {
    const btn = event.target.closest("[data-shortlist]");
    if (!btn) return;
    const id = btn.dataset.shortlist;
    const remove = shortlistIds.has(id) || btn.closest("#shortlist-root");
    const origin = {
      reason: btn.dataset.reason || null,
      lastAtClubEdition: Number(btn.dataset.last) || null,
      joinsClubEdition: Number(btn.dataset.joins) || null,
    };
    btn.disabled = true;
    updateShortlist(career, remove ? "remove" : "add", id, remove ? null : origin)
      .then(applyShortlist)
      .catch((error) => {
        btn.disabled = false;
        btn.insertAdjacentHTML("afterend", `<span class="table-sub broken">${escapeHtml(error.message)}</span>`);
      });
  };
  [root, specialRoot, shortlistRoot].forEach((el) => el.addEventListener("click", onShortlist));
  shortlistRoot.addEventListener("click", onSigned);
  shortlistRoot.addEventListener("click", onSort);
  // «Vaciar» pide una segunda pulsación en vez de un diálogo del navegador.
  let clearArmed = null;
  shortlistClear.addEventListener("click", () => {
    if (!clearArmed) {
      shortlistClear.textContent = "¿Seguro? Pulsa otra vez";
      clearArmed = window.setTimeout(() => {
        clearArmed = null;
        shortlistClear.textContent = "Vaciar";
      }, 4000);
      return;
    }
    window.clearTimeout(clearArmed);
    clearArmed = null;
    shortlistClear.textContent = "Vaciar";
    updateShortlist(career, "clear").then(applyShortlist).catch(() => {});
  });
  refreshShortlist();

  // Presupuesto y tope salarial de la partida: no filtran (los datos de precio y sueldo pueden
  // estar mal), solo avisan en cada jugador. Los campos quedan como filtro opcional.
  // Franja de avisos arriba, visible en todas las pestañas del Mercado.
  const limitBar = document.createElement("section");
  limitBar.className = "limit-bar";
  limitBar.setAttribute("aria-label", "Limitaciones activas");
  root.closest(".view")?.querySelector(".view-header")?.after(limitBar);
  let currentReal = null;
  let simView = null; // { after, before, info } mientras hay una simulación a la vista
  const paintLimitBar = (real) => {
    if (real) {
      // Datos nuevos de la partida (p. ej. tras «Ya lo he fichado»): la simulación ya no vale.
      currentReal = real;
      simView = null;
    }
    limitBar.classList.toggle("is-sim", Boolean(simView));
    limitBar.innerHTML = simView ? renderLimitBar(simView.after, simView.before, simView.info) : renderLimitBar(currentReal);
    limitBar.hidden = !limitBar.innerHTML.trim();
    // La barra de cifras de arriba enseña también la simulación (null = ya no hay).
    window.dispatchEvent(new CustomEvent("market-sim", { detail: simView?.figures ?? null }));
  };
  limitBar.addEventListener("click", (event) => {
    if (!event.target.closest("[data-sim-clear]")) return;
    simView = null;
    paintLimitBar();
    paintSim();
  });
  limitBar.hidden = true;
  const showLimitHints = () => {
    if (!limits) return;
    budgetInput.placeholder = limits.budget != null ? `Sin filtro · tu ${limits.budgetLabel}: ${formatMoney(Math.max(limits.budget, 0))}` : "Sin filtro";
    wageInput.placeholder = limits.wage != null ? `Sin filtro · tu tope: ${formatMoney(limits.wage)}` : "Sin filtro";
  };
  fetchClubRealism(career.edition, career.team)
    .then((real) => {
      if (!scope.isActive()) return;
      market = real.rules?.market ?? null;
      limits = moneyLimits(real);
      showLimitHints();
      paintLimitBar(real);
      paintShortlist();
    })
    .catch(() => {})
    .finally(() => scope.isActive() && load());

  fetchClubArchive(career.team)
    .then((archive) => {
      timeline = archive.timeline ?? [];
      if (scope.isActive() && payload) paintSpecial();
    })
    .catch(() => {});

  // Buscador libre: texto (sin mayúsculas ni acentos) y/o nacionalidad.
  const input = document.getElementById("roster-search");
  const natSelect = document.getElementById("roster-nationality");
  const searchStatus = document.getElementById("roster-status");
  const results = document.getElementById("roster-results");
  results.addEventListener("click", onSigned);
  results.addEventListener("click", onSort);
  results.addEventListener("click", onShortlist);

  // Primero las nacionalidades que ya tienen representación en tu plantilla.
  fetchNationalities(career.edition, career.team)
    .then((items) => {
      if (!scope.isActive()) return;
      const opt = (n) =>
        `<option value="${escapeHtml(n.name)}">${escapeHtml(n.name)}${n.inSquad ? ` (${n.inSquad} en tu plantilla)` : ""}</option>`;
      const mine = items.filter((n) => n.inSquad);
      const rest = items.filter((n) => !n.inSquad);
      const html = `<option value="">Todas</option>${
        mine.length ? `<optgroup label="En tu plantilla">${mine.map(opt).join("")}</optgroup>` : ""
      }<optgroup label="Resto">${rest.map(opt).join("")}</optgroup>`;
      natSelect.innerHTML = html;
      natSuggest.innerHTML = html;
    })
    .catch(() => {});

  const renderSearchResults = (players) => {
    // Misma tabla que Sugerencias: veredicto, precio estimado, motivos, avisos y reglas que rompería.
    results.innerHTML = players.some((p) => p.feasibility || p.inMySquad)
      ? renderSuggestionTable(
          players.map((p) => ({ ...p, customReason: p.customReason ?? "" })),
          { scope: "search", sort: sorts.search, market, limits, shortlistIds, empty: "Ningún jugador coincide con la búsqueda." },
        )
      : renderPlayerTable(players, { highlightClub: career.team });
  };

  let timer = null;
  let searchSeq = 0; // solo pinta la respuesta de la última búsqueda (una anterior puede llegar tarde)
  const searchPos = bindPositionFilter(document, "search", () => runSearch());
  const runSearch = () => {
    window.clearTimeout(timer);
    const mySeq = ++searchSeq;
    timer = window.setTimeout(() => {
      const q = input.value.trim();
      const nat = natSelect.value;
      const pos = searchPos.get();
      const posText = pos.positions.join(",");
      if (q.length < 2 && !nat && !posText) {
        searchStatus.textContent = "Escribe al menos 2 letras o elige una nacionalidad.";
        results.innerHTML = "";
        return;
      }
      const posWhat = posText ? `posición ${pos.positions.join(pos.mode === "and" ? " y " : " o ")}` : "";
      const what = [q.length >= 2 ? `«${q}»` : "", nat ? `nacionalidad ${nat}` : "", posWhat].filter(Boolean).join(" · ");
      searchStatus.textContent = "Buscando…";
      fetchPlayerSearch(career.edition, q.length >= 2 ? q : "", nat || posText ? 100 : 50, career.team, nat || null, posText || null, pos.mode)
        .then((players) => {
          if (!scope.isActive() || mySeq !== searchSeq) return;
          searchStatus.textContent = `${players.length} resultado${players.length === 1 ? "" : "s"} para ${what} · viabilidad del fichaje para ${career.team}.`;
          lastSearch = players;
          renderSearchResults(players);
        })
        .catch((err) => {
          if (scope.isActive() && mySeq === searchSeq) searchStatus.textContent = err.message || String(err);
        });
    }, 200);
  };
  input.addEventListener("input", runSearch);
  natSelect.addEventListener("change", runSearch);
}
