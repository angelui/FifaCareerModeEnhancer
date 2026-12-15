import { escapeHtml, positionLine } from "../ui.js";

// Filtro de posiciones: se añaden de una en una desde un desplegable, quedan como etiquetas,
// y una casilla decide si el jugador debe tener todas (AND) o basta con una (OR).

export const POSITION_OPTIONS = [
  "GK", "CB", "LB", "RB", "LWB", "RWB", "CDM", "CM", "CAM", "LM", "RM",
  "LW", "RW", "LF", "CF", "RF", "ST", "LS", "RS",
];

export function renderPositionFilter(id) {
  return `
    <div class="pos-filter" data-pos-filter="${escapeHtml(id)}">
      <label class="pos-filter-add">Posición
        <select data-pos-add aria-label="Añadir una posición">
          <option value="">Añadir posición…</option>
          ${POSITION_OPTIONS.map((p) => `<option value="${p}">${p}</option>`).join("")}
        </select>
      </label>
      <div class="pos-chips" data-pos-chips></div>
      <label class="check pos-mode"><input type="checkbox" data-pos-and />
        <span data-pos-mode-label>OR · basta con una</span></label>
    </div>`;
}

/** Enlaza el filtro de `id` dentro de `scope`. Devuelve { get() } con { positions, mode }. */
export function bindPositionFilter(scope, id, onChange) {
  const box = scope.querySelector(`[data-pos-filter="${id}"]`);
  const state = { positions: [], and: false };
  if (!box) return { get: () => ({ positions: [], mode: "or" }) };
  const chips = box.querySelector("[data-pos-chips]");
  const andBox = box.querySelector("[data-pos-and]");
  const modeLabel = box.querySelector("[data-pos-mode-label]");

  const paintChips = () => {
    chips.innerHTML = state.positions
      .map((p) => `<span class="pos-chip pos-${positionLine(p) || "none"}">${p}<button type="button" data-pos-remove="${p}" aria-label="Quitar ${p}">×</button></span>`)
      .join("");
  };

  box.querySelector("[data-pos-add]").addEventListener("change", (event) => {
    const value = event.target.value;
    event.target.value = "";
    if (!value || state.positions.includes(value)) return;
    state.positions.push(value);
    paintChips();
    onChange();
  });

  chips.addEventListener("click", (event) => {
    const btn = event.target.closest("[data-pos-remove]");
    if (!btn) return;
    state.positions = state.positions.filter((p) => p !== btn.getAttribute("data-pos-remove"));
    paintChips();
    onChange();
  });

  andBox.addEventListener("change", () => {
    state.and = andBox.checked;
    modeLabel.textContent = state.and ? "AND · deben tener todas" : "OR · basta con una";
    onChange();
  });

  return {
    get: () => ({ positions: [...state.positions], mode: state.and ? "and" : "or" }),
  };
}
