/* Mapa de rivales cercanos: contorno del país (y vecinos) con cada club en sus coordenadas.
   Las etiquetas se colocan con un algoritmo anti-solape; si una etiqueta no cabe junto a su punto,
   se desplaza y se une con una línea guía. */
import { escapeHtml } from "../ui.js";

const W = 860;
const H = 520;
const PAD = 70;
const LABEL_H = 20;

let outlinePromise = null;
function loadOutline() {
  outlinePromise ??= import("../data/world-outline.json").then((m) => m.default ?? m);
  return outlinePromise;
}

function shorten(name, max = 24) {
  const text = String(name ?? "");
  return text.length > max ? `${text.slice(0, max - 1)}…` : text;
}

function intersects(a, b, gap = 2) {
  return a.x < b.x + b.w + gap && a.x + a.w + gap > b.x && a.y < b.y + b.h + gap && a.y + a.h + gap > b.y;
}

function buildProjection(points) {
  const lats = points.map((p) => p.lat);
  const lons = points.map((p) => p.lon);
  let minLat = Math.min(...lats);
  let maxLat = Math.max(...lats);
  let minLon = Math.min(...lons);
  let maxLon = Math.max(...lons);
  const midLat = (minLat + maxLat) / 2;
  const k = Math.cos((midLat * Math.PI) / 180) || 1;
  // Un mínimo de zona visible para que un par de clubes de la misma ciudad no hagan zoom absurdo.
  const minSpan = 2.2;
  if (maxLat - minLat < minSpan) {
    const c = (maxLat + minLat) / 2;
    minLat = c - minSpan / 2;
    maxLat = c + minSpan / 2;
  }
  if ((maxLon - minLon) * k < minSpan) {
    const c = (maxLon + minLon) / 2;
    minLon = c - minSpan / (2 * k);
    maxLon = c + minSpan / (2 * k);
  }
  const spanX = (maxLon - minLon) * k;
  const spanY = maxLat - minLat;
  const scale = Math.min((W - PAD * 2) / spanX, (H - PAD * 2) / spanY);
  const offX = (W - spanX * scale) / 2;
  const offY = (H - spanY * scale) / 2;
  const project = (lat, lon) => ({
    x: offX + (lon - minLon) * k * scale,
    y: offY + (maxLat - lat) * scale,
  });
  const view = {
    minLon: minLon - (offX + 40) / (k * scale),
    maxLon: maxLon + (offX + 40) / (k * scale),
    minLat: minLat - (offY + 40) / scale,
    maxLat: maxLat + (offY + 40) / scale,
  };
  return { project, view };
}

function outlinePath(rings, project, view) {
  const parts = [];
  for (const ring of rings) {
    let rMinLon = Infinity;
    let rMaxLon = -Infinity;
    let rMinLat = Infinity;
    let rMaxLat = -Infinity;
    for (let i = 0; i < ring.length; i += 2) {
      rMinLon = Math.min(rMinLon, ring[i]);
      rMaxLon = Math.max(rMaxLon, ring[i]);
      rMinLat = Math.min(rMinLat, ring[i + 1]);
      rMaxLat = Math.max(rMaxLat, ring[i + 1]);
    }
    if (rMaxLon < view.minLon || rMinLon > view.maxLon || rMaxLat < view.minLat || rMinLat > view.maxLat) continue;
    let d = "";
    for (let i = 0; i < ring.length; i += 2) {
      const p = project(ring[i + 1], ring[i]);
      d += `${i === 0 ? "M" : "L"}${p.x.toFixed(1)},${p.y.toFixed(1)}`;
    }
    parts.push(`${d}Z`);
  }
  return parts.join("");
}

/** Separa puntos casi coincidentes (clubes de la misma ciudad) en un pequeño círculo. */
function spreadDots(items) {
  const MIN = 9;
  const groups = [];
  for (const item of items) {
    const group = groups.find((g) => Math.hypot(g.cx - item.x, g.cy - item.y) < MIN);
    if (group) {
      group.items.push(item);
      group.cx = group.items.reduce((s, i) => s + i.x, 0) / group.items.length;
      group.cy = group.items.reduce((s, i) => s + i.y, 0) / group.items.length;
    } else {
      groups.push({ cx: item.x, cy: item.y, items: [item] });
    }
  }
  for (const group of groups) {
    if (group.items.length < 2) continue;
    const radius = 5 + group.items.length * 1.6;
    group.items.forEach((item, i) => {
      const angle = (Math.PI * 2 * i) / group.items.length - Math.PI / 2;
      item.ax = item.x; // posición real del grupo, para referencia
      item.x = group.cx + Math.cos(angle) * radius;
      item.y = group.cy + Math.sin(angle) * radius;
    });
  }
}

