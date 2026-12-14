/* =====================================================================================
   Mapa del club · escena ilustrada en SVG (sin recursos externos)
   Una "ciudad deportiva" vista en 2,5D con un edificio reconocible por sección.
   Todo se dibuja aquí con formas, degradados y filtros; nada se descarga.
   ===================================================================================== */

const W = 1600;
const H = 1000;
const DX = 0.62; // proyección oblicua: cuánto se desplaza la profundidad en x
const DY = -0.36; // …y en y

const r = (n) => Math.round(n * 10) / 10;
const pts = (list) => list.map(([x, y]) => `${r(x)},${r(y)}`).join(" ");
const esc = (v) =>
  String(v).replaceAll("&", "&amp;").replaceAll("<", "&lt;").replaceAll(">", "&gt;").replaceAll('"', "&quot;");

function mulberry32(seed) {
  return () => {
    seed |= 0;
    seed = (seed + 0x6d2b79f5) | 0;
    let t = Math.imul(seed ^ (seed >>> 15), 1 | seed);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

/* ---------- Primitivas 2,5D ---------- */

/** Caja con cara frontal, lateral derecho y techo. (x,y) = esquina frontal inferior izquierda. */
function box({ x, y, w, h, d, front, side, top = null }) {
  const dx = d * DX;
  const dy = d * DY;
  return `
    <polygon points="${pts([[x + w, y], [x + w + dx, y + dy], [x + w + dx, y + dy - h], [x + w, y - h]])}" fill="${side}"/>
    ${top ? `<polygon points="${pts([[x, y - h], [x + w, y - h], [x + w + dx, y + dy - h], [x + dx, y + dy - h]])}" fill="${top}"/>` : ""}
    <rect x="${r(x)}" y="${r(y - h)}" width="${r(w)}" height="${r(h)}" fill="${front}"/>`;
}

/** Tejado a dos aguas con la cumbrera paralela a la fachada. */
function ridgeRoof({ x, y, w, h, d, rh, o = 6, front, side, tiles = true }) {
  const dx = d * DX;
  const dy = d * DY;
  const base = y - h;
  const fl = [x - o, base + 2];
  const fr = [x + w + o, base + 2];
  const rr = [x + w + o + dx / 2, base + dy / 2 - rh];
  const rl = [x - o + dx / 2, base + dy / 2 - rh];
  const br = [x + w + o + dx, base + dy];
  return `
    <polygon points="${pts([fr, br, rr])}" fill="${side}"/>
    <polygon points="${pts([fl, fr, rr, rl])}" fill="${front}"/>
    ${tiles ? `<polygon points="${pts([fl, fr, rr, rl])}" fill="url(#mm-tiles)" opacity="0.55"/>` : ""}
    <line x1="${r(rl[0])}" y1="${r(rl[1])}" x2="${r(rr[0])}" y2="${r(rr[1])}" stroke="rgba(0,0,0,.35)" stroke-width="2"/>`;
}

function windows({ x, y, cols, rows, ww, wh, gx, gy, fill = "url(#mm-glass)", frame = "rgba(255,255,255,.55)", lit = [] }) {
  let out = "";
  for (let rI = 0; rI < rows; rI++) {
    for (let c = 0; c < cols; c++) {
      const wx = x + c * (ww + gx);
      const wy = y + rI * (wh + gy);
      const isLit = lit.includes(rI * cols + c);
      out += `<rect x="${r(wx)}" y="${r(wy)}" width="${ww}" height="${wh}" rx="1.5" fill="${isLit ? "url(#mm-lit)" : fill}" stroke="${frame}" stroke-width="1"/>`;
    }
  }
  return out;
}

function shadow(cx, cy, rx, ry, opacity = 0.38) {
  return `<ellipse cx="${r(cx)}" cy="${r(cy)}" rx="${r(rx)}" ry="${r(ry)}" fill="rgba(18,28,10,${opacity})" filter="url(#mm-blur)"/>`;
}

function person(x, y, color = "#2f5d8a", s = 1, skin = "#e2b48c") {
  return `<g transform="translate(${r(x)} ${r(y)}) scale(${s})">
    <ellipse cx="3" cy="1" rx="5" ry="2" fill="rgba(0,0,0,.28)"/>
    <rect x="-3" y="-11" width="6" height="11" rx="2.6" fill="${color}"/>
    <circle cx="0" cy="-13.5" r="2.8" fill="${skin}"/>
  </g>`;
}

function tree(x, y, s = 1, hue = 0) {
  const g = ["url(#mm-leaf-a)", "url(#mm-leaf-b)", "url(#mm-leaf-c)"][hue % 3];
  return `<g transform="translate(${r(x)} ${r(y)}) scale(${r(s * 100) / 100})">
    <ellipse cx="10" cy="2" rx="17" ry="6" fill="rgba(15,30,8,.35)" filter="url(#mm-blur-s)"/>
    <rect x="-2" y="-14" width="4" height="15" rx="1.5" fill="#5b3b22"/>
    <circle cx="-7" cy="-20" r="10" fill="${g}"/>
    <circle cx="7" cy="-21" r="10" fill="${g}"/>
    <circle cx="0" cy="-31" r="11" fill="${g}"/>
    <circle cx="-3" cy="-33" r="4" fill="rgba(255,255,220,.18)"/>
  </g>`;
}

function flag(x, y, height, color = "var(--club)", anim = true) {
  return `<g>
    <line x1="${x}" y1="${y}" x2="${x}" y2="${y - height}" stroke="#d9dde3" stroke-width="2"/>
    <circle cx="${x}" cy="${y - height}" r="2" fill="#f2c14e"/>
    <path class="${anim ? "mm-flag" : ""}" d="M${x + 1} ${y - height + 2} q10 -4 20 0 t20 0 v14 q-10 4 -20 0 t-20 0 Z" style="fill:${color}" stroke="rgba(0,0,0,.25)" stroke-width=".6"/>
  </g>`;
}

/** Superficie plana en el suelo dibujada en coordenadas unidad (u,v ∈ [0,1]). */
function groundMatrix(x0, y0, w, d) {
  return `matrix(${w} 0 ${r(d * DX)} ${r(d * DY)} ${x0} ${y0})`;
}
function groundPoint(x0, y0, w, d, u, v) {
  return [x0 + u * w + v * d * DX, y0 + v * d * DY];
}

function pitch(stripes = 10, lines = true) {
  let out = "";
  for (let i = 0; i < stripes; i++) {
    out += `<rect x="${i / stripes}" y="0" width="${1 / stripes + 0.001}" height="1" fill="${i % 2 ? "#4f9a3a" : "#5aa843"}"/>`;
  }
  if (lines) {
    const ls = `fill="none" stroke="rgba(255,255,255,.85)" stroke-width="1.4" vector-effect="non-scaling-stroke"`;
    out += `<rect x="0.03" y="0.05" width="0.94" height="0.9" ${ls}/>
      <line x1="0.5" y1="0.05" x2="0.5" y2="0.95" ${ls}/>
      <ellipse cx="0.5" cy="0.5" rx="0.07" ry="0.17" ${ls}/>
      <rect x="0.03" y="0.28" width="0.12" height="0.44" ${ls}/>
      <rect x="0.85" y="0.28" width="0.12" height="0.44" ${ls}/>`;
  }
  return out;
}

/* ---------- Edificios: cada función dibuja con la base frontal centrada en (0,0) ---------- */

const ART = {
  /* Club · palacete con escudo y banderas */
  club({ initials }) {
    const w = 176;
    const h = 78;
    const d = 72;
    const x = -w / 2;
    return `
      ${shadow(40, -10, 140, 42)}
      ${box({ x, y: 0, w, h, d, front: "url(#mm-wall-cream)", side: "#b99f78" })}
      <rect x="${x}" y="-6" width="${w}" height="6" fill="#a8916c"/>
      <rect x="${x}" y="${-h}" width="${w}" height="5" fill="#efe2c6"/>
      ${windows({ x: x + 12, y: -66, cols: 3, rows: 2, ww: 15, wh: 20, gx: 9, gy: 12, lit: [4] })}
      ${windows({ x: x + 106, y: -66, cols: 3, rows: 2, ww: 15, wh: 20, gx: 9, gy: 12, lit: [1] })}
      <rect x="-15" y="-44" width="30" height="44" rx="15" ry="13" fill="#5b3a24"/>
      <rect x="-12" y="-38" width="24" height="38" rx="12" ry="11" fill="url(#mm-door)"/>
      <rect x="-24" y="-3" width="48" height="5" fill="#cfc2a8"/>
      <rect x="-30" y="1" width="60" height="4" fill="#bfb196"/>
      ${ridgeRoof({ x, y: 0, w, h, d, rh: 30, front: "url(#mm-roof-red)", side: "#7a2d1e" })}
      <g transform="translate(0 -${h + 22})">
        <path d="M-16 -16 h32 v14 q0 14 -16 20 q-16 -6 -16 -20 Z" style="fill:var(--club)" stroke="#f2c14e" stroke-width="2"/>
        <text x="0" y="1" text-anchor="middle" font-size="10" font-weight="700" fill="#fff" font-family="var(--font-display)">${esc(initials)}</text>
      </g>
      ${flag(x - 14, 4, 118)}
      ${flag(x + w + 14, 4, 118)}`;
  },

  /* Junta y rivales · torre de cristal con la sala de juntas iluminada */
  board() {
    const pw = 150;
    return `
      ${shadow(46, -14, 120, 40)}
      ${box({ x: -pw / 2, y: 0, w: pw, h: 30, d: 64, front: "url(#mm-wall-grey)", side: "#7d8794", top: "#c3cbd4" })}
      ${windows({ x: -pw / 2 + 8, y: -24, cols: 7, rows: 1, ww: 14, wh: 14, gx: 5.6, gy: 0, lit: [2, 5] })}
      ${box({ x: -36, y: -12, w: 72, h: 168, d: 46, front: "url(#mm-glass-tower)", side: "url(#mm-glass-tower-side)", top: "#9aa7b4" })}
      ${Array.from({ length: 13 }, (_, i) => `<line x1="-36" y1="${-24 - i * 12}" x2="36" y2="${-24 - i * 12}" stroke="rgba(255,255,255,.28)" stroke-width="1"/>`).join("")}
      ${[-18, 0, 18].map((lx) => `<line x1="${lx}" y1="-12" x2="${lx}" y2="-180" stroke="rgba(255,255,255,.18)"/>`).join("")}
      <rect x="-36" y="-180" width="72" height="14" fill="url(#mm-lit)"/>
      <rect x="-26" y="-176" width="52" height="3" fill="rgba(80,50,20,.6)"/>
      ${box({ x: -30, y: -180, w: 60, h: 8, d: 38, front: "#d5dbe2", side: "#97a2ae", top: "#e9edf1" })}
      <line x1="10" y1="-195" x2="10" y2="-228" stroke="#cfd6de" stroke-width="2"/>
      <circle class="mm-blink" cx="10" cy="-229" r="2.6" fill="#ff5a4f"/>
      <rect x="-50" y="-60" width="16" height="22" fill="#20303f" stroke="#f2c14e" stroke-width="1.2"/>
      <text x="-42" y="-45" text-anchor="middle" font-size="9" font-weight="700" fill="#f2c14e" font-family="var(--font-display)">VS</text>`;
  },

  /* Resumen · mirador de piedra con catalejo */
  tower() {
    const w = 54;
    const h = 150;
    const d = 42;
    const x = -w / 2;
    const dx = d * DX;
    const dy = d * DY;
    return `
      ${shadow(34, -8, 70, 26)}
      ${box({ x, y: 0, w, h, d, front: "url(#mm-stone)", side: "#8b8170" })}
      <rect x="${x}" y="${-h}" width="${w}" height="${h}" fill="url(#mm-bricks)" opacity=".5"/>
      ${[-120, -84, -48].map((wy) => `<rect x="-5" y="${wy}" width="10" height="20" rx="5" fill="#2a2a2a"/>`).join("")}
      <rect x="-10" y="-26" width="20" height="26" rx="10" fill="#4a3220"/>
      ${box({ x: x - 12, y: -h, w: w + 24, h: 7, d: d + 20, front: "#d8cfbd", side: "#a39880", top: "#e9e1d0" })}
      ${Array.from({ length: 9 }, (_, i) => `<line x1="${x - 10 + i * 9.5}" y1="${-h - 7}" x2="${x - 10 + i * 9.5}" y2="${-h - 20}" stroke="#7a6c58" stroke-width="2"/>`).join("")}
      <line x1="${x - 12}" y1="${-h - 20}" x2="${x + w + 12}" y2="${-h - 20}" stroke="#7a6c58" stroke-width="2.4"/>
      <polygon points="${pts([[x - 6, -h - 22], [x + w + 6, -h - 22], [dx / 2, -h - 78]])}" fill="url(#mm-roof-slate)"/>
      <polygon points="${pts([[x + w + 6, -h - 22], [x + w + 6 + dx, -h - 22 + dy], [dx / 2, -h - 78]])}" fill="#2f3b4a"/>
      <g transform="translate(${x + w - 4} ${-h - 14}) rotate(-24)">
        <rect x="0" y="-2.5" width="26" height="5" rx="2" fill="#c9a24a"/>
        <rect x="22" y="-3.5" width="6" height="7" rx="1.5" fill="#8a6c2c"/>
      </g>
      ${flag(dx / 2, -h - 76, 26)}`;
  },

  /* Despacho IA · observatorio con cúpula y antena */
  observatory() {
    const w = 122;
    const h = 52;
    const d = 72;
    const x = -w / 2;
    const cx = x + w / 2 + (d * DX) / 2;
    const cy = -h + (d * DY) / 2;
    return `
      ${shadow(40, -10, 110, 36)}
      ${box({ x, y: 0, w, h, d, front: "url(#mm-wall-white)", side: "#a9b5c3", top: "#d8e0e8" })}
      <rect x="${x}" y="-30" width="${w}" height="10" fill="url(#mm-glass)"/>
      <rect x="${x}" y="-30" width="${w}" height="10" fill="rgba(80,220,255,.35)" class="mm-pulse"/>
      <rect x="-12" y="-20" width="24" height="20" fill="#26303c"/>
      <path d="M${cx - 48} ${cy} A48 48 0 0 1 ${cx + 48} ${cy} Z" fill="url(#mm-dome)"/>
      <path d="M${cx - 48} ${cy} A48 48 0 0 1 ${cx + 48} ${cy}" fill="none" stroke="rgba(255,255,255,.5)" stroke-width="1.5"/>
      <rect x="${cx - 6}" y="${cy - 47}" width="12" height="47" fill="#0b2233"/>
      <rect x="${cx - 6}" y="${cy - 47}" width="12" height="47" fill="#5ff0ff" class="mm-pulse" opacity=".75"/>
      <g transform="translate(${cx - 2} ${cy - 30}) rotate(-35)"><rect x="0" y="-4" width="34" height="8" rx="3" fill="#dfe6ee"/></g>
      <ellipse cx="${cx}" cy="${cy}" rx="50" ry="6" fill="#8b97a5"/>
      <g transform="translate(${x + 10} ${-h - 4})">
        <line x1="0" y1="0" x2="0" y2="-26" stroke="#c6ced8" stroke-width="2.4"/>
        <ellipse cx="6" cy="-34" rx="16" ry="9" transform="rotate(-30 6 -34)" fill="url(#mm-dish)"/>
        <line x1="6" y1="-34" x2="16" y2="-46" stroke="#c6ced8" stroke-width="1.4"/>
        <circle cx="16" cy="-46" r="2.4" fill="#5ff0ff" class="mm-blink"/>
      </g>
      ${[[-70, -110], [70, -125], [30, -150], [-30, -135]].map(([px, py], i) => `<circle cx="${px}" cy="${py}" r="2.2" fill="#8ff6ff" class="mm-spark" style="animation-delay:${i * 0.7}s"/>`).join("")}`;
  },

  /* Bandeja del despacho · oficina de correos con buzón */
  post() {
    const w = 132;
    const h = 66;
    const d = 62;
    const x = -w / 2;
    return `
      ${shadow(36, -10, 110, 36)}
      ${box({ x, y: 0, w, h, d, front: "url(#mm-wall-brick)", side: "#7d3d2d" })}
      <rect x="${x}" y="${-h}" width="${w}" height="${h}" fill="url(#mm-bricks)" opacity=".55"/>
      <rect x="${x + 8}" y="${-h + 4}" width="${w - 16}" height="13" rx="2" fill="#1f4a3a" stroke="#f2c14e" stroke-width="1"/>
      <text x="0" y="${-h + 14}" text-anchor="middle" font-size="9" font-weight="700" letter-spacing="1.5" fill="#f2c14e" font-family="var(--font-display)">CORREO</text>
      ${windows({ x: x + 10, y: -44, cols: 2, rows: 1, ww: 26, wh: 24, gx: 66, gy: 0, lit: [0] })}
      <rect x="-14" y="-40" width="28" height="40" fill="#2a4a3c"/>
      <rect x="-11" y="-36" width="22" height="36" fill="url(#mm-door)"/>
      ${ridgeRoof({ x, y: 0, w, h, d, rh: 24, front: "url(#mm-roof-slate)", side: "#2b3542" })}
      <g transform="translate(${x - 18} 12)">
        ${shadow(8, 0, 12, 4, 0.4)}
        <rect x="-1.5" y="-14" width="3" height="14" fill="#555"/>
        <rect x="-9" y="-34" width="18" height="22" rx="8" ry="8" fill="#f2c41a" stroke="#b08a0a"/>
        <rect x="-6" y="-27" width="12" height="2.5" fill="#3a2d05"/>
      </g>
      ${[[-30, -118, 0], [8, -132, 1.1], [44, -112, 2.2]].map(([ex, ey, delay]) => `
        <g class="mm-float" style="animation-delay:${delay}s"><g transform="translate(${ex} ${ey}) rotate(${ex / 4})">
          <rect x="-9" y="-6" width="18" height="12" rx="1.5" fill="#fbf7ee" stroke="#c9bfa8"/>
          <path d="M-9 -6 L0 1 L9 -6" fill="none" stroke="#c9bfa8"/>
          <circle cx="0" cy="1.5" r="2" fill="#c0392b"/>
        </g></g>`).join("")}`;
  },

  /* Contexto de la partida · estadio con marcador */
  stadium() {
    const pw = 168;
    const pd = 118;
    const px = -pw / 2 - (pd * DX) / 2;
    const py = -22;
    return `
      ${shadow(30, -30, 180, 78, 0.42)}
      <ellipse cx="0" cy="-30" rx="156" ry="84" fill="#7f8a95"/>
      <ellipse cx="0" cy="-48" rx="156" ry="84" fill="url(#mm-stadium-wall)"/>
      <ellipse cx="0" cy="-48" rx="146" ry="77" fill="url(#mm-stands)"/>
      <ellipse cx="0" cy="-48" rx="146" ry="77" fill="url(#mm-crowd)" opacity=".7"/>
      <ellipse cx="0" cy="-48" rx="108" ry="54" fill="#2f6d27"/>
      <g transform="${groundMatrix(px, py, pw, pd)}">${pitch(12)}</g>
      <path d="M-146 -48 A146 77 0 0 1 146 -48" fill="none" stroke="rgba(240,244,248,.75)" stroke-width="10"/>
      <path d="M-146 -48 A146 77 0 0 1 146 -48" fill="none" stroke="rgba(0,0,0,.18)" stroke-width="2" transform="translate(0 6)"/>
      <ellipse cx="0" cy="-48" rx="156" ry="84" fill="none" stroke="rgba(255,255,255,.5)" stroke-width="1.5"/>
      <path d="M-120 -4 A156 84 0 0 0 120 -4" fill="none" style="stroke:var(--club)" stroke-width="4" opacity=".85"/>
      ${[[-150, -40], [150, -40], [-96, -112], [96, -112]].map(([lx, ly]) => `
        <line x1="${lx}" y1="${ly}" x2="${lx}" y2="${ly - 62}" stroke="#c2c9d1" stroke-width="3"/>
        <rect x="${lx - 9}" y="${ly - 72}" width="18" height="11" rx="1.5" fill="#e9eef3" stroke="#8d97a2"/>
        <circle cx="${lx}" cy="${ly - 66}" r="16" fill="rgba(255,250,210,.25)" class="mm-pulse"/>`).join("")}
      <g transform="translate(0 -150)">
        <line x1="-26" y1="0" x2="-26" y2="18" stroke="#7d8790" stroke-width="3"/>
        <line x1="26" y1="0" x2="26" y2="18" stroke="#7d8790" stroke-width="3"/>
        <rect x="-38" y="-22" width="76" height="26" rx="3" fill="#121a24" stroke="#59636e"/>
        <text x="0" y="-5" text-anchor="middle" font-size="12" font-weight="700" fill="#3ee38f" font-family="var(--font-display)" letter-spacing="2">2 · 1</text>
      </g>`;
  },

  /* Plantilla · campo de entrenamiento con el equipo */
  training() {
    const pw = 196;
    const pd = 140;
    const px = -pw / 2 - (pd * DX) / 2 + 10;
    const py = 6;
    const P = (u, v) => groundPoint(px, py, pw, pd, u, v);
    const formation = [[0.08, 0.5], [0.24, 0.18], [0.22, 0.4], [0.22, 0.6], [0.24, 0.82], [0.42, 0.28], [0.4, 0.5], [0.42, 0.72], [0.6, 0.2], [0.62, 0.5], [0.6, 0.8]];
    const players = formation
      .map(([u, v]) => P(u, v))
      .sort((a, b) => a[1] - b[1])
      .map(([fx, fy], i) => person(fx, fy, i === 0 ? "#f2c14e" : "var(--club)", 1));
    const cones = [0.75, 0.8, 0.85, 0.9].map((u, i) => {
      const [cx, cy] = P(u, 0.3 + i * 0.12);
      return `<polygon points="${pts([[cx - 3, cy], [cx + 3, cy], [cx, cy - 7]])}" fill="#ff8a1f"/>`;
    });
    const [gx1, gy1] = P(0.0, 0.5);
    const [gx2, gy2] = P(1.0, 0.5);
    const goal = (gx, gy) => `<rect x="${r(gx - 3)}" y="${r(gy - 12)}" width="6" height="12" fill="none" stroke="#fff" stroke-width="1.6"/>`;
    const [bx, by] = P(0.45, 1.05);
    return `
      ${shadow(10, -24, 160, 52, 0.22)}
      <g transform="${groundMatrix(px - 8, py + 6, pw + 16, pd + 16)}"><rect x="0" y="0" width="1" height="1" fill="#3f7c2f"/></g>
      <g transform="${groundMatrix(px, py, pw, pd)}">${pitch(10)}</g>
      ${goal(gx1, gy1)}${goal(gx2, gy2)}
      ${box({ x: bx - 34, y: by, w: 68, h: 14, d: 12, front: "url(#mm-glass)", side: "#6e8193", top: "#dfe5eb" })}
      ${cones.join("")}
      ${players.join("")}
      ${person(...P(0.5, -0.06), "#222", 1.05)}
      ${[0.2, 0.32, 0.44].map((u) => { const [bx2, by2] = P(u, -0.05); return `<circle cx="${r(bx2)}" cy="${r(by2 - 2)}" r="2.2" fill="#fff" stroke="#333" stroke-width=".6"/>`; }).join("")}`;
  },

  /* Cantera · escuela con campito y árboles jóvenes */
  academy() {
    const w = 104;
    const h = 56;
    const d = 58;
    const x = -10;
    const pw = 92;
    const pd = 74;
    const px = -138;
    const py = 2;
    const P = (u, v) => groundPoint(px, py, pw, pd, u, v);
    const kids = [[0.25, 0.3], [0.4, 0.65], [0.6, 0.4], [0.75, 0.7]].map(([u, v]) => P(u, v)).sort((a, b) => a[1] - b[1]);
    return `
      ${shadow(10, -14, 150, 40)}
      <g transform="${groundMatrix(px, py, pw, pd)}">${pitch(6)}</g>
      ${kids.map(([kx, ky], i) => person(kx, ky, i % 2 ? "var(--club)" : "#f4f4f4", 0.72)).join("")}
      ${box({ x, y: 0, w, h, d, front: "url(#mm-wall-ochre)", side: "#a87b2d" })}
      ${windows({ x: x + 8, y: -44, cols: 4, rows: 1, ww: 14, wh: 18, gx: 10, gy: 0, lit: [1] })}
      <rect x="${x + w / 2 - 9}" y="-24" width="18" height="24" fill="url(#mm-door)"/>
      ${ridgeRoof({ x, y: 0, w, h, d, rh: 22, front: "url(#mm-roof-red)", side: "#7a2d1e" })}
      ${box({ x: x + w / 2 + 6, y: -h - 16, w: 18, h: 22, d: 14, front: "#efe3c4", side: "#bfae86" })}
      <polygon points="${pts([[x + w / 2 + 3, -h - 38], [x + w / 2 + 27, -h - 38], [x + w / 2 + 19, -h - 58]])}" fill="#8e3522"/>
      <circle cx="${x + w / 2 + 15}" cy="${-h - 28}" r="4" fill="#d4a83a"/>
      ${[0, 1, 2, 3].map((i) => {
        const tx = x + w + 30 + i * 14;
        const ty = 22 - i * 6;
        const s = 0.38 + i * 0.12;
        return `<line x1="${tx - 6}" y1="${ty}" x2="${tx - 6}" y2="${ty - 22 * s - 8}" stroke="#a0805a" stroke-width="1.4"/>${tree(tx, ty, s, i)}`;
      }).join("")}`;
  },

  /* Editor · taller con portón abierto y herramientas */
  workshop() {
    const w = 142;
    const h = 62;
    const d = 70;
    const x = -w / 2;
    return `
      ${shadow(40, -12, 120, 38)}
      ${box({ x, y: 0, w, h, d, front: "url(#mm-metal)", side: "#5e6977" })}
      <rect x="${x}" y="${-h}" width="${w}" height="${h}" fill="url(#mm-corrugated)" opacity=".6"/>
      ${ridgeRoof({ x, y: 0, w, h, d, rh: 16, o: 4, front: "url(#mm-roof-metal)", side: "#3c4552", tiles: false })}
      <rect x="-50" y="-46" width="64" height="46" fill="#1d2026"/>
      <rect x="-50" y="-46" width="64" height="46" fill="url(#mm-warm-glow)"/>
      <rect x="-44" y="-18" width="50" height="5" fill="#8a5a2e"/>
      <rect x="-40" y="-13" width="3" height="13" fill="#5d3c1f"/><rect x="0" y="-13" width="3" height="13" fill="#5d3c1f"/>
      <rect x="-50" y="-50" width="64" height="5" fill="#f2c14e"/>
      ${Array.from({ length: 6 }, (_, i) => `<rect x="${-50 + i * 11}" y="-50" width="5.5" height="5" fill="#222"/>`).join("")}
      <g transform="translate(42 -36)">
        <circle r="13" fill="#1f2a36" stroke="#f2c14e" stroke-width="2"/>
        <path d="M-6 6 L4 -4 M2 -8 a4 4 0 1 0 6 6" stroke="#f2c14e" stroke-width="2.4" fill="none" stroke-linecap="round"/>
      </g>
      <g transform="translate(${x - 26} 14)">${box({ x: 0, y: 0, w: 22, h: 14, d: 12, front: "#c0392b", side: "#7e2219", top: "#e05a4a" })}</g>
      ${box({ x: x + w - 2, y: 18, w: 26, h: 18, d: 22, front: "#b08a58", side: "#7f6035", top: "#c9a676" })}
      ${[0, 1, 2].map((i) => `<circle cx="${-24 + i * 7}" cy="${-22 - i * 4}" r="1.6" fill="#ffd36b" class="mm-spark" style="animation-delay:${i * 0.4}s"/>`).join("")}
      ${person(26, 10, "#30475e", 1)}`;
  },

  /* Historias · quiosco de prensa con farola */
  kiosk() {
    const w = 78;
    const h = 52;
    const d = 54;
    const x = -w / 2;
    const dx = d * DX;
    const dy = d * DY;
    return `
      ${shadow(30, -10, 84, 30)}
      ${box({ x, y: 0, w, h, d, front: "url(#mm-wall-green)", side: "#1f4a37" })}
      <rect x="${x + 6}" y="-42" width="${w - 12}" height="26" fill="#f4efe2"/>
      ${Array.from({ length: 5 }, (_, i) => `
        <rect x="${x + 9 + i * 12.6}" y="-40" width="10" height="22" fill="#fffdf7" stroke="#c9c1ad" stroke-width=".6"/>
        <rect x="${x + 10.5 + i * 12.6}" y="-38" width="7" height="3" fill="${["#c0392b", "#1f4a7a", "#c0392b", "#2b2b2b", "#1f4a7a"][i]}"/>
        <line x1="${x + 10.5 + i * 12.6}" y1="-32" x2="${x + 17.5 + i * 12.6}" y2="-32" stroke="#999" stroke-width=".8"/>
        <line x1="${x + 10.5 + i * 12.6}" y1="-28" x2="${x + 17.5 + i * 12.6}" y2="-28" stroke="#999" stroke-width=".8"/>
        <line x1="${x + 10.5 + i * 12.6}" y1="-24" x2="${x + 16 + i * 12.6}" y2="-24" stroke="#999" stroke-width=".8"/>`).join("")}
      <rect x="${x - 4}" y="-14" width="${w + 8}" height="5" fill="#173a2b"/>
      <polygon points="${pts([[x - 10, -h], [x + w + 10, -h], [x + w / 2 + dx / 2, -h - 44]])}" fill="url(#mm-roof-green)"/>
      <polygon points="${pts([[x + w + 10, -h], [x + w + 10 + dx, -h + dy], [x + w / 2 + dx / 2, -h - 44]])}" fill="#163626"/>
      <circle cx="${x + w / 2 + dx / 2}" cy="${-h - 47}" r="4" fill="#f2c14e"/>
      <rect x="${x + 6}" y="${-h - 2}" width="${w - 12}" height="10" fill="#173a2b"/>
      <text x="0" y="${-h + 6}" text-anchor="middle" font-size="7.5" font-weight="700" letter-spacing="1.2" fill="#f2c14e" font-family="var(--font-display)">PRENSA</text>
      <g transform="translate(${x - 26} 16)">
        <line x1="0" y1="0" x2="0" y2="-70" stroke="#2b2f36" stroke-width="3"/>
        <path d="M0 -70 q0 -10 10 -10" stroke="#2b2f36" stroke-width="2.4" fill="none"/>
        <rect x="6" y="-82" width="10" height="10" rx="2" fill="#2b2f36"/>
        <circle cx="11" cy="-72" r="16" fill="rgba(255,214,120,.35)" class="mm-pulse"/>
        <circle cx="11" cy="-74" r="3.4" fill="#ffe7a3"/>
      </g>
      ${box({ x: x + w + 10, y: 14, w: 30, h: 6, d: 8, front: "#7a5230", side: "#57391f", top: "#93653c" })}
      ${person(x + w + 20, 10, "#6b4a8a", 1)}`;
  },

  /* Reglas · tribunal con balanza dorada */
  court() {
    const w = 150;
    const h = 70;
    const d = 62;
    const x = -w / 2;
    const dx = d * DX;
    const dy = d * DY;
    const cols = Array.from({ length: 6 }, (_, i) => {
      const cx = x + 10 + i * ((w - 30) / 5);
      return `<rect x="${r(cx)}" y="${-h + 8}" width="10" height="${h - 10}" fill="url(#mm-column)"/>
        <rect x="${r(cx - 2)}" y="${-h + 6}" width="14" height="4" fill="#f4f1ea"/>`;
    }).join("");
    return `
      ${shadow(40, -12, 120, 40)}
      ${box({ x: x - 16, y: 16, w: w + 32, h: 6, d: d + 16, front: "#d6d1c6", side: "#a39d90", top: "#e8e4dc" })}
      ${box({ x: x - 8, y: 9, w: w + 16, h: 6, d: d + 8, front: "#dcd8ce", side: "#aaa497", top: "#eeebe4" })}
      ${box({ x, y: 2, w, h: h + 2, d, front: "#8f8a80", side: "#a7a193" })}
      ${cols}
      <rect x="${x - 4}" y="${-h - 4}" width="${w + 8}" height="9" fill="#ece8df"/>
      <polygon points="${pts([[x - 4 + w + 8, -h - 4], [x + w + 4 + dx, -h - 4 + dy], [x + w / 2 + dx, -h - 36 + dy], [x + w / 2, -h - 36]])}" fill="#a39d90"/>
      <polygon points="${pts([[x - 4, -h - 4], [x + w + 4, -h - 4], [x + w / 2, -h - 36]])}" fill="url(#mm-stone)"/>
      <polygon points="${pts([[x + 12, -h - 7], [x + w - 12, -h - 7], [x + w / 2, -h - 30]])}" fill="none" stroke="rgba(0,0,0,.15)"/>
      <g transform="translate(${x + w / 2} ${-h - 36})" class="mm-scales">
        <line x1="0" y1="0" x2="0" y2="-30" stroke="#d4a83a" stroke-width="3"/>
        <line x1="-22" y1="-28" x2="22" y2="-28" stroke="#d4a83a" stroke-width="2.6"/>
        <circle cx="0" cy="-32" r="3" fill="#f2c14e"/>
        <line x1="-22" y1="-28" x2="-28" y2="-14" stroke="#c99f39"/><line x1="-22" y1="-28" x2="-16" y2="-14" stroke="#c99f39"/>
        <line x1="22" y1="-28" x2="16" y2="-14" stroke="#c99f39"/><line x1="22" y1="-28" x2="28" y2="-14" stroke="#c99f39"/>
        <path d="M-30 -14 q8 8 16 0 Z" fill="#f2c14e"/><path d="M14 -14 q8 8 16 0 Z" fill="#f2c14e"/>
        <circle cx="0" cy="-20" r="26" fill="rgba(255,220,120,.16)"/>
      </g>`;
  },

  /* Mercado · nave de hierro y puestos con toldos */
  market() {
    const w = 186;
    const h = 54;
    const d = 64;
    const x = -w / 2;
    const dx = d * DX;
    const dy = d * DY;
    const hall = `
      ${box({ x, y: -26, w, h, d, front: "url(#mm-wall-cream)", side: "#a68b62" })}
      <path d="M${x - 4} ${-26 - h} A${w / 2 + 4} 44 0 0 1 ${x + w + 4} ${-26 - h} Z" fill="url(#mm-vault)"/>
      <path d="M${x + w + 4} ${-26 - h} L${x + w + 4 + dx} ${-26 - h + dy} A${w / 2 + 4} 44 0 0 0 ${x + w / 2 + dx} ${-26 - h - 44 + dy} L${x + w / 2} ${-26 - h - 44} A${w / 2 + 4} 44 0 0 1 ${x + w + 4} ${-26 - h} Z" fill="#4f6d7c" opacity=".85"/>
      ${Array.from({ length: 7 }, (_, i) => { const a = Math.PI * (i + 1) / 8; return `<line x1="${r(x + w / 2)}" y1="${-26 - h}" x2="${r(x + w / 2 - Math.cos(a) * (w / 2 + 4))}" y2="${r(-26 - h - Math.sin(a) * 44)}" stroke="rgba(40,50,60,.55)" stroke-width="1.4"/>`; }).join("")}
      <path d="M${x - 4} ${-26 - h} A${w / 2 + 4} 44 0 0 1 ${x + w + 4} ${-26 - h}" fill="none" stroke="#3a4650" stroke-width="3"/>
      <rect x="-40" y="${-26 - h + 4}" width="80" height="14" rx="2" fill="#7a2d1e" stroke="#f2c14e"/>
      <text x="0" y="${-26 - h + 14.5}" text-anchor="middle" font-size="9.5" font-weight="700" letter-spacing="2" fill="#fbe6b0" font-family="var(--font-display)">MERCADO</text>
      ${windows({ x: x + 10, y: -26 - 30, cols: 7, rows: 1, ww: 18, wh: 22, gx: 6.5, gy: 0, lit: [1, 4] })}`;

    const stall = (sx, sy, stripe, goods) => {
      const sw = 48;
      const sd = 26;
      const sdx = sd * DX;
      const sdy = sd * DY;
      return `<g transform="translate(${sx} ${sy})">
        ${shadow(14, -4, 34, 10, 0.3)}
        ${box({ x: -sw / 2, y: 0, w: sw, h: 16, d: sd, front: "#8a5a2e", side: "#5f3d1e", top: "#a8743f" })}
        ${goods}
        <line x1="${-sw / 2 + 2}" y1="0" x2="${-sw / 2 + 2}" y2="-40" stroke="#4a3626" stroke-width="2"/>
        <line x1="${sw / 2 - 2}" y1="0" x2="${sw / 2 - 2}" y2="-40" stroke="#4a3626" stroke-width="2"/>
        <polygon points="${pts([[-sw / 2 - 6, -34], [sw / 2 + 6, -34], [sw / 2 + 6 + sdx, -46 + sdy], [-sw / 2 - 6 + sdx, -46 + sdy]])}" fill="url(#${stripe})"/>
        <polygon points="${pts([[-sw / 2 - 6, -34], [sw / 2 + 6, -34], [sw / 2 + 6 + sdx, -46 + sdy], [-sw / 2 - 6 + sdx, -46 + sdy]])}" fill="url(#mm-awning-shade)"/>
        <path d="M${-sw / 2 - 6} -34 ${Array.from({ length: 6 }, (_, i) => `q${(sw + 12) / 12} 6 ${(sw + 12) / 6} 0`).join(" ")}" fill="url(#${stripe})"/>
      </g>`;
    };
    const fruit = (cols) => Array.from({ length: 10 }, (_, i) => `<circle cx="${-18 + (i % 5) * 8 + (i > 4 ? 6 : 0)}" cy="${-17 - (i > 4 ? 5 : 0)}" r="3.4" fill="${cols[i % cols.length]}" stroke="rgba(0,0,0,.2)" stroke-width=".5"/>`).join("");
    const shirts = Array.from({ length: 4 }, (_, i) => `<path transform="translate(${-16 + i * 11} -28)" d="M-4 -4 l3 -2 h2 l3 2 l2 3 -2 1 v7 h-8 v-7 l-2 -1 Z" style="fill:${i % 2 ? "var(--club)" : "#f4f4f4"}" stroke="rgba(0,0,0,.3)" stroke-width=".5"/>`).join("") + `<line x1="-24" y1="-32" x2="24" y2="-32" stroke="#4a3626"/>`;
    // (sin guirnalda de luces: tapaba el rótulo)
    const _lights = Array.from({ length: 11 }, (_, i) => { const lx = -118 + i * 22; const ly = -66 + Math.sin(i * 0.9) * 4 + (i % 2) * 4; return `<circle cx="${lx}" cy="${ly}" r="2.2" fill="#ffe6a0" class="mm-twinkle" style="animation-delay:${(i % 4) * 0.5}s"/>`; }).join("");
    return `
      ${shadow(30, -30, 150, 50)}
      ${hall}
      ${stall(-68, 8, "mm-stripe-red", fruit(["#e8492f", "#f39c12", "#e8492f", "#7cb342"]))}
      ${stall(0, 14, "mm-stripe-green", shirts)}
      ${stall(68, 8, "mm-stripe-blue", fruit(["#7cb342", "#c0ca33", "#8e44ad", "#7cb342"]))}
      ${person(-96, 30, "#b5543b")}${person(-30, 34, "#2f5d8a")}${person(36, 36, "#556b2f")}${person(104, 30, "#7a4f9a")}`;
  },

  /* Inicio · puerta principal */
  gate({ initials }) {
    const pw = 26;
    const span = 120;
    const lx = -span / 2 - pw;
    const rx = span / 2;
    const pillar = (px) => box({ x: px, y: 0, w: pw, h: 92, d: 26, front: "url(#mm-wall-brick)", side: "#7d3d2d", top: "#c9806a" });
    return `
      ${shadow(30, -6, 140, 26)}
      ${Array.from({ length: 2 }, (_, s) => {
        const sx = s ? rx + pw + 4 : lx - 70;
        return `<line x1="${sx}" y1="-2" x2="${sx + 66}" y2="-2" stroke="#2b2f36" stroke-width="2"/>
          <line x1="${sx}" y1="-26" x2="${sx + 66}" y2="-26" stroke="#2b2f36" stroke-width="2"/>
          ${Array.from({ length: 12 }, (_, i) => `<line x1="${sx + i * 6}" y1="0" x2="${sx + i * 6}" y2="-32" stroke="#2b2f36" stroke-width="1.4"/><circle cx="${sx + i * 6}" cy="-33" r="1.3" fill="#d4a83a"/>`).join("")}`;
      }).join("")}
      ${pillar(lx)}${pillar(rx)}
      <path d="M${lx + pw} -70 A${span / 2} 40 0 0 1 ${rx} -70 L${rx} -92 L${lx + pw} -92 Z" fill="url(#mm-wall-brick)"/>
      <path d="M${lx} -92 h${span + pw * 2} v-12 h${-(span + pw * 2)} Z" fill="#c9806a"/>
      <path d="M${lx + pw} -70 A${span / 2} 40 0 0 1 ${rx} -70" fill="none" stroke="#2b2f36" stroke-width="2"/>
      <rect x="-38" y="-110" width="76" height="22" rx="3" style="fill:var(--club)" stroke="#f2c14e" stroke-width="1.6"/>
      <text x="0" y="-95" text-anchor="middle" font-size="11" font-weight="700" letter-spacing="2" fill="#fff" font-family="var(--font-display)">${esc(initials)}</text>
      ${Array.from({ length: 9 }, (_, i) => `<line x1="${lx + pw + 8 + i * 13}" y1="0" x2="${lx + pw + 8 + i * 13}" y2="-56" stroke="#2b2f36" stroke-width="1.6" opacity=".55"/>`).join("")}
      ${flag(lx + pw / 2, -92, 40)}${flag(rx + pw / 2, -92, 40)}
      ${person(-14, 18, "#2f5d8a")}${person(10, 24, "#b5543b")}${person(40, 14, "var(--club)")}`;
  },
};

/* ---------- Plano de la ciudad: dónde va cada sección ---------- */

export const PLACES = {
  home: { x: 1330, y: 880, art: "gate", hit: [-150, -150, 300, 190], sub: "Puerta principal" },
  summary: { x: 190, y: 268, art: "tower", hit: [-80, -250, 170, 290], sub: "El mirador" },
  "club-context": { x: 540, y: 262, art: "club", hit: [-130, -150, 290, 190], sub: "La sede" },
  "objectives-matches": { x: 1020, y: 270, art: "board", hit: [-90, -240, 210, 280], sub: "Torre de la junta" },
  "ai-lab": { x: 1380, y: 262, art: "observatory", hit: [-90, -170, 210, 210], sub: "El observatorio" },
  inbox: { x: 170, y: 590, art: "post", hit: [-110, -150, 230, 190], sub: "Oficina de correo" },
  "squad-info": { x: 470, y: 590, art: "training", hit: [-150, -100, 300, 140], sub: "Ciudad deportiva" },
  "game-context": { x: 800, y: 576, art: "stadium", hit: [-170, -230, 340, 260], sub: "El estadio" },
  realism: { x: 1140, y: 590, art: "court", hit: [-110, -170, 240, 210], sub: "El tribunal" },
  "roster-tools": { x: 1430, y: 598, art: "market", hit: [-140, -190, 290, 240], sub: "El mercado" },
  academy: { x: 300, y: 880, art: "academy", hit: [-160, -140, 320, 180], sub: "La escuela" },
  "squad-editor": { x: 660, y: 880, art: "workshop", hit: [-120, -130, 260, 170], sub: "El taller" },
  journal: { x: 1000, y: 880, art: "kiosk", hit: [-110, -140, 220, 180], sub: "Quiosco de prensa" },
};

const AVENUE_TOP = 390;
const AVENUE_BOTTOM = 735;
const LAKE = { x: 785, y: 200, rx: 112, ry: 48 };
const PLAZA = { x: 800, y: 548, rx: 236, ry: 152 };

function avenueY(base, x) {
  return base + Math.sin(x / 210) * 9;
}

function avenuePath(base) {
  let d = `M-20 ${r(avenueY(base, -20))}`;
  for (let x = 20; x <= W + 20; x += 40) d += ` L${x} ${r(avenueY(base, x))}`;
  return d;
}

function roads(places) {
  const lanes = places
    .map(({ x, y }) => {
      const target = y < 450 ? AVENUE_TOP : AVENUE_BOTTOM;
      const ty = avenueY(target, x);
      return `M${x} ${y} L${x} ${r(ty)}`;
    })
    .join(" ");
  const road = (d, wdt) => `
    <path d="${d}" fill="none" stroke="#9c8a68" stroke-width="${wdt + 8}" stroke-linecap="round" stroke-linejoin="round" filter="url(#mm-soft)"/>
    <path d="${d}" fill="none" stroke="url(#mm-path)" stroke-width="${wdt}" stroke-linecap="round" stroke-linejoin="round"/>`;
  return `
    <ellipse cx="${PLAZA.x}" cy="${PLAZA.y + 4}" rx="${PLAZA.rx + 6}" ry="${PLAZA.ry + 6}" fill="#9c8a68" filter="url(#mm-soft)"/>
    <ellipse cx="${PLAZA.x}" cy="${PLAZA.y}" rx="${PLAZA.rx}" ry="${PLAZA.ry}" fill="url(#mm-plaza)"/>
    <ellipse cx="${PLAZA.x}" cy="${PLAZA.y}" rx="${PLAZA.rx}" ry="${PLAZA.ry}" fill="url(#mm-paving)" opacity=".35"/>
    ${road(avenuePath(AVENUE_TOP), 30)}
    ${road(avenuePath(AVENUE_BOTTOM), 30)}
    ${road(lanes, 18)}
    <path d="${avenuePath(AVENUE_TOP)}" fill="none" stroke="rgba(255,255,255,.35)" stroke-width="1.5" stroke-dasharray="10 12"/>
    <path d="${avenuePath(AVENUE_BOTTOM)}" fill="none" stroke="rgba(255,255,255,.35)" stroke-width="1.5" stroke-dasharray="10 12"/>`;
}

function lake() {
  const { x, y, rx, ry } = LAKE;
  return `
    <ellipse cx="${x + 4}" cy="${y + 4}" rx="${rx + 10}" ry="${ry + 8}" fill="#8e7f5c" filter="url(#mm-soft)"/>
    <path d="M${x - rx} ${y} C${x - rx} ${y - ry * 1.2} ${x - 20} ${y - ry * 1.1} ${x + 10} ${y - ry} S${x + rx + 10} ${y - ry * 0.7} ${x + rx} ${y + 4} S${x + 30} ${y + ry * 1.15} ${x - 10} ${y + ry} S${x - rx} ${y + ry * 0.6} ${x - rx} ${y} Z" fill="url(#mm-water)"/>
    <g class="mm-ripples" stroke="rgba(255,255,255,.45)" stroke-width="1.2" fill="none" stroke-linecap="round">
      <path d="M${x - 60} ${y - 10} q10 -4 20 0"/><path d="M${x + 10} ${y + 14} q12 -4 24 0"/><path d="M${x + 40} ${y - 22} q8 -3 16 0"/>
    </g>
    <g transform="translate(${x - 30} ${y + 8})"><path d="M-10 0 h20 l-4 5 h-12 Z" fill="#7a4b2a"/><line x1="0" y1="0" x2="0" y2="-16" stroke="#5a3a20"/><path d="M1 -15 l9 12 h-9 Z" fill="#f4efe2"/></g>`;
}

function scatterTrees(placeList) {
  const rand = mulberry32(20261214);
  const items = [];
  const blocked = (tx, ty) => {
    if (ty < 30 || ty > H - 5 || tx < -10 || tx > W + 10) return true;
    for (const p of placeList) {
      const [hx, hy, hw, hh] = p.hit;
      if (tx > p.x + hx - 26 && tx < p.x + hx + hw + 26 && ty > p.y + hy - 10 && ty < p.y + hy + hh + 52) return true;
      if (Math.abs(tx - p.x) < 26) {
        const target = p.y < 450 ? AVENUE_TOP : AVENUE_BOTTOM;
        if ((ty - p.y) * (ty - target) <= 0) return true;
      }
    }
    if (Math.abs(ty - avenueY(AVENUE_TOP, tx)) < 34 || Math.abs(ty - avenueY(AVENUE_BOTTOM, tx)) < 34) return true;
    if (((tx - PLAZA.x) / (PLAZA.rx + 28)) ** 2 + ((ty - PLAZA.y) / (PLAZA.ry + 28)) ** 2 < 1) return true;
    if (((tx - LAKE.x) / (LAKE.rx + 24)) ** 2 + ((ty - LAKE.y) / (LAKE.ry + 24)) ** 2 < 1) return true;
    return false;
  };
  let tries = 0;
  while (items.length < 170 && tries < 9000) {
    tries++;
    const tx = rand() * (W + 20) - 10;
    const ty = rand() * H;
    if (blocked(tx, ty)) continue;
    if (items.some((t) => Math.abs(t.x - tx) < 18 && Math.abs(t.y - ty) < 12)) continue;
    items.push({ x: tx, y: ty, s: 0.75 + rand() * 0.55, hue: Math.floor(rand() * 3) });
  }
  // Setos y flores a lo largo de las avenidas
  const flowers = [];
  for (let x = 10; x < W; x += 26) {
    for (const base of [AVENUE_TOP, AVENUE_BOTTOM]) {
      for (const side of [-1, 1]) {
        const fy = avenueY(base, x) + side * 24;
        if (blocked(x, fy - side * 8) && !(Math.abs(fy - avenueY(base, x)) < 34)) continue;
        if (placeList.some((p) => Math.abs(x - p.x) < 30)) continue;
        if (((x - PLAZA.x) / (PLAZA.rx + 20)) ** 2 + ((fy - PLAZA.y) / (PLAZA.ry + 20)) ** 2 < 1) continue;
        const c = ["#f2c14e", "#e86a7a", "#f4f4f4", "#b583e0"][Math.floor(rand() * 4)];
        flowers.push(`<circle cx="${r(x + rand() * 8)}" cy="${r(fy)}" r="2.2" fill="${c}"/><circle cx="${r(x + 9 + rand() * 6)}" cy="${r(fy + 2)}" r="1.8" fill="${c}"/>`);
      }
    }
  }
  return { trees: items, flowers: flowers.join("") };
}

function label(place, section) {
  const text = section.label;
  const wdt = Math.max(84, text.length * 7.4 + 30);
  const y = place.y + (place.labelDy ?? 30);
  return `<g class="mm-label" transform="translate(${place.x} ${y})">
    <rect x="${r(-wdt / 2)}" y="-13" width="${r(wdt)}" height="26" rx="13"/>
    <text x="0" y="4.5" text-anchor="middle">${esc(text)}</text>
  </g>`;
}

function defs() {
  return `<defs>
    <filter id="mm-blur" x="-50%" y="-50%" width="200%" height="200%"><feGaussianBlur stdDeviation="7"/></filter>
    <filter id="mm-blur-s" x="-50%" y="-50%" width="200%" height="200%"><feGaussianBlur stdDeviation="2.4"/></filter>
    <filter id="mm-soft" x="-10%" y="-10%" width="120%" height="120%"><feGaussianBlur stdDeviation="3"/></filter>
    <filter id="mm-cloud" x="-50%" y="-50%" width="200%" height="200%"><feGaussianBlur stdDeviation="40"/></filter>
    <filter id="mm-grain" x="0" y="0" width="100%" height="100%">
      <feTurbulence type="fractalNoise" baseFrequency="0.85" numOctaves="2" seed="7" result="n"/>
      <feColorMatrix type="saturate" values="0"/>
      <feComponentTransfer><feFuncA type="table" tableValues="0 0.35"/></feComponentTransfer>
    </filter>
    <filter id="mm-grass-noise" x="0" y="0" width="100%" height="100%">
      <feTurbulence type="fractalNoise" baseFrequency="0.012 0.018" numOctaves="4" seed="3"/>
      <feColorMatrix type="matrix" values="0 0 0 0 0.12  0 0 0 0 0.22  0 0 0 0 0.05  0 0 0 1.4 -0.55"/>
    </filter>

    <radialGradient id="mm-ground" cx="35%" cy="25%" r="90%">
      <stop offset="0" stop-color="#8fbf5a"/><stop offset=".55" stop-color="#6c9e43"/><stop offset="1" stop-color="#3f6a2a"/>
    </radialGradient>
    <radialGradient id="mm-sun" cx="12%" cy="5%" r="75%">
      <stop offset="0" stop-color="rgba(255,236,190,.45)"/><stop offset=".6" stop-color="rgba(255,220,160,.05)"/><stop offset="1" stop-color="rgba(255,220,160,0)"/>
    </radialGradient>
    <radialGradient id="mm-vignette" cx="50%" cy="50%" r="75%">
      <stop offset=".6" stop-color="rgba(0,0,0,0)"/><stop offset="1" stop-color="rgba(5,10,20,.55)"/>
    </radialGradient>
    <linearGradient id="mm-path" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#e6d6b3"/><stop offset="1" stop-color="#cdb98f"/></linearGradient>
    <radialGradient id="mm-plaza" cx="40%" cy="35%" r="75%"><stop offset="0" stop-color="#e9dcc0"/><stop offset="1" stop-color="#c7b28a"/></radialGradient>
    <pattern id="mm-paving" width="14" height="8" patternUnits="userSpaceOnUse"><path d="M0 0 H14 M7 0 V4 M0 4 H14 M0 4 V8" stroke="#8a7656" stroke-width=".6" fill="none"/></pattern>
    <radialGradient id="mm-water" cx="35%" cy="30%" r="80%"><stop offset="0" stop-color="#8fd3e8"/><stop offset=".6" stop-color="#3f8fb0"/><stop offset="1" stop-color="#245f7c"/></radialGradient>

    <linearGradient id="mm-wall-cream" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#fbf0d9"/><stop offset="1" stop-color="#dcc6a0"/></linearGradient>
    <linearGradient id="mm-wall-grey" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#d7dde4"/><stop offset="1" stop-color="#a4afbb"/></linearGradient>
    <linearGradient id="mm-wall-white" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#ffffff"/><stop offset="1" stop-color="#c9d3de"/></linearGradient>
    <linearGradient id="mm-wall-brick" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#c8735a"/><stop offset="1" stop-color="#9c4c37"/></linearGradient>
    <linearGradient id="mm-wall-ochre" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#f1cf7e"/><stop offset="1" stop-color="#cf9e44"/></linearGradient>
    <linearGradient id="mm-wall-green" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#3f8a64"/><stop offset="1" stop-color="#28603f"/></linearGradient>
    <linearGradient id="mm-stone" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#ece5d6"/><stop offset="1" stop-color="#b9ae98"/></linearGradient>
    <linearGradient id="mm-metal" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="#b3bdc8"/><stop offset="1" stop-color="#8592a1"/></linearGradient>
    <linearGradient id="mm-column" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="#c9c4b8"/><stop offset=".4" stop-color="#fbf9f4"/><stop offset="1" stop-color="#b8b2a4"/></linearGradient>
    <linearGradient id="mm-roof-red" x1="0" y1="1" x2="0" y2="0"><stop offset="0" stop-color="#a6412a"/><stop offset="1" stop-color="#d0674a"/></linearGradient>
    <linearGradient id="mm-roof-slate" x1="0" y1="1" x2="0" y2="0"><stop offset="0" stop-color="#3f4d5e"/><stop offset="1" stop-color="#6a7b8f"/></linearGradient>
    <linearGradient id="mm-roof-green" x1="0" y1="1" x2="0" y2="0"><stop offset="0" stop-color="#1d4a33"/><stop offset="1" stop-color="#3c7a58"/></linearGradient>
    <linearGradient id="mm-roof-metal" x1="0" y1="1" x2="0" y2="0"><stop offset="0" stop-color="#6c7785"/><stop offset="1" stop-color="#a9b3be"/></linearGradient>
    <pattern id="mm-tiles" width="8" height="6" patternUnits="userSpaceOnUse"><path d="M0 5.5 H8 M4 0 V5.5" stroke="rgba(60,20,10,.45)" stroke-width=".7"/></pattern>
    <pattern id="mm-bricks" width="12" height="7" patternUnits="userSpaceOnUse"><path d="M0 6.5 H12 M6 0 V3.2 M0 3.2 H12 M0 3.2 V6.5" stroke="rgba(70,30,20,.35)" stroke-width=".6" fill="none"/></pattern>
    <pattern id="mm-corrugated" width="5" height="10" patternUnits="userSpaceOnUse"><rect width="2.5" height="10" fill="rgba(255,255,255,.22)"/></pattern>
    <linearGradient id="mm-glass" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#cfeaff"/><stop offset=".5" stop-color="#6fa6cf"/><stop offset="1" stop-color="#3b6c94"/></linearGradient>
    <linearGradient id="mm-lit" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#fff1b8"/><stop offset="1" stop-color="#f2b84b"/></linearGradient>
    <linearGradient id="mm-door" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#7a5232"/><stop offset="1" stop-color="#4b2f1a"/></linearGradient>
    <linearGradient id="mm-glass-tower" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#d9f0ff"/><stop offset=".35" stop-color="#7fb3d8"/><stop offset=".7" stop-color="#4b7fa8"/><stop offset="1" stop-color="#2f5878"/></linearGradient>
    <linearGradient id="mm-glass-tower-side" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#3d6b8e"/><stop offset="1" stop-color="#1e3b54"/></linearGradient>
    <radialGradient id="mm-dome" cx="35%" cy="30%" r="80%"><stop offset="0" stop-color="#ffffff"/><stop offset=".5" stop-color="#c4ced9"/><stop offset="1" stop-color="#7e8b9a"/></radialGradient>
    <radialGradient id="mm-dish" cx="40%" cy="40%" r="70%"><stop offset="0" stop-color="#ffffff"/><stop offset="1" stop-color="#9aa6b3"/></radialGradient>
    <linearGradient id="mm-vault" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#bfe3f0"/><stop offset="1" stop-color="#6d9fb4"/></linearGradient>
    <radialGradient id="mm-warm-glow" cx="50%" cy="60%" r="70%"><stop offset="0" stop-color="rgba(255,196,110,.75)"/><stop offset="1" stop-color="rgba(255,160,60,0)"/></radialGradient>
    <linearGradient id="mm-stadium-wall" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#eef2f6"/><stop offset="1" stop-color="#b8c2cc"/></linearGradient>
    <radialGradient id="mm-stands" cx="50%" cy="50%" r="50%"><stop offset=".6" stop-color="#3d4652"/><stop offset="1" stop-color="#5b6673"/></radialGradient>
    <pattern id="mm-crowd" width="6" height="5" patternUnits="userSpaceOnUse"><circle cx="1.5" cy="1.5" r="1" fill="#e8d3b5"/><circle cx="4.5" cy="3.5" r="1" style="fill:var(--club)"/><circle cx="1.5" cy="4" r=".8" fill="#f4f4f4"/></pattern>
    <linearGradient id="mm-awning-shade" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="rgba(0,0,0,.25)"/><stop offset="1" stop-color="rgba(255,255,255,.12)"/></linearGradient>
    <pattern id="mm-stripe-red" width="10" height="10" patternUnits="userSpaceOnUse"><rect width="5" height="10" fill="#d8402b"/><rect x="5" width="5" height="10" fill="#fbf6ea"/></pattern>
    <pattern id="mm-stripe-green" width="10" height="10" patternUnits="userSpaceOnUse"><rect width="5" height="10" fill="#2f8a52"/><rect x="5" width="5" height="10" fill="#fbf6ea"/></pattern>
    <pattern id="mm-stripe-blue" width="10" height="10" patternUnits="userSpaceOnUse"><rect width="5" height="10" fill="#2f6fb0"/><rect x="5" width="5" height="10" fill="#fbf6ea"/></pattern>
    <radialGradient id="mm-leaf-a" cx="35%" cy="30%" r="75%"><stop offset="0" stop-color="#8cc45a"/><stop offset="1" stop-color="#2f6b26"/></radialGradient>
    <radialGradient id="mm-leaf-b" cx="35%" cy="30%" r="75%"><stop offset="0" stop-color="#a6c95a"/><stop offset="1" stop-color="#4a7a24"/></radialGradient>
    <radialGradient id="mm-leaf-c" cx="35%" cy="30%" r="75%"><stop offset="0" stop-color="#6fb26a"/><stop offset="1" stop-color="#1f5a35"/></radialGradient>
  </defs>`;
}

/**
 * Devuelve el SVG completo de la escena.
 * @param {Array<{id:string,label:string}>} sections secciones a mostrar (incluida "home")
 * @param {{initials:string}} options
 */
export function buildMapScene(sections, { initials = "FC" } = {}) {
  const list = sections
    .filter((s) => PLACES[s.id])
    .map((s) => ({ ...PLACES[s.id], id: s.id, section: s }));

  const { trees, flowers } = scatterTrees(list);
  const drawables = [
    ...trees.map((t) => ({ y: t.y, svg: tree(t.x, t.y, t.s, t.hue) })),
    ...list.map((p) => ({
      y: p.y,
      svg: `<a class="mm-place" href="${p.id === "home" ? "#/home" : `#/section?id=${encodeURIComponent(p.id)}`}" data-place="${esc(p.id)}" aria-label="${esc(p.section.label)}">
        <rect class="mm-hit" x="${p.x + p.hit[0]}" y="${p.y + p.hit[1]}" width="${p.hit[2]}" height="${p.hit[3]}" rx="24"/>
        <g class="mm-art" transform="translate(${p.x} ${p.y})"><g class="mm-art-inner">${ART[p.art]({ initials })}</g></g>
        ${label(p, p.section)}
      </a>`,
    })),
  ].sort((a, b) => a.y - b.y);

  return `<svg class="mm-scene" viewBox="0 0 ${W} ${H}" preserveAspectRatio="xMidYMid meet" role="group" aria-label="Mapa del club">
    ${defs()}
    <rect width="${W}" height="${H}" fill="url(#mm-ground)"/>
    <rect width="${W}" height="${H}" filter="url(#mm-grass-noise)" opacity=".55"/>
    ${lake()}
    ${roads(list)}
    ${flowers}
    ${drawables.map((d) => d.svg).join("")}
    <g class="mm-clouds" pointer-events="none">
      <ellipse cx="300" cy="300" rx="260" ry="120" fill="rgba(10,20,30,.14)" filter="url(#mm-cloud)"/>
      <ellipse cx="1200" cy="760" rx="300" ry="130" fill="rgba(10,20,30,.12)" filter="url(#mm-cloud)"/>
    </g>
    <rect width="${W}" height="${H}" fill="url(#mm-sun)" pointer-events="none"/>
    <rect width="${W}" height="${H}" filter="url(#mm-grain)" opacity=".18" pointer-events="none" style="mix-blend-mode:overlay"/>
    <rect width="${W}" height="${H}" fill="url(#mm-vignette)" pointer-events="none"/>
    <g transform="translate(1530 92)" pointer-events="none" class="mm-compass">
      <circle r="30" fill="rgba(12,18,28,.55)" stroke="rgba(255,255,255,.35)"/>
      <path d="M0 -22 L6 0 L0 22 L-6 0 Z" fill="#f2c14e"/><path d="M0 -22 L6 0 L-6 0 Z" fill="#c0392b"/>
      <text y="-34" text-anchor="middle" font-size="11" fill="#fff" font-family="var(--font-display)">N</text>
    </g>
  </svg>`;
}
