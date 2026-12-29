import { INK, WHITE, BLUE, RED, GOLD, GREEN, ROSE, PURPLE, SKY, reseed, rnd, path, circle, box, satin, ring, cross, run, cord, eyelet, glint } from './stitch.js';

function frequencies(c) {
  // the globe
  const X = 206, Y = 199, R = 88;
  satin(c, circle(X, Y, R), BLUE, { angle: 8 });
  c.save(); c.clip(circle(X, Y, R));
  for (const [d, col] of [
    ['M150 118 q26 -14 52 2 q14 14 -4 26 q-10 8 -6 20 q-16 14 -30 2 q-22 -4 -34 -26z', GREEN],
    ['M186 186 q24 -8 38 10 q12 16 -4 34 q-8 22 -20 34 q-14 -12 -14 -34 q-14 -22 0 -44z', GREEN],
    ['M236 132 q24 -16 60 6 l6 60 q-20 18 -34 2 q-4 -18 -24 -18 q-22 -22 -8 -50z', GREEN],
  ]) { cross(c, path(d), col, { size: 5, ground: '#4d7a63' }); run(c, path(d), { w: 1.2, dash: [4, 2.2] }); }
  c.restore();
  for (const k of [0.36, 0.76]) run(c, path(`M${X} ${Y - R}a${R * k} ${R} 0 0 0 0 ${2 * R}a${R * k} ${R} 0 0 0 0 ${-2 * R}`), { color: WHITE, w: 0.9, dash: [4, 3], alpha: 0.6 });
  run(c, path(`M${X - R} ${Y}H${X + R}`), { color: WHITE, w: 0.9, dash: [4, 3], alpha: 0.6 });
  run(c, circle(X, Y, R + 0.5), { w: 1.7 }); run(c, circle(X, Y, R + 9), { w: 1.2, alpha: 0.75 });
  // waves leaving a station
  for (const r of [16, 27, 38]) run(c, path(`M${262 + r * 0.5} ${170 - r * 0.87}a${r} ${r} 0 0 1 ${r * 0.5} ${r * 0.87}`), { color: RED, w: 2.6, dash: [5, 1.6], alpha: 1 });
  eyelet(c, 260, 171, 8, RED, WHITE);
  // the tuner
  satin(c, box(132, 262, 322, 66, 9), WHITE, { angle: 0, gap: 1.75 });
  cord(c, 'M141 262H445a9 9 0 0 1 9 9V319a9 9 0 0 1 -9 9H141a9 9 0 0 1 -9 -9V271a9 9 0 0 1 9 -9z', { w: 4.6 });
  for (let i = 0; i <= 22; i++) { const x = 148 + i * 10.4, h = i % 4 === 2 ? 19 : 10; cord(c, `M${x} ${277}v${h}`, { w: 2 }); }
  run(c, path('M148 311H377'), { w: 1.3, dash: [6, 3] });
  cord(c, 'M302 255V322', { color: RED, w: 5 }); 
  ring(c, 419, 295, 13, 24, 0, 360, GOLD); satin(c, circle(419, 295, 14), INK, { angle: 20 }); run(c, circle(419, 295, 24), { w: 1.3 }); cord(c, 'M419 295L431 279', { color: WHITE, w: 2.6 });
  // sound, as a loose thread
  cord(c, 'M306 200c10 0 10 -34 20 -34s10 56 20 56s10 -84 20 -84s10 78 20 78s10 -46 20 -46s10 26 18 26h30', { w: 4.4, centre: WHITE }); eyelet(c, 458, 196, 9.5, BLUE, WHITE);
}