function placeLabels(items) {
  const placed = [];
  const dots = items.map((i) => ({ x: i.x - 6, y: i.y - 6, w: 12, h: 12 }));
  // El propio club y los más cercanos se colocan primero y se quedan con el mejor sitio.
  const ordered = [...items].sort((a, b) => (b.isOwn ? 1 : 0) - (a.isOwn ? 1 : 0) || a.order - b.order);
  const radii = [0, 12, 26, 44, 66, 92, 124, 160];
  for (const item of ordered) {
    const w = Math.max(40, item.text.length * 6.3 + 14 + (item.rating != null ? 26 : 0));
    const h = LABEL_H;
    let best = null;
    search: for (const r of radii) {
      const steps = r === 0 ? 8 : 16;
      for (let s = 0; s < steps; s++) {
        // Se prefieren derecha, izquierda, arriba y abajo antes que las diagonales.
        const angle = (Math.PI * 2 * ((s * 5) % steps)) / steps;
        const dist = r + 9;
        const cx = item.x + Math.cos(angle) * (dist + (Math.abs(Math.cos(angle)) * w) / 2);
        const cy = item.y + Math.sin(angle) * (dist + (Math.abs(Math.sin(angle)) * h) / 2);
        const box = { x: cx - w / 2, y: cy - h / 2, w, h };
        if (box.x < 4 || box.y < 4 || box.x + w > W - 4 || box.y + h > H - 4) continue;
        if (placed.some((p) => intersects(box, p))) continue;
        if (dots.some((d, i) => items[i] !== item && intersects(box, d, 0))) continue;
        if (intersects(box, { x: item.x - 6, y: item.y - 6, w: 12, h: 12 }, 0)) continue;
        best = box;
        break search;
      }
    }
    // Último recurso: se coloca igualmente (a la derecha) para no perder el club.
    best ??= { x: Math.min(W - w - 4, item.x + 9), y: Math.min(H - h - 4, Math.max(4, item.y - h / 2)), w, h };
    placed.push(best);
    item.box = best;
  }
}

const COLORS = { own: "#f5b301", rival: "#ef4b3a", top: "#8b5cf6", other: "#2fc98a" };

function tipHtml(item) {
  const rows = [];
  if (item.city) rows.push(`<span>📍 ${escapeHtml(item.city)}${item.km != null ? ` · ${escapeHtml(String(item.km))} km` : ""}</span>`);
  if (item.rating != null) rows.push(`<span>Media del once: <b>${escapeHtml(String(item.rating))}</b></span>`);
  if (item.topPlayer) rows.push(`<span>Figura: ${escapeHtml(item.topPlayer)}</span>`);
  const tags = [item.isOwn ? "Tu club" : "", item.rival ? "Rival" : "", item.top ? "Grande" : ""].filter(Boolean);
  if (tags.length) rows.push(`<span class="rm-tip-tags">${tags.map((t) => `<em>${t}</em>`).join("")}</span>`);
  return `<strong>${escapeHtml(item.name)}</strong>${rows.join("")}`;
}

