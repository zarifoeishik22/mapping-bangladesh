// The printed page around the map.  drawPage() draws it for the preview and for the export alike, in millimetres,
// so what people see is what they get.
import { swatchSVG, picture } from './style.js';

export const PAPERS = { a4: ['A4', 297, 210], a3: ['A3', 420, 297], figure: ['Figure for a report', 160, 115], slide: ['Slide, 16:9', 254, 142.9], square: ['Square', 200, 200] };
const INK = '#232733', SOFT = '#5C6070', FONT = 'Anek, "Anek Bangla", sans-serif', PT = 25.4 / 72;

export function paper(S) {
  const [, w, h] = PAPERS[S.paper];
  return S.portrait && w !== h ? [h, w] : [w, h];
}

/** where the map sits on the page, in mm */
export function frame(S) {
  const [W, H] = paper(S), small = Math.min(W, H) < 150, m = small ? 5 : 9;
  const grid = S.grid !== 'off' && S.gridText ? (small ? 4 : 5) : 0;
  let top = m, bottom = m + (S.credit ? 5 : 0), right = m;
  if (S.title) top += titleSize(S) * PT * 1.25;
  if (S.subtitle) top += titleSize(S) * PT * .72;
  if (S.title || S.subtitle) top += 2;
  if (S.legend && S.legendAt === 'side') right += sideWidth(S) + 3;
  return { x: m + grid, y: top + grid, w: W - m - right - grid * 2, h: H - top - bottom - grid * 2, side: W - right + 3 };
}
const sideWidth = S => Math.min(paper(S)[0] * .27, 58, S.sideW || 58);      // sideW: what the legend turned out to need
export const titleSize = S => S.titleSize * Math.min(1, Math.min(...paper(S)) / 210 + .15);

const swatches = {};
export async function loadSwatches(keys) {
  await Promise.all(keys.filter(k => !swatches[k]).map(async k => {
    const s = swatchSVG(k);
    if (s) swatches[k] = await picture(s.replace(/<svg[^>]*?viewBox="([^"]+)"[^>]*>/, '<svg xmlns="http://www.w3.org/2000/svg" width="360" height="240" viewBox="$1">')).catch(() => null);
  }));
}

const NICE = [1, 2, 5, 10, 15, 20, 30, 60, 120, 300];                 // graticule steps, minutes
const dms = (v, pos, neg) => { const m = Math.round(Math.abs(v) * 60), d = Math.floor(m / 60); return `${d}°${m % 60 ? String(m % 60).padStart(2, '0') + '′' : ''}${v < 0 ? neg : pos}`; };
const nice = v => { const p = 10 ** Math.floor(Math.log10(v)); return [1, 2, 5, 10].map(q => q * p).filter(q => q <= v).pop() || p; };

/**
 * g: canvas context, k: pixels per mm, S: page settings, V: the view {toMM(lngLat)->[x,y] in the frame, bounds, mmPerKm, scale},
 * items: legend rows, mapImage: the finished map (export) or null (preview: the live map shows through a hole).
 * Returns the boxes of the movable parts, in mm.
 */