function sundry(c) {
  // sun
  for (let a = 0; a < 360; a += 24) { const k = Math.cos(a * Math.PI / 180), s = Math.sin(a * Math.PI / 180); cord(c, `M${396 + k * 36} ${128 + s * 36}L${396 + k * (a % 48 ? 43 : 47)} ${128 + s * (a % 48 ? 43 : 47)}`, { color: RED, w: 3 }); }
  ring(c, 396, 128, 0, 30, 0, 360, GOLD); run(c, circle(396, 128, 30.5), { w: 1.5 });
  // ground
  const hill = path('M92 334V304Q180 276 290 294T468 290V334z'); cross(c, hill, GREEN, { ground: null, keep: () => rnd() > 0.1 }); run(c, path('M92 304Q180 276 290 294T468 290'), { w: 1.5 });
  // posts and line
  cord(c, 'M118 116V306', { color: '#8a6a4a', w: 7 }); cord(c, 'M446 176V300', { color: '#8a6a4a', w: 7 });
  // clothes
  const sheet = path('M142 141Q176 154 212 161L210 262Q174 258 142 246z');
  cross(c, sheet, GOLD, { size: 5, ground: '#ecd9a4', keep: (x, y) => Math.hypot((x - 162) % 34, (y - 176) % 34) > 5 }); run(c, sheet, { w: 1.5 });
  const shirt = path('M242 166L268 171Q279 182 292 174L316 176L342 202L326 219L315 210V276Q278 282 246 274V206L234 215L219 196z');
  satin(c, shirt, BLUE, { angle: 10 }); run(c, shirt, { w: 1.6 }); 
  cross(c, box(262, 206, 35, 25), WHITE, { size: 5, box: [262, 206, 35, 25] });
  const sock = path('M362 180L386 181L385 232Q386 240 398 243Q412 248 408 258Q400 266 380 262Q360 258 361 240z');
  satin(c, sock, RED, { angle: -6 }); satin(c, path('M362 180L386 181V195H362z'), WHITE, { angle: 90 }); run(c, sock, { w: 1.5 });
  cord(c, 'M118 128Q270 200 446 182', { w: 4.4, centre: WHITE });
  for (const [x, y] of [[150, 142], [204, 160], [250, 172], [308, 182], [373, 185]]) cord(c, `M${x} ${y - 8}v17`, { color: ROSE, w: 5 });
  // water leaving
  for (const [x, y] of [[166, 276], [188, 284], [270, 290], [296, 298], [384, 280]]) run(c, path(`M${x} ${y}q-4 5 0 9t0 9`), { color: BLUE, w: 2, dash: [4, 1.6], alpha: 1 });
}

function gamepad(c) {
  cord(c, 'M280 136C280 96 332 124 352 108S420 88 458 118', { w: 5, centre: WHITE }); eyelet(c, 460, 119, 9.5, RED, WHITE);
  const field = path('M96 104H232V198H96z'); cross(c, field, GOLD, { keep: () => rnd() > 0.3 });
  cross(c, circle(420, 262, 62), GREEN, { keep: () => rnd() > 0.25 });
  for (const x of [172, 330]) { const p = box(x, 124, 58, 24, 9); satin(c, p, INK, { angle: 0 }); run(c, p, { w: 1.2 }); }
  const body = path('M176 136Q206 128 234 137H326Q354 128 384 136Q410 144 422 186Q440 246 432 298Q426 328 404 326Q386 322 366 282Q356 262 336 262H224Q204 262 194 282Q174 322 156 326Q134 328 128 298Q120 246 138 186Q150 144 176 136z');
  satin(c, body, BLUE, { angle: 7 }); run(c, body, { w: 1.9 });
  run(c, path('M186 146Q208 140 232 147H328Q352 140 374 146'), { color: WHITE, w: 1.1, dash: [4.5, 3], alpha: 0.75 });
  for (const [x, y] of [[180, 183], [328, 226]]) { ring(c, x, y, 16, 26, 0, 360, GOLD); satin(c, circle(x, y, 17), INK, { angle: 25 }); run(c, circle(x, y, 26), { w: 1.3 }); glint(c, x, y, 13, 195, 262, 3); }
  const pad = path('M222 206H242V218H254V236H242V248H222V236H210V218H222z'); satin(c, pad, WHITE, { angle: 90 }); run(c, pad, { w: 1.4 });
  for (const [x, y, k] of [[382, 162, GOLD], [404, 184, RED], [382, 206, GREEN], [360, 184, ROSE]]) { satin(c, circle(x, y, 11.5), k, { angle: 12 }); run(c, circle(x, y, 11.5), { w: 1.3, dash: [4, 2] }); glint(c, x, y, 8.5, 195, 262, 2.6); }
  cord(c, 'M254 172h16', { color: WHITE, w: 4 }); cord(c, 'M290 172h16', { color: WHITE, w: 4 });
  // a pressed button
  run(c, circle(404, 184, 18), { color: WHITE, w: 1.8, dash: [4.5, 2.6], alpha: 1 });
}

