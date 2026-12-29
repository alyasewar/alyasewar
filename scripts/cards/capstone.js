import { INK, WHITE, BLUE, RED, GOLD, GREEN, ROSE, SKY, reseed, rnd, path, circle, box, satin, ring, cross, run, cord, eyelet } from './stitch.js';

/** The capstone gets a card three columns wide: loose papers, one record, and an approval. */
export const capstone = {
  w: 1720, h: 470, top: 'Capstone — Next.js · PostgreSQL', title: 'Smart Exchange Hub',
  text: 'One shared record for each company a UAE exchange house pays salaries for, in place of paper, chat and notebooks. Built by a team of six.',
};
const PANEL = [32, 32, 1076, 406];

function paper(c, blank) {
  // clean paper from below the picture of the blank card, mirrored so that it has no seams
  const tile = document.createElement('canvas'), t = tile.getContext('2d'), w = 520, h = 130; tile.width = w * 2; tile.height = h * 2;
  for (const [sx, sy] of [[1, 1], [-1, 1], [1, -1], [-1, -1]]) { t.save(); t.translate(sx < 0 ? w * 2 : 0, sy < 0 ? h * 2 : 0); t.scale(sx, sy); t.drawImage(blank, 20, 378, w, h, 0, 0, w, h); t.restore(); }
  c.fillStyle = c.createPattern(tile, 'repeat'); c.fillRect(0, 0, capstone.w, capstone.h);
  // the linen, whose weave repeats every 25 pixels
  const weave = document.createElement('canvas'); weave.width = weave.height = 25; weave.getContext('2d').drawImage(blank, 68, 110, 25, 25, 0, 0, 25, 25);
  const p = box(...PANEL, 8); c.fillStyle = c.createPattern(weave, 'repeat'); c.fill(p); c.strokeStyle = '#c6c2b6'; c.lineWidth = 1; c.stroke(p);
  const [x, y, w2, h2] = PANEL;
  for (const [a, b, i, j] of [[x + 18, y + 18, 1, 1], [x + w2 - 18, y + 18, -1, 1], [x + 18, y + h2 - 18, 1, -1], [x + w2 - 18, y + h2 - 18, -1, -1]]) run(c, path(`M${a + 16 * i} ${b}H${a}V${b + 16 * j}`), { w: 1.6, dash: [5, 2], alpha: 0.68 });
}