export function drawPage(g, k, S, V, items, mapImage, locator) {
  const [W, H] = paper(S), F = frame(S), boxes = {};
  g.save(); g.scale(k, k);
  g.fillStyle = '#fff';
  if (mapImage) { g.fillRect(0, 0, W, H); g.imageSmoothingQuality = 'high'; g.drawImage(mapImage, F.x, F.y, F.w, F.h); }
  else { g.beginPath(); g.rect(0, 0, W, H); g.rect(F.x, F.y, F.w, F.h); g.fill('evenodd'); }
  const text = (t, x, y, size, o = {}) => { g.font = `${o.weight || 400} ${size}px ${FONT}`; g.fillStyle = o.colour || INK; g.textAlign = o.align || 'left'; g.textBaseline = o.base || 'alphabetic'; g.fillText(t, x, y); };
  const wide = (t, size, weight = 400) => { g.font = `${weight} ${size}px ${FONT}`; return g.measureText(t).width; };

  // graticule
  if (S.grid !== 'off') {
    const [x0, y0, x1, y1] = V.bounds, want = Math.max(2, F.w / 45);
    let step = NICE.find(m => (x1 - x0) * 60 / m <= want) || 300;
    if (S.gridStep) step = S.gridStep;
    if ((x1 - x0) * 60 / step > 60) step = NICE.find(m => (x1 - x0) * 60 / m <= 60) || 300;
    const at = (a, b) => { const o = []; for (let i = Math.ceil(a * 60 / step); i * step / 60 <= b; i++) o.push(i * step / 60); return o; };
    const xs = at(x0, x1).map(v => [V.toMM([v, y0])[0] + F.x, v]), ys = at(y0, y1).map(v => [V.toMM([x0, v])[1] + F.y, v]);
    g.strokeStyle = S.grid === 'lines' ? 'rgba(60,66,84,.42)' : INK; g.lineWidth = S.grid === 'lines' ? .13 : .22;
    g.beginPath();
    if (S.grid === 'lines') { for (const [x] of xs) { g.moveTo(x, F.y); g.lineTo(x, F.y + F.h); } for (const [y] of ys) { g.moveTo(F.x, y); g.lineTo(F.x + F.w, y); } }
    if (S.grid === 'crosses') for (const [x] of xs) for (const [y] of ys) { g.moveTo(x - 1.6, y); g.lineTo(x + 1.6, y); g.moveTo(x, y - 1.6); g.lineTo(x, y + 1.6); }
    for (const [x] of xs) { g.moveTo(x, F.y); g.lineTo(x, F.y - 1.2); g.moveTo(x, F.y + F.h); g.lineTo(x, F.y + F.h + 1.2); }
    for (const [y] of ys) { g.moveTo(F.x, y); g.lineTo(F.x - 1.2, y); g.moveTo(F.x + F.w, y); g.lineTo(F.x + F.w + 1.2, y); }
    g.stroke();
    if (S.gridText) {
      const z = Math.min(W, H) < 150 ? 2 : 2.5, inX = xs.filter(([x]) => x > F.x + 5 && x < F.x + F.w - 5), inY = ys.filter(([y]) => y > F.y + 5 && y < F.y + F.h - 5);
      for (const [x, v] of inX) { text(dms(v, 'E', 'W'), x, F.y - 1.8, z, { align: 'center', colour: SOFT }); text(dms(v, 'E', 'W'), x, F.y + F.h + 1.7 + z * .75, z, { align: 'center', colour: SOFT }); }
      for (const [y, v] of inY) for (const [x, turn] of [[F.x - 1.9, -1], [F.x + F.w + 1.9, 1]]) { g.save(); g.translate(x, y); g.rotate(turn * Math.PI / 2); text(dms(v, 'N', 'S'), 0, 0, z, { align: 'center', colour: SOFT }); g.restore(); }
    }
  }
  if (S.border) { g.strokeStyle = INK; g.lineWidth = .3; g.strokeRect(F.x, F.y, F.w, F.h); }

  // title and credit
  const T = titleSize(S) * PT; let y = Math.min(W, H) < 150 ? 5 : 9;
  const tx = S.titleAlign === 'center' ? W / 2 : F.x;
  if (S.title) { y += T * .86; let size = T; while (wide(S.title, size, 700) > W - 14 && size > 2) size *= .96; text(S.title, tx, y, size, { weight: 700, align: S.titleAlign }); y += T * .39; }
  if (S.subtitle) { y += T * .42; let size = T * .54; while (wide(S.subtitle, size) > W - 14 && size > 1.6) size *= .96; text(S.subtitle, tx, y, size, { colour: SOFT, align: S.titleAlign }); }
  if (S.credit) { let size = 2.35; while (wide(S.credit, size) > W - 12 && size > 1.2) size *= .96; text(S.credit, F.x, H - (Math.min(W, H) < 150 ? 3.5 : 6), size, { colour: SOFT }); }

  // movable parts: placed by the fraction of free space left and above them, so they stay put when the page changes
  const place = (name, w, h) => { const [fx, fy] = S.at[name], m = 3; const b = { x: F.x + m + fx * Math.max(0, F.w - w - 2 * m), y: F.y + m + fy * Math.max(0, F.h - h - 2 * m), w, h }; boxes[name] = b; return b; };
  const plate = b => { if (!S.plates) return; g.fillStyle = 'rgba(255,255,255,.9)'; g.beginPath(); g.roundRect(b.x, b.y, b.w, b.h, 1.2); g.fill(); };

  if (S.north) {
    const h = 13, b = place('north', 10, h), cx = b.x + 5; plate(b);
    if (S.northStyle === 'arrow') {
      g.beginPath(); g.moveTo(cx, b.y + 4.4); g.lineTo(cx - 2.7, b.y + 12); g.lineTo(cx, b.y + 10.2); g.closePath(); g.fillStyle = INK; g.fill();
      g.beginPath(); g.moveTo(cx, b.y + 4.4); g.lineTo(cx + 2.7, b.y + 12); g.lineTo(cx, b.y + 10.2); g.closePath(); g.lineWidth = .25; g.strokeStyle = INK; g.fillStyle = '#fff'; g.fill(); g.stroke();
    } else if (S.northStyle === 'needle') {
      g.strokeStyle = INK; g.lineWidth = .5; g.beginPath(); g.moveTo(cx, b.y + 12); g.lineTo(cx, b.y + 5); g.moveTo(cx - 1.7, b.y + 7.4); g.lineTo(cx, b.y + 4.8); g.lineTo(cx + 1.7, b.y + 7.4); g.stroke();
    } else {
      const cy = b.y + 8.1; g.fillStyle = INK;
      for (let i = 0; i < 4; i++) { g.save(); g.translate(cx, cy); g.rotate(i * Math.PI / 2); g.beginPath(); g.moveTo(0, i ? -3 : -4); g.lineTo(-.9, -.9); g.lineTo(0, 0); g.closePath(); g.fill(); g.beginPath(); g.moveTo(0, i ? -3 : -4); g.lineTo(.9, -.9); g.lineTo(0, 0); g.closePath(); g.lineWidth = .18; g.strokeStyle = INK; g.stroke(); g.restore(); }
    }
    text('N', cx, b.y + 3.6, 3.6, { weight: 700, align: 'center' });
  }

  if (S.scale) {
    const aim = Math.min(46, F.w * .3), kmLong = nice(aim / V.mmPerKm), len = kmLong * V.mmPerKm, unit = kmLong < 1 ? 'm' : 'km', n = kmLong < 1 ? kmLong * 1000 : kmLong;
    const h = S.scaleText ? 9.6 : 6.4, b = place('scale', len + 9, h), x = b.x + 3, y0 = b.y + 4.2; plate(b);
    g.strokeStyle = INK; g.lineWidth = .25;
    for (let i = 0; i < 4; i++) { g.fillStyle = i % 2 ? '#fff' : INK; g.fillRect(x + len * i / 4, y0, len / 4, 1.1); } g.strokeRect(x, y0, len, 1.1);
    const label = v => String(+v.toFixed(2)); text('0', x, y0 - .9, 2.5, { align: 'center' }); text(label(n / 2), x + len / 2, y0 - .9, 2.5, { align: 'center' }); text(label(n) + ' ' + unit, x + len, y0 - .9, 2.5, { align: 'center' });
    if (S.scaleText) text('Scale 1:' + (+V.scale.toPrecision(3)).toLocaleString('en-US'), x + len / 2, y0 + 4.3, 2.5, { align: 'center', colour: SOFT });
  }

  if (S.locator && locator) {
    const [lx0, ly0, lx1, ly1] = locator.bbox, h = Math.min(38, F.h * .32), s = h / (ly1 - ly0), c = Math.cos(23.8 * Math.PI / 180), w = (lx1 - lx0) * c * s, b = place('locator', w + 3, h + 3); plate(b);
    const put = ([x, y]) => [b.x + 1.5 + (x - lx0) * c * s, b.y + 1.5 + (ly1 - y) * s];
    const path = list => { g.beginPath(); for (const poly of list) for (const r of poly) { r.forEach((p, i) => i ? g.lineTo(...put(p)) : g.moveTo(...put(p))); g.closePath(); } };
    g.lineJoin = 'round';
    for (const d of locator.districts) { path(d); g.fillStyle = '#F1EEE7'; g.fill(); g.strokeStyle = '#B9B4A8'; g.lineWidth = .08; g.stroke(); }
    if (S.shape) { path(S.shape.coordinates); g.fillStyle = '#64427F'; g.fill('evenodd'); g.strokeStyle = '#64427F'; g.lineWidth = .35; g.stroke(); }
    else { const [a, e] = [put([V.bounds[0], V.bounds[3]]), put([V.bounds[2], V.bounds[1]])]; g.strokeStyle = '#64427F'; g.lineWidth = .5; g.strokeRect(a[0], a[1], e[0] - a[0], e[1] - a[1]); }
  }

  if (S.legend && items.length) {
    const side = S.legendAt === 'side', z = 2.75 * S.legendSize, row = z * 1.62, sw = row * 1.35, head = S.legendTitle ? row * 1.35 : row * .3, room = (side ? F.h : F.h - 6) - head - 2;
    const per = Math.max(3, Math.min(Math.ceil(items.length / S.legendCols), Math.floor(room / row)));
    const cols = []; for (let i = 0; i < items.length; i += per) cols.push(items.slice(i, i + per));
    const widths = cols.map(c => Math.max(...c.map(i => wide(i.label, z))) + sw + 3.2);
    let w = Math.max(widths.reduce((a, b) => a + b, 0) + 3, S.legendTitle ? wide(S.legendTitle, z * 1.12, 700) + 5 : 0), h = head + Math.max(...cols.map(c => c.length)) * row + 2.4, shrink = 1;
    let b;
    if (side) { shrink = Math.min(1, Math.min(W * .27, 58) / w); b = { x: F.side, y: F.y, w: w * shrink, h: h * shrink }; boxes.side = { ...b, need: w }; }
    else { shrink = Math.min(1, F.w * .6 / w); b = place('legend', w * shrink, h * shrink); plate(b); }
    g.save(); g.translate(b.x, b.y); g.scale(shrink, shrink);
    if (S.legendTitle) text(S.legendTitle, 2.4, row * 1.02, z * 1.12, { weight: 700 });
    let x = 2.2;
    cols.forEach((c, i) => { c.forEach((it, j) => { const y0 = head + j * row + .6, img = it.draw ? null : swatches[it.key];
      if (it.draw) it.draw(g, x, y0, sw, row); else if (img) g.drawImage(img, x, y0 + (row - sw * 2 / 3) / 2, sw, sw * 2 / 3);
      text(it.label, x + sw + 1.3, y0 + row / 2, z, { base: 'middle' }); }); x += widths[i]; });
    g.restore();
  }
  g.restore();
  return boxes;
}