function fuel(c) {
  ring(c, 142, 128, 0, 22, 0, 360, RED); run(c, circle(142, 128, 22.5), { w: 1.4 });
  const tops = [262, 250, 268, 240, 214, 226, 196, 172, 186, 204, 182, 158, 166], w = 24, x0 = 106;
  tops.forEach((y, i) => { const p = box(x0 + i * 27, y, w, 334 - y, 2);
    if (i % 3 === 1) cross(c, p, GOLD, { size: 4.8, ground: '#ecd9a4', box: [x0 + i * 27, y, w, 336 - y] }); else satin(c, p, i === 7 ? RED : i % 3 ? GREEN : GOLD, { angle: 90 + (i % 2 ? 3 : -3) });
    run(c, p, { w: 1.3 }); });
  const mid = tops.map((y, i) => [x0 + i * 27 + w / 2, y - 5]);
  let d = `M88 262L${mid[0]}`; for (let i = 1; i < mid.length; i++) { const [a, b] = [mid[i - 1], mid[i]], m = (a[0] + b[0]) / 2; d += `C${m} ${a[1]} ${m} ${b[1]} ${b[0]} ${b[1]}`; }
  cord(c, d.replace(/,/g, ' ') + 'H466', { w: 7.5, centre: WHITE });
  // the car, on the seventh column's slope
  c.save(); c.translate(296, 171); c.rotate(-0.28);
  const car = path('M-40 -2Q-42 -18 -26 -20L-16 -38Q-13 -42 -7 -42H12Q18 -42 22 -37L32 -21Q46 -19 45 -2z');
  satin(c, car, BLUE, { angle: 4, box: [-60, -60, 120, 80] }); 
  for (const p of [path('M-15 -21L-8 -35H1V-21z'), path('M6 -21V-35H13L23 -21z')]) { satin(c, p, WHITE, { angle: 90, box: [-60, -60, 120, 80] }); run(c, p, { w: 1 }); }
  run(c, car, { w: 1.6 });
  for (const x of [-22, 25]) eyelet(c, x, 0, 10.5, INK, WHITE);
  c.restore();
}

function glass(c) {
  const colors = [RED, GOLD, GREEN, BLUE, PURPLE, ROSE, SKY], y0 = 107, h = 32;
  colors.forEach((k, i) => { const p = box(96, y0 + i * h, 368, 20, 3); if (i % 3 === 1) cross(c, p, k, { box: [96, y0 + i * h, 370, 20] }); else satin(c, p, k, { angle: 0 }); });
  const drop = path('M214 128C264 128 276 166 304 176C326 184 338 164 372 170C410 178 428 212 420 248C410 290 366 306 328 288C300 274 288 268 262 280C214 302 158 288 142 236C126 180 164 128 214 128z');
  c.save(); c.clip(drop); satin(c, box(90, 90, 380, 250), WHITE, { angle: 0 });
  // the same stripes, bent by the glass
  const lens = (x, m, r, k) => k * Math.exp(-(((x - m) / r) ** 2));
  colors.forEach((k, i) => {
    let d = '';
    for (let x = 126; x <= 432; x += 6) {
      const s = Math.min(1, Math.max(0, (x - 250) / 90)), centre = 210 + 22 * s * s * (3 - 2 * s);
      d += `${d ? 'L' : 'M'}${x} ${(centre + (i - 3) * (13 + lens(x, 212, 52, 17) + lens(x, 366, 38, 13))).toFixed(1)}`;
    }
    cord(c, d, { color: k, w: 11 });
  });
  c.restore();
  cord(c, 'M214 128C264 128 276 166 304 176C326 184 338 164 372 170C410 178 428 212 420 248C410 290 366 306 328 288C300 274 288 268 262 280C214 302 158 288 142 236C126 180 164 128 214 128z', { w: 5 });
  glint(c, 212, 208, 66, 192, 258, 8); glint(c, 364, 232, 46, 200, 252, 6.5);
  run(c, path('M226 268Q252 262 262 246'), { color: WHITE, w: 2.4, dash: [6, 2.4], alpha: 1 });
}