function picture(c) {
  const area = (x, y, w, h) => ({ box: [x, y, w, h] });
  cross(c, path('M150 84H330V214H150z'), GOLD, { ...area(150, 84, 180, 130), keep: () => rnd() > 0.32 });
  cross(c, circle(905, 260, 128), GREEN, { ...area(775, 130, 260, 260), keep: () => rnd() > 0.28 });

  // threads that bring everything into one place
  cord(c, 'M250 158C360 120 380 214 470 220', { w: 4.6, centre: WHITE });
  cord(c, 'M296 258C360 262 390 250 470 250', { w: 4.6, centre: WHITE });
  cord(c, 'M250 352C350 392 380 286 470 280', { w: 4.6, centre: WHITE });

  // a licence
  c.save(); c.translate(196, 146); c.rotate(-0.13);
  const licence = box(-52, -66, 104, 132, 3); satin(c, licence, WHITE, { angle: 0, ...area(-52, -66, 104, 132) }); run(c, licence, { w: 1.6 });
  cord(c, 'M-36 -44H22', { color: BLUE, w: 6 }); for (const y of [-26, -12, 2]) run(c, path(`M-36 ${y}H36`), { w: 1.3, dash: [6, 2.6] }); eyelet(c, 24, 38, 13, RED, WHITE); c.restore();
  // an identity card
  c.save(); c.translate(230, 258); c.rotate(0.07);
  const card = box(-68, -42, 136, 84, 8); satin(c, card, GREEN, { angle: 6, ...area(-68, -42, 136, 84) }); run(c, card, { w: 1.6 });
  const photo = box(-54, -26, 38, 50, 3); satin(c, photo, WHITE, { angle: 90, ...area(-54, -26, 38, 50) }); satin(c, circle(-35, -9, 9), INK, { angle: 10, ...area(-46, -20, 24, 24) }); satin(c, path('M-51 24Q-49 4 -35 4T-19 24z'), INK, { angle: 10, ...area(-54, 0, 38, 26) }); run(c, photo, { w: 1.1 });
  cord(c, 'M0 -18H50', { color: WHITE, w: 5 }); run(c, path('M0 0H50M0 14H34'), { color: WHITE, w: 1.6, dash: [6, 2.6] }); c.restore();
  // an envelope
  c.save(); c.translate(176, 354); c.rotate(-0.08);
  const env = box(-70, -42, 140, 84, 4); satin(c, env, SKY, { angle: 0, ...area(-70, -42, 140, 84) }); const flap = path('M-70 -42H70L6 12Q0 17 -6 12z'); satin(c, flap, ROSE, { angle: 24, ...area(-70, -42, 140, 62) }); run(c, flap, { w: 1.4 }); run(c, env, { w: 1.6 }); eyelet(c, 0, 10, 9, GOLD); c.restore();

  // the one record: a folder with its papers in order
  const back = path('M452 142Q452 132 462 132H540L558 152H704Q714 152 714 162V338H452z'); satin(c, back, '#b98a30', { angle: 4, ...area(450, 130, 268, 212) }); run(c, back, { w: 1.7 });
  c.save(); c.translate(590, 190); c.rotate(0.05); const sheet = box(-92, -92, 178, 150, 3); satin(c, sheet, WHITE, { angle: 0, ...area(-92, -92, 178, 150) }); run(c, sheet, { w: 1.5 });
  [[RED, 96], [BLUE, 118], [GREEN, 82]].forEach(([k, w], i) => { ring(c, -74, -68 + i * 22, 0, 5.5, 0, 360, k); cord(c, `M-58 ${-68 + i * 22}h${w}`, { w: 3 }); }); c.restore();
  const front = path('M440 204Q440 194 450 194H716Q727 194 725 205L712 340Q711 350 701 350H464Q454 350 453 340z'); satin(c, front, GOLD, { angle: 7, ...area(438, 192, 292, 160) }); run(c, front, { w: 1.9 }); run(c, path('M452 206H714'), { color: WHITE, w: 1.2, dash: [5, 3] });
  const label = box(486, 238, 150, 58, 4); satin(c, label, WHITE, { angle: 0, ...area(486, 238, 150, 58) }); run(c, label, { w: 1.4 }); cord(c, 'M502 257H588', { color: BLUE, w: 6 }); run(c, path('M502 276H618'), { w: 1.4, dash: [6, 2.6] });
  eyelet(c, 682, 316, 13);

  // and the approval
  cord(c, 'M716 270C770 270 764 236 812 236', { w: 4.6, centre: WHITE });
  c.save(); c.translate(900, 262); c.rotate(-0.04); const form = box(-88, -96, 176, 212, 4); satin(c, form, WHITE, { angle: 0, ...area(-88, -96, 176, 212) }); run(c, form, { w: 1.7 });
  for (let i = 0; i < 4; i++) { const y = -70 + i * 30; ring(c, -64, y, 0, 9, 0, 360, i < 3 ? GREEN : GOLD); if (i < 3) cord(c, `M-68 ${y}l3.4 3.6l5.6 -7.4`, { color: WHITE, w: 2.2 }); run(c, circle(-64, y, 9), { w: 1.1, dash: [3, 1.6] }); run(c, path(`M-44 ${y}H${[36, 14, 40, 8][i]}`), { w: 1.6, dash: [6, 2.6] }); }
  run(c, box(-58, 56, 100, 38, 5), { color: RED, w: 2.6, dash: [6, 2], alpha: 1 }); cord(c, 'M-34 76l12 10l24 -20', { color: RED, w: 5 }); c.restore();
  c.save(); c.translate(994, 236); c.rotate(0.34);
  const knob = circle(0, -78, 21), neck = path('M-9 -62H9Q7 -30 22 -10H-22Q-7 -30 -9 -62z'), foot = box(-46, -12, 92, 30, 6), rubber = box(-40, 18, 80, 11, 2);
  satin(c, neck, BLUE, { angle: 80, ...area(-24, -64, 48, 56) }); run(c, neck, { w: 1.5 }); satin(c, knob, BLUE, { angle: 12, ...area(-22, -100, 44, 44) }); run(c, knob, { w: 1.6 }); ring(c, 0, -78, 11, 15, 195, 262, WHITE);
  satin(c, foot, '#34568c', { angle: 4, ...area(-46, -12, 92, 30) }); run(c, foot, { w: 1.7 }); satin(c, rubber, RED, { angle: 90, ...area(-40, 18, 80, 11) }); run(c, rubber, { w: 1.3 }); c.restore();
}

export function drawCapstone(canvas, blank) {
  const k = 4, { w, h } = capstone, c = canvas.getContext('2d'); canvas.width = w * k; canvas.height = h * k; canvas.style.width = `${w}px`; canvas.style.height = `${h}px`; c.scale(k, k); c.imageSmoothingQuality = 'high';
  paper(c, blank); reseed(4242); picture(c);
  const x = 1192, right = 1688; c.fillStyle = '#4b4943'; c.font = '500 16px "Maple Mono"'; c.fillText(capstone.top, x, 48);
  c.fillStyle = '#1b1a17'; c.font = '700 41px "Uncut Sans Variable"'; c.letterSpacing = '-1.6px'; c.fillText(capstone.title, x, 198); c.letterSpacing = '0px';
  c.fillStyle = '#45433d'; c.font = '450 20px "Uncut Sans Variable"'; let line = '', y = 234;
  for (const word of capstone.text.split(' ')) { if (c.measureText(line + word).width > right - x - 2) { c.fillText(line.trim(), x, y); line = ''; y += 28; } line += word + ' '; } c.fillText(line.trim(), x, y);
  c.fillStyle = '#b9b7ae'; c.fillRect(x, 392, right - x, 1); c.fillStyle = '#1b1a17'; c.font = '500 16px "Maple Mono"'; c.fillText('view repository ↗', x, 426);
}