// ---------- files
const u32 = n => [n >>> 24, n >>> 16 & 255, n >>> 8 & 255, n & 255];
const CRC = (() => { const t = []; for (let n = 0; n < 256; n++) { let c = n; for (let i = 0; i < 8; i++) c = c & 1 ? 0xEDB88320 ^ c >>> 1 : c >>> 1; t[n] = c >>> 0; } return a => { let c = ~0; for (const b of a) c = t[(c ^ b) & 255] ^ c >>> 8; return ~c >>> 0; }; })();

/** PNG with its real size written in, so Word places an A4 map at A4 size */
export async function png(canvas, dpi) {
  const raw = new Uint8Array(await (await new Promise(ok => canvas.toBlob(ok, 'image/png'))).arrayBuffer());
  const ppm = Math.round(dpi / .0254), body = [0x70, 0x48, 0x59, 0x73, ...u32(ppm), ...u32(ppm), 1];
  return new Blob([raw.slice(0, 33), new Uint8Array([...u32(9), ...body, ...u32(CRC(body))]), raw.slice(33)], { type: 'image/png' });
}
export const jpg = canvas => new Promise(ok => canvas.toBlob(ok, 'image/jpeg', .94));

/** one-page PDF holding the finished page */
export async function pdf(canvas, [W, H], title) {
  const img = new Uint8Array(await (await jpg(canvas)).arrayBuffer()), enc = new TextEncoder(), parts = [], at = []; let size = 0;
  const put = d => { const b = typeof d === 'string' ? enc.encode(d) : d; parts.push(b); size += b.length; };
  const obj = (n, d) => { at[n] = size; put(`${n} 0 obj\n`); (Array.isArray(d) ? d : [d]).forEach(put); put('\nendobj\n'); };
  const w = +(W / PT).toFixed(2), h = +(H / PT).toFixed(2), draw = `q ${w} 0 0 ${h} 0 0 cm /I Do Q`;
  const hex = 'FEFF' + [...title].flatMap(c => c.length > 1 ? [c.charCodeAt(0), c.charCodeAt(1)] : [c.charCodeAt(0)]).map(c => c.toString(16).padStart(4, '0')).join('').toUpperCase();
  put('%PDF-1.4\n%\u00e2\u00e3\n');
  obj(1, '<</Type/Catalog/Pages 2 0 R>>'); obj(2, '<</Type/Pages/Kids[3 0 R]/Count 1>>');
  obj(3, `<</Type/Page/Parent 2 0 R/MediaBox[0 0 ${w} ${h}]/Resources<</XObject<</I 5 0 R>>>>/Contents 4 0 R>>`);
  obj(4, `<</Length ${draw.length}>>stream\n${draw}\nendstream`);
  obj(5, [`<</Type/XObject/Subtype/Image/Width ${canvas.width}/Height ${canvas.height}/ColorSpace/DeviceRGB/BitsPerComponent 8/Filter/DCTDecode/Length ${img.length}>>stream\n`, img, '\nendstream']);
  obj(6, `<</Title<${hex}>/Producer(Mapping Bangladesh)>>`);
  const x = size; put(`xref\n0 7\n0000000000 65535 f \n${at.slice(1).map(a => String(a).padStart(10, '0') + ' 00000 n \n').join('')}trailer<</Size 7/Root 1 0 R/Info 6 0 R>>\nstartxref\n${x}\n%%EOF`);
  return new Blob(parts, { type: 'application/pdf' });
}
