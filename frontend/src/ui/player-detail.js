// Ficha de jugador: al hacer clic en cualquier elemento con data-player-detail="<sofifa_id>"
// se abre un panel con sus atributos (del CSV de la edición) y sus datos de contrato.
import { fetchPlayerDetail } from "../api.js";
import { loadCareer } from "../state.js";
import { escapeHtml, positionTag, ratingBadge, ratingClass, stars } from "../ui.js";
import { formatMoney } from "../views/section-shell.js";

// Datos que ya conoce la vista (pueden venir de la plantilla editada: edad, contrato, club...).
const knownPlayers = new Map();
let bound = false;
let openSeq = 0;

export function rememberPlayers(players) {
  for (const player of players ?? []) {
    if (player?.id) knownPlayers.set(String(player.id), player);
  }
}

/** Nombre clicable que abre la ficha. */
export function playerLink(player, label = player?.name) {
  const text = escapeHtml(label ?? "—");
  if (!player?.id) return `<strong>${text}</strong>`;
  rememberPlayers([player]);
  return `<button type="button" class="player-link" data-player-detail="${escapeHtml(String(player.id))}" title="Ver atributos y datos">${text}</button>`;
}

const FOOT = { Right: "Diestro", Left: "Zurdo" };
const WORK = { High: "Alto", Medium: "Medio", Low: "Bajo" };
const BODY = { Lean: "Delgado", Normal: "Normal", Stocky: "Robusto" };

function workRate(value) {
  if (!value) return "—";
  const [att, def] = value.split("/").map((v) => WORK[v.trim()] ?? v.trim());
  return `Ataque ${att} · Defensa ${def ?? "—"}`;
}

function attrBar(label, value) {
  const num = Number(value);
  const has = Number.isFinite(num) && value !== null;
  return `
    <div class="pd-attr">
      <span class="pd-attr-label">${escapeHtml(label)}</span>
      <span class="pd-attr-bar"><span class="${has ? ratingClass(num) : "rt-none"}" style="width:${has ? Math.max(0, Math.min(99, num)) : 0}%"></span></span>
      <span class="pd-attr-value ${has ? ratingClass(num) : ""}">${has ? num : "—"}</span>
    </div>`;
}

function fact(label, value) {
  return `<div class="pd-fact"><span>${escapeHtml(label)}</span><strong>${value || "—"}</strong></div>`;
}

function formatDate(value) {
  const match = /^(\d{4})-(\d{2})-(\d{2})/.exec(String(value ?? ""));
  return match ? `${match[3]}/${match[2]}/${match[1]}` : String(value ?? "");
}

function contractYear(value) {
  const year = Number(String(value ?? "").slice(0, 4));
  return Number.isFinite(year) && year > 1900 ? year : null;
}

/** Aviso de la ficha: los atributos son los iniciales del juego y cuánto ha cambiado la media en la partida. */
function baseNotice(detail, known, edition) {
  const base = Number(detail.overall);
  if (!base) return "";
  const now = Number(known?.overall);
  const diff = now ? now - base : 0;
  const change = diff
    ? `<span>Ahora ${ratingBadge(now)}</span><strong class="${diff > 0 ? "pd-up" : "pd-down"}">${diff > 0 ? "▲ Ha subido" : "▼ Ha bajado"} ${Math.abs(diff)} ${Math.abs(diff) === 1 ? "punto" : "puntos"}</strong>`
    : now
      ? `<span>Sigue igual en tu partida</span>`
      : "";
  const why = diff ? `No incluyen lo que ha ${diff > 0 ? "mejorado" : "empeorado"} en tu partida.` : "No incluyen la progresión de tu partida.";
  return `
    <div class="pd-base" role="note">
      <p><strong>Atributos base de FIFA ${escapeHtml(String(edition))}.</strong> ${why}</p>
      <div class="pd-base-row"><span>Media inicial ${ratingBadge(base)}</span>${change}</div>
    </div>`;
}

