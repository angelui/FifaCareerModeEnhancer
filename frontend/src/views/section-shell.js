import { isCareerReady } from "../state.js";
import { escapeHtml, icon, ratingBadge, positionTags } from "../ui.js";
import { mountCombobox, renderCombobox } from "../ui/combobox.js";
import { renderSectionNav } from "../ui/section-nav.js";
import { playerLink } from "../ui/player-detail.js";

export function renderSectionShell({
  career,
  title,
  description,
  content,
  panes,
  defaultPane,
  navId = "section-nav",
  origin = null,
  actions = "",
}) {
  const body = panes?.length ? renderSectionNav(panes, defaultPane, navId) : content;
  const inShell = isCareerReady(career) && origin !== "setup" && !window.location.hash.includes("origin=setup");

  const header = `
    <header class="view-header">
      <div class="view-header-text">
        ${inShell ? "" : `<p class="eyebrow">Consulta</p>`}
        <h1 class="view-title">${escapeHtml(title)}</h1>
        ${description ? `<p class="view-description">${escapeHtml(description)}</p>` : ""}
      </div>
      <div class="view-header-side">
        <div class="view-notices" data-view-notices></div>
        ${actions ? `<div class="view-header-actions">${actions}</div>` : ""}
      </div>
    </header>`;

  if (inShell) {
    return `<div class="view">${header}${body}</div>`;
  }

  return `
    <div class="page section-page standalone-page">
      <button type="button" class="btn btn-ghost btn-back" data-nav="setup">
        ${icon("back", "icon-inline")} Volver
      </button>
      <div class="view">${header}${body}</div>
    </div>
  `;
}

/** «1,5 M€», «250 mil €». `decimals` solo afecta a los millones. */
export function formatMoney(value, decimals = 1) {
  const amount = Number(value);
  if (!Number.isFinite(amount) || amount <= 0) return "—";
  if (amount >= 1_000_000) return `${(amount / 1_000_000).toFixed(decimals).replace(".", ",")} M€`;
  if (amount >= 1_000) return `${Math.round(amount / 1_000)} mil €`;
  return `${amount} €`;
}

export function renderStatus(message, variant = "muted") {
  return `<p class="status status-${variant}" aria-live="polite">${escapeHtml(message)}</p>`;
}

export function renderClubPicker({
  idPrefix,
  clubs,
  selectedClub,
  label = "Club",
  placeholder = "Escribe un club y pulsa Enter…",
  hint = "Busca clubes de todas las ediciones.",
  disabled = false,
}) {
  return renderCombobox({
    idPrefix,
    label,
    placeholder,
    hint,
    hintVariant: selectedClub ? "success" : disabled ? "loading" : "info",
    selectedValue: selectedClub,
    disabled,
  });
}

export function bindClubPicker(idPrefix, onChange, { items = [], selectedValue = "", autoSelectSingle = true } = {}) {
  return mountCombobox(idPrefix, {
    items,
    selectedValue,
    onSelect: (value) => onChange(value),
    autoSelectSingle,
  });
}

export function renderPlayerTable(players, { highlightClub } = {}) {
  if (players.length === 0) {
    return `<div class="empty-state">Ningún jugador coincide con la búsqueda.</div>`;
  }

  const rows = players
    .map((player) => {
      const isCurrentClub = highlightClub && player.club === highlightClub;
      return `
        <tr class="${isCurrentClub ? "row-highlight" : ""}">
          <td>
            ${playerLink(player)}
            <span class="table-sub">${escapeHtml(player.fullName)}</span>
          </td>
          <td>${escapeHtml(player.club)}</td>
          <td>${positionTags(player.positions)}</td>
          <td>${escapeHtml(player.nationality || "—")}</td>
          <td>${player.age}</td>
          <td>${ratingBadge(player.overall)}</td>
          <td>${ratingBadge(player.potential)}</td>
          <td>${formatMoney(player.value)}</td>
          <td>${formatMoney(player.wage)}</td>
        </tr>
      `;
    })
    .join("");

  return `
    <div class="table-wrap">
      <table class="data-table">
        <thead>
          <tr>
            <th>Jugador</th>
            <th>Club</th>
            <th>Posición</th>
            <th>Nacionalidad</th>
            <th>Edad</th>
            <th>MED</th>
            <th>POT</th>
            <th>Valor</th>
            <th>Sueldo</th>
          </tr>
        </thead>
        <tbody>${rows}</tbody>
      </table>
    </div>
  `;
}
