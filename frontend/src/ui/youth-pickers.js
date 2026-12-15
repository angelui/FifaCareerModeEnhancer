import { fetchNationalities } from "../api.js";
import { escapeHtml, positionLine } from "../ui.js";
import { mountCombobox, renderCombobox } from "./combobox.js";
import { POSITION_OPTIONS } from "./position-filter.js";

/*
 * Campos para dar de alta un canterano sin errores de escritura:
 * - Nacionalidad: buscador con los países de la edición (los de tu plantilla primero). Solo vale
 *   un país de la lista, así las reglas de extranjeros lo reconocen («Rusia» o «Russia » no).
 * - Posiciones: desplegable con la principal y otro para añadir secundarias como etiquetas.
 * Lo usan la Cantera («Apuntar un juvenil») y el Editor («Subir un canterano creado por el juego»).
 */

export function renderNationalityPicker(idPrefix) {
  return renderCombobox({ idPrefix, label: "Nacionalidad", placeholder: "Busca un país…", hint: "Cargando países…", hintVariant: "loading" });
}

/**
 * Monta el buscador y carga los países. `selected: "top"` deja elegida la nacionalidad más
 * repetida en tu plantilla. Devuelve { get() } → nombre exacto o "" si no hay uno elegido.
 */
export function mountNationalityPicker(idPrefix, career, { selected = "" } = {}) {
  const box = mountCombobox(idPrefix, { items: [], autoSelectSingle: false });
  if (!box) return { get: () => "", typed: () => "", destroy: () => {} };
  box.setStatus = (message, variant = "info") => {
    const status = document.getElementById(`${idPrefix}-status`);
    if (!status) return;
    const text =
      variant === "success" ? `Elegida: ${box.getValue()}` :
      variant === "error" ? "Ningún país coincide; elige uno de la lista." :
      variant === "loading" ? message : "";
    status.textContent = text;
    status.className = `field-hint field-hint-${variant}${variant === "loading" ? " field-hint-with-spinner" : ""}`;
  };
  box.setStatus("Cargando países…", "loading");
  const input = document.getElementById(`${idPrefix}-input`);
  fetchNationalities(Number(career.edition), career.team)
    .then((rows) => {
      const names = rows.map((r) => r.name);
      if (selected === "top") selected = rows.find((r) => r.inSquad)?.name ?? "";
      const items = rows.map((r) => ({ value: r.name, label: r.inSquad ? `${r.name} · ${r.inSquad} en tu plantilla` : r.name }));
      box.updateItems(items, names.includes(selected) ? selected : "", { renderList: false });
      box.setStatus("", "info");
      if (names.includes(selected)) box.setStatus("", "success");
    })
    .catch(() => {
      const status = document.getElementById(`${idPrefix}-status`);
      if (status) {
        status.textContent = "No se pudo cargar la lista de países. Recarga la página.";
        status.className = "field-hint field-hint-error";
      }
    });
  return {
    get: () => box.getValue(),
    typed: () => (input?.value ?? "").trim(),
    destroy: () => box.destroy(),
  };
}

export function renderPositionPicker(id) {
  const opts = POSITION_OPTIONS.map((p) => `<option value="${p}">${p}</option>`).join("");
  return `
    <div class="field youth-pos" data-youth-pos="${escapeHtml(id)}">
      <span>Posición principal</span>
      <select class="form-control" data-youth-pos-main><option value="">Elige…</option>${opts}</select>
      <select class="form-control" data-youth-pos-add aria-label="Añadir otra posición"><option value="">+ Otra posición…</option>${opts}</select>
      <div class="pos-chips" data-youth-pos-chips></div>
    </div>`;
}

/** Enlaza el selector de posiciones. Devuelve { get() } → "ST, LW" (la principal primero) o "". */
export function bindPositionPicker(scope, id) {
  const box = scope.querySelector(`[data-youth-pos="${id}"]`);
  if (!box) return { get: () => "" };
  const main = box.querySelector("[data-youth-pos-main]");
  const add = box.querySelector("[data-youth-pos-add]");
  const chips = box.querySelector("[data-youth-pos-chips]");
  let extra = [];
  const paint = () => {
    extra = extra.filter((p) => p !== main.value);
    chips.innerHTML = extra
      .map((p) => `<span class="pos-chip pos-${positionLine(p) || "none"}">${p}<button type="button" data-youth-pos-remove="${p}" aria-label="Quitar ${p}">×</button></span>`)
      .join("");
  };
  main.addEventListener("change", paint);
  add.addEventListener("change", () => {
    const value = add.value;
    add.value = "";
    if (value && value !== main.value && !extra.includes(value)) extra.push(value);
    paint();
  });
  chips.addEventListener("click", (event) => {
    const btn = event.target.closest("[data-youth-pos-remove]");
    if (!btn) return;
    extra = extra.filter((p) => p !== btn.getAttribute("data-youth-pos-remove"));
    paint();
  });
  return { get: () => (main.value ? [main.value, ...extra].join(", ") : "") };
}

/** Comprueba los dos campos antes de enviar. Devuelve el mensaje de error o "". */
export function youthPickerError(nat, pos) {
  if (!pos.get()) return "Elige la posición principal del canterano.";
  if (!nat.get()) return nat.typed() ? `«${nat.typed()}» no está en la lista: elige la nacionalidad del buscador.` : "Elige la nacionalidad del canterano.";
  return "";
}