function renderDetail(detail, known, edition) {
  // Lo que ya muestra la vista (partida editada) manda sobre el CSV original.
  const p = { ...detail };
  if (known) {
    for (const key of ["name", "fullName", "club", "overall", "potential", "value", "wage", "age", "contract", "nationality", "releaseClause"]) {
      if (known[key] !== undefined && known[key] !== null && known[key] !== "" && known[key] !== 0) p[key] = known[key];
    }
    if (known.isFreeAgent) p.club = "Agente libre";
  }
  const positions = Array.isArray(p.positions) ? p.positions : String(known?.positions ?? "").split(",").map((v) => v.trim()).filter(Boolean);
  const ratings = Object.entries(detail.positionRatings ?? {});
  const bestRatings = ratings.sort((a, b) => b[1] - a[1]).slice(0, 8);

  return `
    <header class="pd-head">
      <div class="pd-head-rating">${ratingBadge(p.overall, { size: "lg" })}<span class="pd-pot">POT ${ratingBadge(p.potential)}</span></div>
      <div class="pd-head-main">
        <h3 id="pd-title">${escapeHtml(p.name || "—")}</h3>
        <p class="table-sub">${escapeHtml(p.fullName || "")}</p>
        <div class="pd-chips">
          ${positions.map((pos, i) => positionTag(pos, `pd-chip${i === 0 ? " pd-chip-main" : ""}`)).join("")}
          <span class="pd-chip">${escapeHtml(p.nationality || "—")}</span>
          <span class="pd-chip">${escapeHtml(p.club || "—")}</span>
        </div>
      </div>
      <button type="button" class="btn btn-ghost btn-xs pd-close" data-pd-close aria-label="Cerrar">✕</button>
    </header>

    ${baseNotice(detail, known, edition)}
    <div class="pd-main-stats${detail.isGoalkeeper ? " is-goalkeeper" : ""}">
      ${(detail.mainStats ?? [])
        .map((s) => `<div class="pd-main-stat"><span class="${s.value != null ? ratingClass(s.value) : ""}">${s.value ?? "—"}</span><small>${escapeHtml(s.label)}</small></div>`)
        .join("")}
    </div>

    <div class="pd-columns">
      <section class="pd-block">
        <h4>Datos personales</h4>
        ${fact("Edad", p.age ? `${escapeHtml(String(p.age))} años` : "")}
        ${fact("Nacimiento", escapeHtml(formatDate(p.dob)))}
        ${fact("Altura / peso", detail.heightCm ? `${detail.heightCm} cm · ${detail.weightKg ?? "—"} kg` : "")}
        ${fact("Pie", escapeHtml(FOOT[p.preferredFoot] ?? p.preferredFoot ?? ""))}
        ${fact("Pie malo", detail.weakFoot ? stars(detail.weakFoot) : "")}
        ${fact("Filigranas", detail.skillMoves ? stars(detail.skillMoves) : "")}
        ${fact("Reputación int.", p.reputation ? stars(p.reputation) : "")}
        ${fact("Ritmo de trabajo", escapeHtml(workRate(detail.workRate)))}
        ${fact("Complexión", escapeHtml(BODY[detail.bodyType] ?? detail.bodyType ?? ""))}
      </section>
      <section class="pd-block">
        <h4>Contrato y mercado</h4>
        ${fact("Club", escapeHtml(p.club || ""))}
        ${fact("Dorsal / posición", detail.jerseyNumber ? `${escapeHtml(detail.jerseyNumber)} · ${escapeHtml(detail.teamPosition || "—")}` : "")}
        ${fact("Contrato hasta", escapeHtml(contractYear(p.contract) ?? p.contract ?? ""))}
        ${fact("En el club desde", escapeHtml(formatDate(detail.joined)))}
        ${detail.loanedFrom ? fact("Cedido por", escapeHtml(detail.loanedFrom)) : ""}
        ${fact("Valor", formatMoney(p.value))}
        ${fact("Sueldo", formatMoney(p.wage))}
        ${fact("Cláusula", p.releaseClause ? formatMoney(p.releaseClause) : "")}
        ${detail.nationPosition ? fact("Selección", escapeHtml(detail.nationPosition)) : ""}
      </section>
    </div>

    <h4 class="pd-section-title">Atributos base</h4>
    <div class="pd-groups">
      ${[...(detail.attributeGroups ?? [])]
        .sort((a, b) => (detail.isGoalkeeper ? (b.label === "Portero") - (a.label === "Portero") : 0)) // en un portero, lo suyo primero
        .filter((g) => !(g.label === "Portero" && !detail.isGoalkeeper) || g.attributes.some((a) => a.value >= 40))
        .map((g) => `<section class="pd-block pd-group"><h5>${escapeHtml(g.label)}</h5>${g.attributes.map((a) => attrBar(a.label, a.value)).join("")}</section>`)
        .join("")}
    </div>

    ${
      bestRatings.length
        ? `<h4 class="pd-section-title">Media base por posición</h4>
           <div class="pd-pos-ratings">${bestRatings.map(([pos, val]) => `<span class="pd-chip">${positionTag(pos)} ${ratingBadge(val)}</span>`).join("")}</div>`
        : ""
    }
    ${
      detail.traits?.length || detail.tags?.length
        ? `<h4 class="pd-section-title">Rasgos y especialidades</h4>
           <div class="pd-chips">
             ${(detail.tags ?? []).map((t) => `<span class="pd-chip pd-chip-main">${escapeHtml(t)}</span>`).join("")}
             ${(detail.traits ?? []).map((t) => `<span class="pd-chip">${escapeHtml(t)}</span>`).join("")}
           </div>`
        : ""
    }
    <p class="form-hint pd-source">Datos de FIFA ${escapeHtml(String(edition))}.</p>`;
}