function knitware(c) {
  // the chart the motif was drawn on
  const chart = path('M98 116L214 104L226 232L110 244z');
  cross(c, chart, GOLD, { ground: '#ecd9a4', keep: (x, y) => Math.abs(x - 163) / 1.1 + Math.abs(y - 172) > 31 || Math.abs(x - 163) + Math.abs(y - 172) < 11 }); run(c, chart, { w: 1.5 });
  // the jumper, in knit stitches
  const j = path('M256 118Q288 136 320 118L352 128Q372 136 384 168L416 260L384 274L360 214V326H216V214L192 274L160 260L192 168Q204 136 224 128z');
  c.save(); c.fillStyle = '#29466f'; c.fill(j); c.clip(j);
  const W = 8, H = 7.2, motif = ['0001000', '0011100', '0110110', '1100011', '0110110', '0011100', '0001000'];
  for (let r = 0, y = 112; y < 334; y += H, r++) for (let i = 0, x = 156; x < 424; x += W, i++) {
    let k = BLUE; const q = r - 9, m = ((i - 13) % 9 + 9) % 9;
    if (q >= 0 && q < 7 && motif[q][m] === '1') k = WHITE; if (r === 7 || r === 17) k = RED; if ((r === 6 || r === 18) && i % 2) k = GOLD; if (r > 26) k = i % 2 ? BLUE : '#345789';
    c.lineCap = 'round'; const t = 0.94 + rnd() * 0.14;
    for (const s of [-1, 1]) for (const [w, z, o] of [[3.6, 0.66, 0.5], [2.7, t, 0], [0.7, 1.25, -0.6]]) { c.strokeStyle = tone(k, z); c.lineWidth = w; c.beginPath(); c.moveTo(x + 4 + s * 2.9, y + o); c.quadraticCurveTo(x + 4 + s * 2.4, y + 4 + o, x + 4 + s * 0.8, y + 8 + o); c.stroke(); }
  }
  c.restore(); run(c, j, { w: 1.7 }); cord(c, 'M256 118Q288 138 320 118', { color: RED, w: 7 });
  run(c, path('M216 214Q214 190 220 172'), { w: 1.4 }); run(c, path('M360 214Q362 190 356 172'), { w: 1.4 });
  // yarn and needles
  cord(c, 'M392 196L460 300', { color: '#8a6a4a', w: 4.6 }); cord(c, 'M462 192L396 304', { color: '#8a6a4a', w: 4.6 }); eyelet(c, 391, 194, 6, GOLD); eyelet(c, 463, 190, 6, GOLD);
  satin(c, circle(428, 286, 36), RED, { angle: 38, gap: 2.4, length: 80 });
  c.save(); c.clip(circle(428, 286, 36)); satin(c, path('M392 262Q430 268 452 322L420 330Q408 292 388 290z'), RED, { angle: 62, gap: 2.4, length: 80 }); satin(c, path('M420 246Q440 268 470 278V300Q430 294 404 254z'), '#c4573f', { angle: 24, gap: 2.4, length: 80 }); c.restore();
  run(c, circle(428, 286, 36), { w: 1.6 }); cord(c, 'M400 310Q380 336 340 332T262 334', { color: RED, w: 3.4 });
}
const tone = (hex, k) => { const n = parseInt(hex.slice(1), 16); return `rgb(${[n >> 16, (n >> 8) & 255, n & 255].map((v) => Math.round(k < 1 ? v * k : v + (255 - v) * (k - 1)))})`; };

export const cards = {
  frequencies: { top: '04 — TypeScript · Web Audio', title: 'Frequencies', text: 'Live radio from all over the world, on a globe or an FM dial.', draw: frequencies },
  sundry: { top: '05 — React · Three.js', title: 'Sundry', text: 'Works out when your washing will be dry, from the sun on your line.', draw: sundry },
  gamepad: { top: '06 — C++ · Swift · JavaScript', title: 'Gamepad View', text: 'Shows your controller live on stream, for OBS and Joy-Con 2.', draw: gamepad },
  fuel: { top: '07 — TypeScript · React', title: 'Fuel', text: 'Every UAE petrol price since 2015, as a road you can drive along.', draw: fuel },
  glass: { top: '08 — Swift · Metal', title: 'Liquid Glass Lab', text: 'Glass that really bends light, and springs you can throw.', draw: glass },
  knitware: { top: '09 — TypeScript · Canvas', title: 'Knitware', text: 'Draw a motif and see it knitted, down to every stitch.', draw: knitware },
};
export function drawCard(canvas, name, blank) {
  const k = 4, card = cards[name], c = canvas.getContext('2d'); canvas.width = 560 * k; canvas.height = 590 * k; c.scale(k, k);
  c.imageSmoothingQuality = 'high'; c.drawImage(blank, 0, 0, 560, 590); reseed(name.length * 7919 + 13);
  c.save(); card.draw(c); c.restore();
  c.textBaseline = 'alphabetic'; c.fillStyle = '#4b4943'; c.font = '500 16px "Maple Mono"'; c.letterSpacing = '0.01px'; c.fillText(card.top, 32, 48); // any spacing keeps C++ from joining up
  c.fillStyle = '#1b1a17'; c.font = '700 41px "Uncut Sans Variable"'; c.letterSpacing = '-1.6px'; c.fillText(card.title, 32, 427); c.letterSpacing = '0px';
  c.fillStyle = '#45433d'; c.font = '450 20px "Uncut Sans Variable"'; let line = '', y = 463;
  for (const word of card.text.split(' ')) { if (c.measureText(line + word).width > 494) { c.fillText(line.trim(), 32, y); line = ''; y += 28; } line += word + ' '; }
  c.fillText(line.trim(), 32, y);
}