export async function renderRivalMap(hints, own) {
  const located = hints.filter((h) => Number.isFinite(h.lat) && Number.isFinite(h.lon));
  if (!located.length || !Number.isFinite(own?.lat) || !Number.isFinite(own?.lon)) {
    return `<p class="muted small rival-map-empty">No hay coordenadas suficientes para dibujar el mapa.</p>`;
  }
  const rings = await loadOutline();
  const points = [{ lat: own.lat, lon: own.lon }, ...located.map((h) => ({ lat: h.lat, lon: h.lon }))];
  const { project, view } = buildProjection(points);

  const rate = (h) => h.best11Overall ?? h.avgOverall ?? null;
  const items = [
    {
      name: own.club,
      text: shorten(own.club, 20),
      isOwn: true,
      order: -1,
      ...project(own.lat, own.lon),
      city: own.city,
      rating: rate(own),
      topPlayer: own.topPlayer,
    },
    ...located.map((h, i) => ({
      name: h.club,
      text: shorten(h.club, 20),
      isOwn: false,
      order: i,
      ...project(h.lat, h.lon),
      city: h.city,
      km: h.distanceKm,
      rating: rate(h),
      topPlayer: h.topPlayer,
      rival: Boolean(h.isRival ?? h.isRivalry),
      top: Boolean(h.isTopSide),
    })),
  ];
  spreadDots(items);
  placeLabels(items);

  const land = outlinePath(rings, project, view);
  const marks = items
    .map((item) => {
      const b = item.box;
      const lx = Math.min(Math.max(item.x, b.x), b.x + b.w);
      const ly = Math.min(Math.max(item.y, b.y), b.y + b.h);
      const far = Math.hypot(lx - item.x, ly - item.y) > 10;
      const color = item.isOwn ? COLORS.own : item.rival ? COLORS.rival : item.top ? COLORS.top : COLORS.other;
      const hasRating = item.rating != null;
      return `
        <g class="rm-club${item.isOwn ? " rm-own" : ""}">
          ${far ? `<line class="rm-leader" stroke="${color}" x1="${item.x.toFixed(1)}" y1="${item.y.toFixed(1)}" x2="${lx.toFixed(1)}" y2="${ly.toFixed(1)}" />` : ""}
          <circle class="rm-halo" fill="${color}" cx="${item.x.toFixed(1)}" cy="${item.y.toFixed(1)}" r="${item.isOwn ? 13 : 9}" />
          <circle class="rm-dot" fill="${color}" cx="${item.x.toFixed(1)}" cy="${item.y.toFixed(1)}" r="${item.isOwn ? 6.5 : 4.8}" />
          <g class="rm-name" data-tip="${escapeHtml(tipHtml(item))}">
            <rect class="rm-label-bg" stroke="${color}" x="${b.x.toFixed(1)}" y="${b.y.toFixed(1)}" width="${b.w.toFixed(1)}" height="${b.h}" rx="${b.h / 2}" />
            ${hasRating ? `<rect x="${(b.x + 2).toFixed(1)}" y="${(b.y + 2).toFixed(1)}" width="22" height="${b.h - 4}" rx="${(b.h - 4) / 2}" fill="${color}" /><text class="rm-rating" x="${(b.x + 13).toFixed(1)}" y="${(b.y + b.h / 2 + 3.8).toFixed(1)}" text-anchor="middle">${escapeHtml(String(item.rating))}</text>` : ""}
            <text class="rm-label" x="${(b.x + (hasRating ? 29 : 8)).toFixed(1)}" y="${(b.y + b.h / 2 + 4).toFixed(1)}">${escapeHtml(item.text)}</text>
          </g>
        </g>`;
    })
    .join("");

  return `
    <div class="rm-stage">
      <svg class="rival-map-svg" viewBox="0 0 ${W} ${H}" role="img" aria-label="Mapa de clubes cercanos">
        <defs>
          <radialGradient id="rm-sea-grad" cx="50%" cy="45%" r="75%"><stop offset="0%" stop-color="#1b3a52" /><stop offset="100%" stop-color="#0d1e2d" /></radialGradient>
          <linearGradient id="rm-land-grad" x1="0" y1="0" x2="1" y2="1"><stop offset="0%" stop-color="#3b4f5c" /><stop offset="100%" stop-color="#2a3b46" /></linearGradient>
          <pattern id="rm-grid" width="43" height="43" patternUnits="userSpaceOnUse"><path d="M43 0H0V43" fill="none" stroke="#ffffff" stroke-opacity=".05" /></pattern>
          <filter id="rm-shadow" x="-5%" y="-5%" width="110%" height="110%"><feDropShadow dx="0" dy="2" stdDeviation="3" flood-color="#000" flood-opacity=".45" /></filter>
        </defs>
        <rect class="rm-sea" width="${W}" height="${H}" fill="url(#rm-sea-grad)" />
        <rect width="${W}" height="${H}" fill="url(#rm-grid)" />
        <path class="rm-land" d="${land}" fill="url(#rm-land-grad)" filter="url(#rm-shadow)" />
        ${marks}
      </svg>
      <div class="rm-tip" hidden></div>
    </div>
    <p class="muted small rival-map-legend">
      <span class="rm-key" style="background:${COLORS.own}"></span> Tu club
      <span class="rm-key" style="background:${COLORS.rival}"></span> Rival
      <span class="rm-key" style="background:${COLORS.top}"></span> Grande
      <span class="rm-key" style="background:${COLORS.other}"></span> Otro
      <span>· El número es la media del once. Pasa el ratón por el nombre para ver más.</span>
    </p>`;
}

/** Tooltip HTML que sigue al ratón cuando se pasa por el nombre de un club. */
export function bindRivalMapTooltip(root) {
  const stage = root.querySelector(".rm-stage");
  const tip = root.querySelector(".rm-tip");
  if (!stage || !tip) return;
  const move = (event) => {
    const rect = stage.getBoundingClientRect();
    const x = Math.min(event.clientX - rect.left + 14, rect.width - tip.offsetWidth - 6);
    const flip = event.clientY - rect.top + tip.offsetHeight + 20 > rect.height;
    const y = flip ? event.clientY - rect.top - tip.offsetHeight - 12 : event.clientY - rect.top + 16;
    tip.style.left = `${Math.max(4, x)}px`;
    tip.style.top = `${Math.max(4, y)}px`;
  };
  stage.querySelectorAll(".rm-name").forEach((el) => {
    el.addEventListener("mouseenter", (event) => {
      tip.innerHTML = el.getAttribute("data-tip");
      tip.hidden = false;
      move(event);
    });
    el.addEventListener("mousemove", move);
    el.addEventListener("mouseleave", () => {
      tip.hidden = true;
    });
  });
}