function renderFallback(known, message) {
  return `
    <header class="pd-head">
      <div class="pd-head-rating">${ratingBadge(known?.overall, { size: "lg" })}</div>
      <div class="pd-head-main">
        <h3 id="pd-title">${escapeHtml(known?.name || "Jugador")}</h3>
        <p class="table-sub">${escapeHtml([known?.positions, known?.nationality, known?.club].filter(Boolean).join(" · "))}</p>
      </div>
      <button type="button" class="btn btn-ghost btn-xs pd-close" data-pd-close aria-label="Cerrar">✕</button>
    </header>
    <div class="pd-columns"><section class="pd-block">
      ${fact("Edad", known?.age ? `${escapeHtml(String(known.age))} años` : "")}
      ${fact("Valor", formatMoney(known?.value))}
      ${fact("Sueldo", formatMoney(known?.wage))}
      ${fact("Contrato hasta", escapeHtml(known?.contract || ""))}
    </section></div>
    <p class="form-hint">${escapeHtml(message)}</p>`;
}

function close() {
  document.getElementById("player-detail-overlay")?.remove();
  document.body.classList.remove("app-dialog-open");
  document.documentElement.classList.remove("sheet-docked");
  document.removeEventListener("keydown", onKey);
}

function onKey(event) {
  if (event.key === "Escape") close();
}

export async function openPlayerDetail(playerId) {
  close();
  const seq = ++openSeq;
  const known = knownPlayers.get(String(playerId)) ?? null;
  const career = loadCareer();
  const edition = career?.edition;

  const overlay = document.createElement("div");
  overlay.id = "player-detail-overlay";
  overlay.className = "app-dialog-overlay";
  overlay.innerHTML = `<div class="app-dialog player-detail" role="dialog" aria-modal="${window.matchMedia("(min-width: 1000px)").matches ? "false" : "true"}" aria-labelledby="pd-title"><div class="pd-body"><p class="form-hint">Cargando ficha de ${escapeHtml(known?.name ?? "jugador")}…</p></div></div>`;
  overlay.addEventListener("click", (event) => {
    if (event.target === overlay || event.target.closest("[data-pd-close]")) close();
  });
  document.body.appendChild(overlay);
  document.body.classList.add("app-dialog-open");
  // En escritorio la ficha va acoplada a la derecha y se puede seguir usando la pantalla (everyday-tools.css).
  document.documentElement.classList.add("sheet-docked");
  document.addEventListener("keydown", onKey);

  const body = overlay.querySelector(".pd-body");
  if (!edition) {
    body.innerHTML = renderFallback(known, "Elige una partida para ver los atributos.");
    return;
  }
  try {
    const detail = await fetchPlayerDetail(edition, playerId);
    if (seq !== openSeq) return;
    body.innerHTML = renderDetail(detail, known, edition);
  } catch (error) {
    if (seq !== openSeq) return;
    const created = /^(youth|fict)-/.test(String(playerId));
    body.innerHTML = renderFallback(known, created ? `Sin atributos base: se creó en tu partida y no existe en FIFA ${edition}.` : `No hay atributos de este jugador en FIFA ${edition} (${error.message}).`);
  }
}

/** Se llama una vez al arrancar: cualquier [data-player-detail] de la app abre la ficha. */
export function initPlayerDetail() {
  if (bound) return;
  bound = true;
  document.addEventListener("click", (event) => {
    const trigger = event.target.closest?.("[data-player-detail]");
    if (!trigger) return;
    event.preventDefault();
    openPlayerDetail(trigger.dataset.playerDetail);
  });
}
