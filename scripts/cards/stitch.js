// Embroidery on a canvas. Everything is a thread: a short line with a dark side and a light side.
// Units are card pixels (560 x 590); the page draws at four times that and the picture is scaled down.
export const INK = '#2b2a27', WHITE = '#f3efe4', BLUE = '#3f68a4', RED = '#d4654a', GOLD = '#d3a344',
  GREEN = '#6d9c80', ROSE = '#cf6f86', PURPLE = '#7a62a4', SKY = '#6b9ac6';

let seed = 1;
export const reseed = (n) => { seed = n; };
export const rnd = () => { seed = (seed * 16807) % 2147483647; return seed / 2147483647; };

export function shade(hex, k) {
  const n = parseInt(hex.slice(1), 16);
  const c = [n >> 16, (n >> 8) & 255, n & 255].map((v) => Math.round(k < 1 ? v * k : v + (255 - v) * (k - 1)));
  return `rgb(${c})`;
}
export const path = (d) => new Path2D(d);
export const circle = (x, y, r) => path(`M${x - r} ${y}a${r} ${r} 0 1 0 ${2 * r} 0a${r} ${r} 0 1 0 ${-2 * r} 0z`);
export function box(x, y, w, h, r = 0) { const p = new Path2D(); p.roundRect(x, y, w, h, r); return p; }

function thread(c, x1, y1, x2, y2, w, color) {
  c.strokeStyle = color; c.lineWidth = w; c.beginPath(); c.moveTo(x1, y1); c.lineTo(x2, y2); c.stroke();
}

/** Fill a shape with rows of long stitches, each row starting a little later than the last. */
export function satin(c, shape, color, { angle = 8, gap = 1.75, length = 17, box: b = [30, 65, 500, 310] } = {}) {
  c.save(); c.clip(shape); c.fillStyle = shade(color, 0.66); c.fillRect(...b);
  const cx = b[0] + b[2] / 2, cy = b[1] + b[3] / 2, R = Math.hypot(b[2], b[3]) / 2;
  c.translate(cx, cy); c.rotate(angle * Math.PI / 180); c.lineCap = 'butt';
  let row = 0;
  for (let y = -R; y < R; y += gap, row++) {
    const tone = 0.95 + rnd() * 0.13;
    for (let x = -R - (row * 6.1) % length; x < R; x += length) {
      thread(c, x + 0.35, y, x + length - 0.35, y + 0.25, gap * 0.74, shade(color, tone + (rnd() - 0.5) * 0.05));
      thread(c, x + 1.5, y - gap * 0.2, x + length - 2, y - gap * 0.05, gap * 0.2, shade(color, 1.2));
    }
  }
  c.restore();
}

/** Stitches that run from the inside of a ring to the outside. */
export function ring(c, x, y, r0, r1, a0, a1, color) {
  const rad = Math.PI / 180; c.save(); c.beginPath(); c.arc(x, y, r1, a0 * rad, a1 * rad); c.arc(x, y, Math.max(r0, 0.01), a1 * rad, a0 * rad, true);
  c.closePath(); c.fillStyle = shade(color, 0.66); c.fill(); c.clip();
  const step = 1.75 / r1 / rad;
  for (let a = a0; a < a1; a += step) {
    const s = Math.sin(a * rad), k = Math.cos(a * rad);
    thread(c, x + k * r0, y + s * r0, x + k * r1, y + s * r1, 1.25, shade(color, 0.94 + rnd() * 0.16));
  }
  c.restore();
}

/** Counted cross-stitch on the weave. `keep` leaves some squares out. */
export function cross(c, shape, color, { size = 5, keep = () => true, ground = null, box: b = [30, 65, 500, 310] } = {}) {
  c.save(); c.clip(shape);
  if (ground) { c.fillStyle = ground; c.fillRect(...b); }
  c.lineCap = 'round';
  for (let y = b[1]; y < b[1] + b[3]; y += size) for (let x = b[0]; x < b[0] + b[2]; x += size) {
    if (!keep(x + size / 2, y + size / 2)) continue;
    const m = size * 0.14, t = 0.93 + rnd() * 0.14;
    thread(c, x + m, y + size - m + 0.4, x + size - m, y + m + 0.4, 1.3, shade(color, 0.6));
    thread(c, x + m, y + size - m, x + size - m, y + m, 1.05, shade(color, t));
    thread(c, x + m, y + m, x + size - m, y + size - m, 1.05, shade(color, t * 1.08));
  }
  c.restore();
}

/** A running stitch along a line. */
export function run(c, shape, { color = INK, w = 1.35, dash = [5, 2.4], alpha = 0.92 } = {}) {
  c.save(); c.globalAlpha = alpha; c.setLineDash(dash); c.lineWidth = w; c.strokeStyle = color; c.lineCap = 'butt'; c.stroke(shape); c.restore();
}

/** A raised cord: short stitches packed across a line. `d` is an SVG path. */
export function cord(c, d, { color = INK, w = 5, centre = null } = {}) {
  const el = document.createElementNS('http://www.w3.org/2000/svg', 'path'); el.setAttribute('d', d);
  const L = el.getTotalLength(); c.save(); c.lineCap = 'butt';
  c.save(); c.strokeStyle = shade(color, 0.7); c.lineWidth = w * 0.86; c.lineJoin = 'round'; c.stroke(path(d)); c.restore();
  for (let s = 0; s <= L; s += 1.5) {
    const p = el.getPointAtLength(s), q = el.getPointAtLength(Math.min(L, s + 0.5)), o = el.getPointAtLength(Math.max(0, s - 0.5));
    const h = Math.hypot(q.x - o.x, q.y - o.y) || 1, nx = -(q.y - o.y) / h, ny = (q.x - o.x) / h, k = w / 2;
    thread(c, p.x - nx * k, p.y - ny * k, p.x + nx * k + 0.5, p.y + ny * k, 1.05, shade(color, color === INK ? 1.12 + rnd() * 0.16 : 0.95 + rnd() * 0.15));
  }
  if (centre) run(c, path(d), { color: centre, w: 1.1, dash: [4, 2.6], alpha: 1 });
  c.restore();
}

export function eyelet(c, x, y, r, color = GOLD, middle = INK) {
  ring(c, x, y, r * 0.3, r, 0, 360, color);
  c.save(); c.lineCap = 'round';
  for (let i = 0; i < 6; i++) { const a = i * Math.PI / 3 + 0.3; thread(c, x, y, x + Math.cos(a) * r * 0.36, y + Math.sin(a) * r * 0.36, r * 0.27, shade(middle, 1 + rnd() * 0.1)); }
  c.restore(); run(c, circle(x, y, r), { w: 1, dash: [3.4, 1.8], alpha: 0.75 });
}

/** The little white glint used on the marbles. */
export function glint(c, x, y, r, a0 = 195, a1 = 262, w = 4.5) { ring(c, x, y, r - w, r, a0, a1, WHITE); }
