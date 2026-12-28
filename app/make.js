// The map maker: cut out an area, choose layers, dress the page, draw on it, export it.
import * as Style from './style.js';
import { join, circle, km, areaKm2 } from './clip.js';
import { PAPERS, paper, frame, drawPage, loadSwatches, png, jpg, pdf } from './page.js';
import * as account from './account.js';

const $ = id => document.getElementById(id), BASE = new URL('../', import.meta.url).href;
const esc = t => String(t).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const slug = t => t.toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, ''), fileName = t => t.toLowerCase().replace(/[^\p{L}\p{M}\p{N}]+/gu, '-').replace(/^-|-$/g, '') || 'map';
const MM = 96 / 25.4;                                      // screen pixels in a millimetre at normal size
const HOME = [88.0, 20.6, 92.7, 26.65];
const CREDIT = { lged: 'LGED roads and boundaries', osm: '© OpenStreetMap contributors (ODbL)', geo: 'City thana lines: geoBoundaries (CC BY 4.0).', site: 'Made with Mapping Bangladesh.' };

// ---------- everything the map is made of, kept in the browser between visits
const FRESH = {
  level: 'upazila', picked: [], around: 'none', outColour: '#64427F', outWidth: 2, tint: true, off: Style.OFF_AT_FIRST, autoLayers: true, detail: 1.4, symbols: 1,
  title: '', subtitle: '', credit: '', autoTitle: true, autoCredit: true, autoTurn: true, titleSize: 22, titleAlign: 'left', paper: 'a4', portrait: false,
  north: true, northStyle: 'arrow', scale: true, scaleText: true, grid: 'off', gridText: true, border: true, plates: true, locator: false,
  legend: true, legendTitle: 'Legend', legendAt: 'side', autoPlace: true, legendCols: 1, legendSize: 1, names: {}, hidden: [],
  at: { north: [1, 0], scale: [0, 1], legend: [1, 1], locator: [0, 0] }, mine: [],
};
const KEY = 'mapbd-make2', S = structuredClone(FRESH);
try { Object.assign(S, JSON.parse(localStorage.getItem(KEY)) || {}); S.at = { ...FRESH.at, ...S.at }; } catch { /* first visit */ }
if (!PAPERS[S.paper]) S.paper = 'a4';
const keep = () => { try { const { shape, ...rest } = S; localStorage.setItem(KEY, JSON.stringify(rest)); } catch { /* private window */ } };

const PLACES = await fetch(BASE + 'places.json').then(r => r.json());
const UPAZILA = new Map(PLACES.filter(p => p.kind === 'upazila').map(p => [p.id, p]));
const UNIONS = new Map();                                  // id -> [id, name, kind, x0, y0, x1, y1]
let unionsReady; const unions = () => unionsReady ||= fetch(BASE + 'areas/index.json').then(r => r.json()).then(l => l.forEach(u => UNIONS.set(u[0], u)));
const files = {}; const file = n => files[n] ||= fetch(`${BASE}areas/${n}.json`).then(r => { if (!r.ok) throw Error('Could not load that area.'); return r.json(); });
const HAS = fetch(BASE + 'areas/has.json').then(r => r.json()).catch(() => null); let has = null;   // which features each upazila has
const LOCATOR = fetch(BASE + 'areas/locator.json').then(r => r.json()).catch(() => null); let locator = null;

// opened from the viewer with an upazila in view
const want = new URLSearchParams(location.search).get('u');
if (want && UPAZILA.has(want)) { Object.assign(S, { level: 'upazila', picked: [{ kind: 'upazila', id: want }], autoTitle: true }); history.replaceState(null, '', location.pathname); }

// ---------- the map
const { layers, ids } = Style.buildLayers(true);
const firstName = layers.findIndex(l => l.type === 'symbol');
const map = new maplibregl.Map({
  container: 'map', attributionControl: false, bounds: HOME, minZoom: 4, maxZoom: 18, dragRotate: false, pitchWithRotate: false, touchPitch: false, preserveDrawingBuffer: true,
  maxCanvasSize: [16384, 16384], fadeDuration: 0, doubleClickZoom: false, style: { version: 8, glyphs: BASE + 'fonts/{fontstack}/{range}.pbf', sources: { ...Style.sources(BASE), ...Style.farSources(BASE) }, layers: [layers[0]] },
});
window.map = map; window.S = S;
map.touchZoomRotate.disableRotation(); map.keyboard.disableRotation();
await new Promise(ok => map.on('load', ok));
await Style.addImages(map);
const none = { type: 'FeatureCollection', features: [] };
for (const s of ['mask', 'cut', 'mine', 'sketch', 'hot']) map.addSource(s, { type: 'geojson', data: none, tolerance: .1 });
layers.slice(1, firstName).forEach(l => map.addLayer(l));
map.addLayer({ id: 'mask', type: 'fill', source: 'mask', paint: { 'fill-color': '#fff', 'fill-antialias': false } });
map.addLayer({ id: 'cut', type: 'line', source: 'cut', layout: { 'line-join': 'round' }, paint: { 'line-color': '#64427F', 'line-width': 2 } });
const mineIs = t => ['==', ['get', 'type'], t];
map.addLayer({ id: 'mine-area', type: 'fill', source: 'mine', filter: mineIs('area'), paint: { 'fill-color': ['get', 'colour'], 'fill-opacity': .28 } });
map.addLayer({ id: 'mine-line', type: 'line', source: 'mine', filter: ['in', ['get', 'type'], ['literal', ['line', 'area']]], layout: { 'line-join': 'round', 'line-cap': 'round' }, paint: { 'line-color': ['get', 'colour'], 'line-width': 2.6 } });
layers.slice(firstName).forEach(l => map.addLayer(l));
map.addLayer({ id: 'mine-point', type: 'circle', source: 'mine', filter: mineIs('point'), paint: { 'circle-radius': 6, 'circle-color': ['get', 'colour'], 'circle-stroke-color': '#fff', 'circle-stroke-width': 1.8 } });
map.addLayer({ id: 'mine-name', type: 'symbol', source: 'mine', filter: ['has', 'img'], layout: { 'icon-image': ['get', 'img'], 'icon-allow-overlap': true, 'icon-anchor': ['match', ['get', 'type'], 'point', 'left', 'center'], 'icon-offset': ['match', ['get', 'type'], 'point', ['literal', [7, 0]], ['literal', [0, 0]]], 'symbol-placement': 'point' } });
map.addLayer({ id: 'hot', type: 'line', source: 'hot', paint: { 'line-color': '#E0722C', 'line-width': 2.5 } });
map.addLayer({ id: 'sketch-fill', type: 'fill', source: 'sketch', filter: ['==', ['geometry-type'], 'Polygon'], paint: { 'fill-color': '#E0722C', 'fill-opacity': .15 } });
map.addLayer({ id: 'sketch', type: 'line', source: 'sketch', paint: { 'line-color': '#E0722C', 'line-width': 2, 'line-dasharray': [2, 1.5] } });
map.addLayer({ id: 'sketch-dot', type: 'circle', source: 'sketch', filter: ['==', ['geometry-type'], 'Point'], paint: { 'circle-radius': 4, 'circle-color': '#fff', 'circle-stroke-color': '#E0722C', 'circle-stroke-width': 2 } });
const ownFilter = Object.fromEntries(layers.map(l => [l.id, l.filter])), NAMES = layers.slice(firstName).map(l => l.id);
const CONTEXT = new Set(['lbl_upazila', 'lbl_upazila~far', 'lbl_district', 'lbl_division']);

// ---------- the page on the desk
let zoomK = 1, cut = null, tab = 'area', tool = null, busy = false, boxes = {}, items = [];
function fitDesk() {                                        // the map keeps its printed size and is only shown smaller
  const d = $('desk').getBoundingClientRect(), [W, H] = paper(S), F = frame(S), gap = innerWidth < 760 ? 12 : 34;
  const s = Math.max(.5, Math.min((d.width - gap * 2) / W, (d.height - gap * 2) / H));          // screen pixels per mm
  Object.assign($('paperbox').style, { width: W * s + 'px', height: H * s + 'px', left: (d.width - W * s) / 2 + 'px', top: Math.max(gap, (d.height - H * s) / 2) + 'px' });
  Object.assign($('hole').style, { left: F.x * s + 'px', top: F.y * s + 'px', width: F.w * s + 'px', height: F.h * s + 'px' });
  const w = Math.round(F.w * MM * S.detail), h = Math.round(F.h * MM * S.detail), el = $('map');
  zoomK = s;
  el.style.transform = `scale(${F.w * s / w},${F.h * s / h})`;
  if (el.offsetWidth !== w || el.offsetHeight !== h) { const at = map.getBounds(); el.style.width = w + 'px'; el.style.height = h + 'px'; map.resize(); if (S.home) fitArea(); else map.fitBounds(at, { duration: 0 }); }
  map.setPixelRatio(Math.max(.6, Math.min(3, devicePixelRatio * F.w * s / w)));
  ink();
}
function view() {
  const F = frame(S), el = $('map'), per = F.w / el.offsetWidth, b = map.getBounds(), c = map.getCenter();
  const mpp = 40075016.686 * Math.cos(c.lat * Math.PI / 180) / (512 * 2 ** map.getZoom());
  return { toMM: p => { const q = map.project(p); return [q.x * per, q.y * per]; }, bounds: [b.getWest(), b.getSouth(), b.getEast(), b.getNorth()], mmPerKm: 1000 / mpp * per, scale: mpp / (per / 1000) };
}
const rowsForLegend = () => items.filter(i => !S.hidden.includes(i.key)).map(i => ({ ...i, label: S.names[i.key] || i.label }));
let inkAsked;
function ink() { if (inkAsked) return; inkAsked = requestAnimationFrame(() => { inkAsked = 0; paintInk(); }); }
function paintInk() {
  const cv = $('ink'), [W, H] = paper(S), r = Math.min(3, devicePixelRatio * 1), k = zoomK * r;
  cv.width = Math.round(W * k); cv.height = Math.round(H * k);
  boxes = drawPage(cv.getContext('2d'), k, S, view(), rowsForLegend(), null, locator);
  if (boxes.side && Math.abs(boxes.side.need - (S.sideW || 0)) > 3) { S.sideW = boxes.side.need; requestAnimationFrame(fitDesk); return; }
  for (const name of ['north', 'scale', 'legend', 'locator']) {
    let el = $('grip-' + name); if (!el) { el = document.createElement('div'); el.id = 'grip-' + name; el.title = 'Drag to move'; $('grips').append(el); grip(el, name); }
    const b = boxes[name]; el.hidden = !b; if (b) Object.assign(el.style, { left: b.x * zoomK + 'px', top: b.y * zoomK + 'px', width: b.w * zoomK + 'px', height: b.h * zoomK + 'px' });
  }
  const v = view().scale; if ($('setScale').options.length) $('setScale').options[0].textContent = '1:' + (+v.toPrecision(3)).toLocaleString('en-US');
}
function grip(el, name) {
  el.onpointerdown = ev => { ev.preventDefault(); el.setPointerCapture(ev.pointerId); el.classList.add('on'); const b = boxes[name], x0 = ev.clientX, y0 = ev.clientY, F = frame(S);
    S.autoPlace = false; el.onpointermove = e => { const f = (v, free) => free > 0 ? Math.max(0, Math.min(1, v / free)) : 0;
      S.at[name] = [f(b.x + (e.clientX - x0) / zoomK - F.x - 3, F.w - b.w - 6), f(b.y + (e.clientY - y0) / zoomK - F.y - 3, F.h - b.h - 6)]; ink(); };
    el.onpointerup = () => { el.onpointermove = null; el.classList.remove('on'); keep(); }; };
}
map.on('move', ink);
map.on('movestart', ev => { if (ev.originalEvent) S.home = false; });

function fitArea(ms = 0) {
  const b = cut ? cut.bbox : HOME, el = $('map'), m = Math.min(el.offsetWidth, el.offsetHeight) * (cut ? .06 : .02);
  S.home = true; map.fitBounds(b, { padding: m, duration: ms });
}

// ---------- cutting
const nameOf = p => p.kind === 'own' ? p.name : p.kind === 'union' ? (UNIONS.get(p.id)?.[1] || 'Union') : p.kind === 'upazila' ? UPAZILA.get(p.id)?.name || p.id : p.id;
const fullName = p => ({ upazila: UPAZILA.get(p.id)?.nomap === 'thana' ? ' Thana' : ' Upazila', district: ' District', division: ' Division', union: UNIONS.get(p.id)?.[2] === 'u' ? ' Union' : '' }[p.kind] ?? '');
async function shapeOf(p) {
  if (p.kind === 'own') return p.g;
  if (p.kind === 'union') return (await file(p.id.split('~')[0])).parts.find(u => u.id === p.id).g;
  return (await file(p.kind === 'upazila' ? p.id : p.kind + '/' + slug(p.id))).g;
}
let run = 0;
async function recut(fit = true) {
  const mine = ++run;
  if (S.picked.some(p => p.kind === 'union')) await unions();
  const got = [], lost = [];
  await Promise.all(S.picked.map(async (p, i) => { try { got[i] = await shapeOf(p); } catch { lost.push(p); } }));
  if (mine !== run) return;
  if (lost.length) { S.picked = S.picked.filter(p => !lost.includes(p)); say('An area could not be loaded and was left out.'); }
  cut = join(got.filter(Boolean)); S.shape = cut && cut.soft;
  map.getSource('mask').setData(cut ? { type: 'Feature', properties: {}, geometry: cut.mask } : none);
  map.getSource('cut').setData(cut ? { type: 'Feature', properties: {}, geometry: cut.geometry } : none);
  if (S.autoTitle) {
    const p = S.picked, up = p.length === 1 && (UPAZILA.get(p[0].id.split('~')[0])), n = p.map(nameOf);
    S.title = !p.length ? 'Bangladesh' : p.length > 4 ? '' : n.length === 1 ? n[0] + fullName(p[0]) : n.slice(0, -1).join(', ') + ' and ' + n[n.length - 1];
    S.subtitle = up ? (p[0].kind === 'union' ? up.name + ' upazila, ' : '') + up.district + ' district' : '';
    $('title').value = S.title; $('subtitle').value = S.subtitle;
  }
  if (S.autoTurn && cut) { const [a, b, c, d] = cut.bbox; // whichever way of the paper shows it larger
    const size = tall => { const F = frame({ ...S, portrait: tall }); return Math.min(F.w / ((c - a) * Math.cos((b + d) * Math.PI / 360)), F.h / (d - b)); };
    S.portrait = size(true) > size(false); radios(); }
  suggest(); chips(); mode(); fitDesk(); if (fit) fitArea(500); keep();
}
function mode() {                                           // what may show outside the cut
  const peek = tab === 'area' && S.around === 'none' && cut;
  $('peek').hidden = !peek;
  map.setPaintProperty('mask', 'fill-opacity', !cut || S.around === 'full' ? 0 : S.around === 'faded' ? .62 : peek ? .8 : 1);
  map.setPaintProperty('bg', 'background-color', !S.tint || (cut && S.around === 'none') ? '#fff' : Style.C.outside);
  map.setPaintProperty('land', 'fill-color', S.tint ? Style.C.land : '#fff');
  map.setPaintProperty('cut', 'line-color', S.outColour); map.setPaintProperty('cut', 'line-width', S.outWidth * S.detail);
  map.setLayoutProperty('cut', 'visibility', S.outWidth ? 'visible' : 'none');
  for (const id of NAMES) {
    const own = ownFilter[id], free = !cut || S.around === 'full' || (S.around === 'faded' && CONTEXT.has(id));
    map.setFilter(id, free ? own || null : ['all', ...(own ? [own] : []), ['within', cut.soft]]);
  }
  $('desk').classList.toggle('picking', tab === 'area' && !tool);
}
function chips() {
  $('chosen').innerHTML = S.picked.map((p, i) => `<li><span>${esc(nameOf(p))}</span><button data-i="${i}" aria-label="Remove ${esc(nameOf(p))}">×</button></li>`).join('') + (S.picked.length > 1 ? '<li><button class="all">Clear all</button></li>' : '');
  $('q').placeholder = { division: 'Find a division…', district: 'Find a district…', upazila: 'Find an upazila…', union: 'Find a union or municipality…' }[S.level];
  const z = S.level === 'union' && map.getZoom() < 9;
  $('pickhint').textContent = S.picked.length ? `${Math.round(areaKm2(cut?.geometry || { type: 'MultiPolygon', coordinates: [] })).toLocaleString('en-US')} km² chosen. Click the map to add or remove more.` : z ? 'Search, or click the map. Zoom in to see the unions.' : `Nothing cut yet: the whole view is used. Search, or click ${S.level === 'upazila' ? 'an upazila' : 'a ' + S.level} on the map.`;
}
const toggle = p => { const i = S.picked.findIndex(q => q.kind === p.kind && q.id === p.id); if (i >= 0) S.picked.splice(i, 1); else S.picked.push(p); return recut(); };
$('chosen').onclick = ev => { const b = ev.target.closest('button'); if (!b) return; if (b.className === 'all') S.picked = []; else S.picked.splice(+b.dataset.i, 1); recut(); };

const HIT = { division: ['land', 'name'], district: ['here', 'id'], upazila: ['here', 'id'], union: ['here-union', 'id'] };
function under(pt) {
  const [layer, key] = HIT[S.level], f = map.queryRenderedFeatures(pt, { layers: [layer] })[0]; if (!f) return null;
  const v = f.properties[key]; if (S.level === 'district') { const d = UPAZILA.get(v)?.district; return d ? { kind: 'district', id: d } : null; }
  return { kind: S.level, id: v };
}

// Zoomed out, the tiles carry no upazila or union shapes yet: look the click up in the area files instead.
const holds = (g, [x, y]) => { let odd = false; for (const p of g.type === 'Polygon' ? [g.coordinates] : g.coordinates) for (const r of p) for (let i = 0, j = r.length - 1; i < r.length; j = i++) if ((r[i][1] > y) !== (r[j][1] > y) && x < (r[j][0] - r[i][0]) * (y - r[i][1]) / (r[j][1] - r[i][1]) + r[i][0]) odd = !odd; return odd; };
async function lookUp(ll) {
  for (const u of UPAZILA.values()) {
    const [a, b, c, d] = u.bbox; if (ll[0] < a || ll[0] > c || ll[1] < b || ll[1] > d) continue;
    const f = await file(u.id).catch(() => null); if (!f || !holds(f.g, ll)) continue;
    if (S.level === 'district') return { kind: 'district', id: u.district }; if (S.level === 'upazila') return { kind: 'upazila', id: u.id };
    const part = f.parts.find(q => holds(q.g, ll)); return part ? { kind: 'union', id: part.id } : null;
  }
  return null;
}
const tooFar = () => S.level !== 'division' && map.getZoom() < (S.level === 'union' ? 9 : 7);

// ---------- drawing, for cutting shapes and for people's own features
let pts = [];
const sketch = more => { const p = more ? [...pts, more] : pts, f = [];
  if (tool === 'rect' && p.length > 1) f.push(box(p[0], p[1])); else if (tool === 'circle' && p.length) f.push(circle(p[0], +$('radius').value || 1));
  else if (p.length > 2 && (tool === 'poly' || tool === 'area')) f.push({ type: 'Polygon', coordinates: [[...p, p[0]]] }); else if (p.length > 1) f.push({ type: 'LineString', coordinates: p });
  map.getSource('sketch').setData({ type: 'FeatureCollection', features: [...f, ...pts.map(c => ({ type: 'Point', coordinates: c }))].map(geometry => ({ type: 'Feature', properties: {}, geometry })) }); };
const box = (a, b) => ({ type: 'Polygon', coordinates: [[a, [b[0], a[1]], b, [a[0], b[1]], a]] });
const HINT = { rect: 'Click two opposite corners.', poly: 'Click the corners. Double-click to finish, Esc to cancel.', circle: 'Set the radius, then click the centre.', point: 'Click where the point goes.', text: 'Click where the words go.', line: 'Click along the line. Double-click to finish, Esc to cancel.', area: 'Click the corners. Double-click to finish, Esc to cancel.' };
function pick(t) {
  tool = tool === t ? null : t; pts = []; sketch(); map.getSource('hot').setData(none);
  for (const b of document.querySelectorAll('#shape button, #tools button')) b.setAttribute('aria-pressed', b.dataset.v === tool);
  $('circlebox').hidden = tool !== 'circle'; $('desk').classList.toggle('drawing', Boolean(tool));
  if (tab === 'area') { if (tool) $('pickhint').textContent = HINT[tool]; else chips(); } $('drawhint').textContent = tab === 'draw' && tool ? HINT[tool] : 'Pick one, then click on the map.';
  mode();
}
function finish() {
  const t = tool, p = pts; let g;
  if (t === 'rect') g = box(p[0], p[1]); else if (t === 'circle') g = circle(p[0], +$('radius').value || 1);
  else if (t === 'poly' || t === 'area') { if (p.length < 3) return; g = { type: 'Polygon', coordinates: [[...p, p[0]]] }; }
  else if (t === 'line') { if (p.length < 2) return; g = { type: 'LineString', coordinates: p }; } else g = { type: 'Point', coordinates: p[0] };
  if (['rect', 'poly', 'circle'].includes(t)) { pick(null); S.picked.push({ kind: 'own', id: 'own' + Date.now(), name: t === 'circle' ? `Circle, ${+$('radius').value} km` : 'My shape', g }); recut(); return; }
  S.mine.push({ type: t, colour: { point: '#D6455D', line: '#D6455D', area: '#2C7FA8', text: '#232733' }[t], name: t === 'text' ? 'Your text' : '', size: 14, g });
  pick(null); mine(); keep(); $('mine').lastElementChild?.querySelector('input[type=text]')?.select();
}
const at = ev => [+ev.lngLat.lng.toFixed(6), +ev.lngLat.lat.toFixed(6)];
map.on('click', async ev => {
  if (tool) { pts.push(at(ev)); if (['circle', 'point', 'text'].includes(tool) || (tool === 'rect' && pts.length === 2)) finish(); else sketch(); return; }
  if (tab !== 'area') return; const p = tooFar() ? await lookUp(at(ev)) : under(ev.point); if (p) toggle(p);
});
map.on('dblclick', ev => { if (['poly', 'line', 'area'].includes(tool)) { ev.preventDefault(); if (pts.length > 1 && String(pts[pts.length - 1]) === String(pts[pts.length - 2])) pts.pop(); finish(); } });
let hot; map.on('mousemove', async ev => {
  if (tool) { if (pts.length || tool === 'circle') { if (tool === 'circle') { pts = [at(ev)]; sketch(); pts = []; } else sketch(at(ev)); } return; }
  if (tab !== 'area') return; const p = under(ev.point), id = p ? p.kind + p.id : ''; if (id === hot) return; hot = id;
  const g = p ? await shapeOf(p).catch(() => null) : null; if (hot === id) map.getSource('hot').setData(g ? { type: 'Feature', properties: {}, geometry: g } : none);
});
map.on('mouseout', () => { hot = ''; map.getSource('hot').setData(none); });
addEventListener('keydown', ev => { if (ev.key === 'Escape' && tool) pick(null); if (ev.key === 'Enter' && tool && ev.target === document.body) finish(); });

function mine() {
  map.getSource('mine').setData({ type: 'FeatureCollection', features: S.mine.flatMap(m => {
    const img = m.name && `txt|${m.size}|${m.type === 'text' ? m.colour : '#232733'}|600|${m.name}`, f = { type: 'Feature', properties: { type: m.type, colour: m.colour }, geometry: m.g };
    if (!img || m.named === false) return [f];
    if (m.type === 'point' || m.type === 'text') { f.properties.img = img; return [f]; }
    const c = m.type === 'line' ? m.g.coordinates[m.g.coordinates.length >> 1] : m.g.coordinates[0].slice(1).reduce((s, q, _, l) => [s[0] + q[0] / l.length, s[1] + q[1] / l.length], [0, 0]);
    return [f, { type: 'Feature', properties: { type: 'name', img }, geometry: { type: 'Point', coordinates: c } }]; }) });
  $('mine').replaceChildren(...S.mine.map((m, i) => { const li = document.createElement('li');
    li.innerHTML = `<input type="color" value="${m.colour}" aria-label="Colour"><input type="text" value="${esc(m.name)}" placeholder="${{ point: 'Name this point', line: 'Name this line', area: 'Name this area', text: 'Words' }[m.type]}" aria-label="Name"><select aria-label="Text size">${[11, 14, 18, 24, 32].map(z => `<option value="${z}" ${z === m.size ? 'selected' : ''}>${{ 11: 'XS', 14: 'S', 18: 'M', 24: 'L', 32: 'XL' }[z]}</option>`).join('')}</select><button aria-label="Delete">×</button>`;
    const [c, n, z, x] = li.children, live = () => { m.colour = c.value; m.name = n.value.replace(/\|/g, '/'); m.size = +z.value; keep(); clearTimeout(li.t); li.t = setTimeout(paintMine, 120); };
    c.oninput = n.oninput = z.onchange = live; x.onclick = () => { S.mine.splice(i, 1); mine(); keep(); }; return li; }));
  legendRows();
}
function paintMine() { const at = document.activeElement, s = at && at.selectionStart, i = [...$('mine').children].findIndex(l => l.contains(at)), k = i >= 0 ? [...$('mine').children[i].children].indexOf(at) : -1;
  mine(); if (i >= 0 && k >= 0) { const e = $('mine').children[i].children[k]; e.focus(); if (s != null && e.type === 'text') e.setSelectionRange(s, s); } }

// ---------- layers
const rows = [];
function seen(key, on) { (ids[key] || []).forEach(id => map.setLayoutProperty(id, 'visibility', on ? 'visible' : 'none')); }
function layersNow() { for (const { key, cb, lab, group } of rows) { const on = !S.off.includes(key); cb.checked = on; lab.classList.toggle('off', !on); seen(key, on); } credit(); }
const setOff = (keys, off) => { const s = new Set(S.off); keys.forEach(k => off ? s.add(k) : s.delete(k)); S.off = [...s]; };
const chosen = () => { S.autoLayers = false; layersNow(); keep(); };
for (const [title, list] of Style.LEGEND) {
  const box = document.createElement('div'); const h = document.createElement('div'); h.className = 'group'; h.innerHTML = `<h2>${title}</h2><button>All on / off</button>`;
  h.lastChild.onclick = () => { const k = list.map(l => l[0]); setOff(k, !k.every(q => S.off.includes(q))); chosen(); }; box.append(h);
  for (const [key, label] of list) { const lab = document.createElement('label'); lab.className = 'row'; lab.innerHTML = `<span class="sw">${Style.swatchSVG(key)}</span><span class="t">${label}</span><input type="checkbox" class="switch">`;
    const cb = lab.lastChild; cb.onchange = () => { setOff([key], !cb.checked); chosen(); }; box.append(lab); rows.push({ key, label, cb, lab }); }
  $('layers').append(box);
}
const ALL = rows.map(r => r.key), group = (...t) => Style.LEGEND.filter(l => t.includes(l[0])).flatMap(l => l[1].map(i => i[0]));
const BOUND = group('Boundaries', 'Headquarters'), AREAS = ['lbl_district', 'lbl_upazila', 'lbl_union'];
const only = keys => { S.off = ALL.filter(k => !keys.includes(k)); };
// A first choice that reads well at the size of the area.  It only sets the switches: whatever is on is drawn, whatever the scale.
const CROWD = [[900, ['bank']], [7000, ['rd_path', 'pond', 'lbl_road', 'lbl_place', 'primary', 'school', 'clinic', 'mosque', 'madrasa', 'high', 'market', 'post', 'fwc', 'ashrayan', 'temple', 'church', 'pagoda']],
  [25000, ['building', 'rd_vb_p', 'rd_vb_k', 'rd_va_p', 'rd_va_k', 'rd_street', 'sight', 'bus', 'fire', 'lbl_union', 'b_municipal', 'hq_union']],
  [60000, ['rd_un_p', 'rd_un_k', 'river_small', 'embankment', 'b_union', 'hq_upazila', 'college', 'police', 'uhc', 'hospital', 'university', 'growth', 'ferry', 'station', 'lbl_upazila', 'lbl_river', 'park', 'works', 'rd_upz_p', 'rd_upz_k']],
  [Infinity, ['b_upazila', 'rd_zila']]];
const size = () => cut ? areaKm2(cut.geometry) : 150000;
function suited() { const a = size(); S.off = []; CROWD.forEach(([, keys], i) => { if (!i || a > CROWD[i - 1][0]) S.off.push(...keys); }); if (a < 25000) S.off.push('lbl_division'); if (a < 900) S.off.push('lbl_district'); S.tint = true; }
function suggest() { if (S.autoLayers) { suited(); layersNow(); } }
const PRESET = {
  fit: () => { S.autoLayers = true; suited(); }, all: () => { S.off = []; S.tint = true; },
  admin: () => { only([...BOUND, ...AREAS]); S.tint = false; }, outline: () => { S.off = [...ALL]; S.tint = false; },
  roads: () => { only([...BOUND, ...group('Roads', 'Rail & embankment'), 'river_wide', 'river_small', 'waterbody', ...AREAS, 'lbl_place', 'lbl_river', 'lbl_road']); S.tint = true; },
  services: () => { only([...BOUND, ...group('Schools', 'Health'), 'rd_national', 'rd_regional', 'rd_zila', 'rd_upz_p', 'river_wide', ...AREAS]); S.tint = true; },
};
$('presets').onclick = ev => { const v = ev.target.dataset.v; if (!v) return; S.autoLayers = false; PRESET[v](); $('tint').checked = S.tint; radios(); layersNow(); mode(); keep(); };

// ---------- legend: what is really on the map now
const LABEL = Object.fromEntries(rows.map(r => [r.key, r.label])), keyOf = {}; for (const [k, l] of Object.entries(ids)) l.forEach(id => { keyOf[id] = k; });
const TOGGLE = { river: 'lbl_river', main: 'lbl_road', street: 'lbl_road' };        // names in the tiles -> their switch
const EDGES = { b_upazila: 1, b_district: 1, b_division: 1 }; let from = { lged: true, osm: false };
function within(all) {                                      // the upazilas on show: those in the cut, or in the whole frame
  const got = new Set();
  if (all) {
    const el = $('map'), w = el.offsetWidth, h = el.offsetHeight, v = map.getBounds();
    UPAZILA.forEach(u => { const x = (u.bbox[0] + u.bbox[2]) / 2, y = (u.bbox[1] + u.bbox[3]) / 2; if (x > v.getWest() && x < v.getEast() && y > v.getSouth() && y < v.getNorth()) got.add(u.id); });
    for (let i = 1; i < 14; i++) for (let j = 1; j < 14; j++) { const f = map.queryRenderedFeatures([w * i / 14, h * j / 14], { layers: ['here'] })[0]; if (f) got.add(f.properties.id); }
    return [...got].map(id => UPAZILA.get(id)).filter(Boolean);
  }
  for (const p of S.picked) {
    if (p.kind === 'upazila') got.add(p.id); else if (p.kind === 'union') got.add(p.id.split('~')[0]);
    else if (p.kind !== 'own') UPAZILA.forEach(u => { if (u[p.kind] === p.id) got.add(u.id); });
    else { const [x0, y0, x1, y1] = p.g.coordinates[0].reduce((b, [x, y]) => [Math.min(b[0], x), Math.min(b[1], y), Math.max(b[2], x), Math.max(b[3], y)], [180, 90, 0, 0]);
      const g = document.createElement('canvas').getContext('2d'), path = new Path2D(); p.g.coordinates[0].forEach(([x, y], i) => i ? path.lineTo((x - x0) * 1e5, (y - y0) * 1e5) : path.moveTo((x - x0) * 1e5, (y - y0) * 1e5));
      for (let i = 1; i < 10; i++) for (let j = 1; j < 10; j++) { const x = x0 + (x1 - x0) * i / 10, y = y0 + (y1 - y0) * j / 10; if (!g.isPointInPath(path, (x - x0) * 1e5, (y - y0) * 1e5)) continue;
        const f = map.queryRenderedFeatures(map.project([x, y]), { layers: ['here'] })[0]; if (f) got.add(f.properties.id); } }
  }
  return [...got].map(id => UPAZILA.get(id)).filter(Boolean);
}
const NAMED = k => k.startsWith('lbl_');
function scan() {
  if (busy || !has) return; const found = new Set(), shape = cut && S.around === 'none', ups = within(!shape), now = { lged: false, osm: false };
  const whole = S.picked.length && S.picked.every(p => ['upazila', 'district', 'division'].includes(p.kind));
  const note = (k, o) => { if (S.off.includes(k)) return; now[o ? 'osm' : 'lged'] = true; if (!EDGES[k] && !NAMED(k)) found.add(k); };
  if ((shape && whole) || ups.length > 3) for (const u of ups) for (const n of has.has[u.id] || []) note(TOGGLE[has.classes[n % 100]] || has.classes[n % 100], n >= 100);
  else {                                                    // a small piece: look at what is really drawn inside it
    const path = shape ? new Path2D() : null, g = document.createElement('canvas').getContext('2d'); let box;
    if (shape) { for (const p of cut.soft.coordinates) for (const r of p) { r.forEach(([x, y], i) => i ? path.lineTo((x - 88) * 1e4, (y - 20) * 1e4) : path.moveTo((x - 88) * 1e4, (y - 20) * 1e4)); path.closePath(); }
      const [a, b, c, d] = cut.bbox, p = map.project([a, d]), q = map.project([c, b]); box = [[p.x, p.y], [q.x, q.y]]; }
    const inside = c => typeof c[0] === 'number' ? g.isPointInPath(path, (c[0] - 88) * 1e4, (c[1] - 20) * 1e4, 'evenodd') : c.some(inside);
    for (const f of box ? map.queryRenderedFeatures(box) : map.queryRenderedFeatures()) { const k = keyOf[f.layer.id], o = f.properties.o || k === 'building'; if (!k || (found.has(k) && now[o ? 'osm' : 'lged'])) continue; if (!shape || inside(f.geometry.coordinates)) note(k, o); }
  }
  {                                                         // which admin outlines really run through or around what is shown
    const dis = new Set(ups.map(u => u.district)), div = new Set(ups.map(u => u.division)), has = k => S.picked.some(p => p.kind === k);
    if (ups.length > 1 || has('upazila')) found.add('b_upazila'); if (dis.size > 1 || has('district')) found.add('b_district'); if (div.size > 1 || has('division')) found.add('b_division');
    if (!shape) { const v = map.getBounds(); if (v.getWest() < 88.6 || v.getNorth() > 26.3 || v.getEast() > 92.3) found.add('b_international'); }
    for (const k in EDGES) if (S.off.includes(k)) found.delete(k); if (S.off.includes('b_international')) found.delete('b_international');
  }
  if (now.osm !== from.osm || now.lged !== from.lged) { from = now; credit(); }
  const next = rows.filter(r => found.has(r.key)).map(r => ({ key: r.key, label: r.label }));
  for (const m of S.mine) if (m.type !== 'text' && m.name) next.push({ key: 'mine:' + m.name, label: m.name, draw: (g, x, y, w, h) => { g.fillStyle = g.strokeStyle = m.colour; g.lineWidth = .6; g.beginPath();
    if (m.type === 'point') { g.arc(x + w / 2, y + h / 2, h * .26, 0, 7); g.fill(); } else if (m.type === 'line') { g.moveTo(x + w * .1, y + h / 2); g.lineTo(x + w * .9, y + h / 2); g.stroke(); } else { g.rect(x + w * .15, y + h * .24, w * .7, h * .52); g.globalAlpha = .28; g.fill(); g.globalAlpha = 1; g.stroke(); } } });
  const same = JSON.stringify(next) === JSON.stringify(items); items = next;
  loadSwatches(items.filter(i => !i.draw).map(i => i.key)).then(ink); if (!same) legendRows();
}
// until something is dragged by hand, each part looks for a corner the cut leaves empty
function tidy() {
  if (!S.autoPlace || busy) return; const V = view(), F = frame(S), corners = [[1, 0], [0, 0], [0, 1], [1, 1]], home = { north: 0, scale: 2, legend: 3, locator: 1 }, taken = new Set();
  const g = document.createElement('canvas').getContext('2d'), path = new Path2D(); let moved = false;
  if (cut) for (const p of cut.soft.coordinates) p[0].forEach((q, i) => { const [x, y] = V.toMM(q); i ? path.lineTo(x * 10, y * 10) : path.moveTo(x * 10, y * 10); });
  for (const name of ['legend', 'locator', 'scale', 'north']) {
    const b = boxes[name]; if (!b) continue; let best = null;
    for (let i = 0; i < 4; i++) { const k = (home[name] + i) % 4; if (taken.has(k)) continue; const [fx, fy] = corners[k], x = 3 + fx * (F.w - b.w - 6), y = 3 + fy * (F.h - b.h - 6); let hit = 0;
      if (cut) for (let u = 0; u <= 6; u++) for (let v = 0; v <= 6; v++) if (g.isPointInPath(path, (x + b.w * u / 6) * 10, (y + b.h * v / 6) * 10)) hit++;
      if (!best || hit < best[1]) best = [k, hit]; if (!hit) break; }
    taken.add(best[0]); const c = corners[best[0]]; if (String(c) !== String(S.at[name])) { S.at[name] = [...c]; moved = true; }
  }
  if (moved) ink();
}
map.on('idle', () => { scan(); tidy(); }); map.on('zoomend', () => { if (tab === 'area' && !tool) chips(); });
function legendRows() {
  if ($('legendItems').contains(document.activeElement)) return;
  $('legendItems').replaceChildren(...items.map(i => { const li = document.createElement('li'); li.innerHTML = `<input type="checkbox" ${S.hidden.includes(i.key) ? '' : 'checked'} aria-label="Show ${esc(i.label)}"><input type="text" value="${esc(S.names[i.key] || i.label)}" aria-label="Name in the legend">`;
    const [c, t] = li.children; c.onchange = () => { S.hidden = S.hidden.filter(k => k !== i.key); if (!c.checked) S.hidden.push(i.key); ink(); keep(); }; t.oninput = () => { if (t.value.trim() && t.value !== i.label) S.names[i.key] = t.value; else delete S.names[i.key]; ink(); keep(); }; return li; }));
}

// ---------- the form
const radios = () => { for (const [id, v] of [['level', S.level], ['around', S.around], ['detail', S.detail], ['portrait', S.portrait]]) for (const b of $(id).children) { b.setAttribute('role', 'radio'); b.setAttribute('aria-checked', String(v) === b.dataset.v); } };
const choose = (id, f) => { $(id).onclick = ev => { const b = ev.target.closest('button'); if (b) { f(b.dataset.v); radios(); keep(); } }; };
choose('level', v => { S.level = v; if (v === 'union') unions(); if (tool) pick(null); $('q').value = ''; $('hits').innerHTML = ''; chips(); });
choose('around', v => { S.around = v; mode(); });
choose('detail', v => { S.detail = +v; fitDesk(); mode(); });
$('tint').checked = S.tint; $('tint').onchange = ev => { S.tint = ev.target.checked; mode(); keep(); };
const symbols = () => { for (const k of Style.POINTS) for (const id of ids[k]) if (!id.includes('-name')) map.setLayoutProperty(id, 'icon-size', Style.iconSize(k, S.symbols)); };
choose('portrait', v => { S.portrait = v === 'true'; S.autoTurn = false; fitDesk(); if (S.home) fitArea(); });
$('shape').onclick = ev => ev.target.dataset.v && pick(ev.target.dataset.v); $('tools').onclick = ev => ev.target.dataset.v && pick(ev.target.dataset.v);
$('paper').innerHTML = Object.entries(PAPERS).map(([k, p]) => `<option value="${k}">${p[0]}</option>`).join('');
$('setScale').innerHTML = '<option value=""></option>' + [10000, 25000, 50000, 75000, 100000, 150000, 200000, 250000, 500000, 1000000, 2000000, 2500000].map(v => `<option value="${v}">1:${v.toLocaleString('en-US')}</option>`).join('');
$('setScale').onchange = ev => { const v = +ev.target.value; ev.target.value = ''; if (!v) return; S.home = false; map.setZoom(map.getZoom() + Math.log2(view().scale / v)); };
$('fit').onclick = () => fitArea(400);
const bind = (id, also) => { const e = $(id), k = id; e.value = S[k]; e.oninput = () => { S[k] = e.type === 'range' || k === 'legendCols' ? +e.value : e.value; if (also) also(); else fitDesk(); keep(); }; };
const typed = () => { S.autoTitle = false; fitDesk(); };
bind('title', typed); bind('subtitle', typed); bind('credit', () => { S.autoCredit = false; fitDesk(); }); bind('titleSize'); bind('titleAlign'); bind('paper', () => { fitDesk(); if (S.home) fitArea(); }); bind('legendTitle', ink); bind('legendAt'); bind('legendCols', ink); bind('legendSize'); bind('symbols', symbols); if (S.symbols !== 1) symbols(); bind('outColour', mode); bind('outWidth', mode);
const PARTS = [['legend', 'Legend'], ['north', 'North arrow', 'northStyle', { arrow: 'Arrow', needle: 'Needle', star: 'Star' }], ['scale', 'Scale bar'], ['scaleText', 'Scale as a ratio'], ['grid', 'Graticule', 'grid', { lines: 'Lines', crosses: 'Crosses', ticks: 'Ticks only' }], ['gridText', 'Graticule numbers'], ['locator', 'Locator map'], ['border', 'Frame'], ['plates', 'White behind parts']];
for (const [k, label, sub, opts] of PARTS) { const d = document.createElement('div'); d.className = 'line'; const on = k === 'grid' ? S.grid !== 'off' : S[k];
  d.innerHTML = `<span class="t">${label}</span>${opts ? `<select aria-label="${label} style">${Object.entries(opts).map(([v, t]) => `<option value="${v}">${t}</option>`).join('')}</select>` : ''}<input type="checkbox" class="switch" aria-label="${label}" ${on ? 'checked' : ''}>`;
  const cb = d.lastChild, sel = d.querySelector('select'), go = () => { if (k === 'grid') S.grid = cb.checked ? sel.value : 'off'; else { S[k] = cb.checked; if (sel) S[sub] = sel.value; } fitDesk(); keep(); }; if (sel && opts[S[sub]]) sel.value = S[sub]; cb.onchange = go; if (sel) sel.onchange = () => { if (k === 'grid') cb.checked = true; go(); }; $('parts').append(d); }
function credit() {                                          // every border is corrected with OpenStreetMap, so it is always named
  if (!S.autoCredit) return; const src = [from.lged || S.picked.length ? CREDIT.lged : '', CREDIT.osm].filter(Boolean).join(' and ');
  const geo = !cut || S.picked.some(p => p.kind === 'upazila' ? UPAZILA.get(p.id)?.nomap === 'thana' : p.kind !== 'union' && PLACES.some(u => u.nomap === 'thana' && u[p.kind] === p.id));
  $('credit').value = S.credit = [`Based on ${src}.`, geo && CREDIT.geo, CREDIT.site].filter(Boolean).join(' '); ink();
}
function show(t) { tab = t; if (tool) pick(null); map.getSource('hot').setData(none); for (const b of $('tabs').children) { const on = b.dataset.tab === t; b.setAttribute('aria-selected', on); $('t-' + b.dataset.tab).hidden = !on; } mode(); }
$('tabs').onclick = ev => ev.target.dataset.tab && show(ev.target.dataset.tab);
$('toggle').onclick = () => { $('side').classList.toggle('shut'); document.body.classList.toggle('shutdesk'); setTimeout(fitDesk, 30); };

// ---------- search
let hits = [], cur = 0;
async function find() {
  const t = $('q').value.trim().toLowerCase(); hits = []; cur = 0; if (!t) { $('hits').innerHTML = ''; return; }
  const rank = n => n.toLowerCase().startsWith(t) ? 0 : 1, lvl = S.level;
  if (lvl === 'union') { await unions(); if ($('q').value.trim().toLowerCase() !== t) return;
    hits = [...UNIONS.values()].filter(u => u[2] !== 'x' && (u[1].toLowerCase().includes(t) || UPAZILA.get(u[0].split('~')[0])?.name.toLowerCase().startsWith(t))).map(u => { const p = UPAZILA.get(u[0].split('~')[0]); return { kind: 'union', id: u[0], name: u[1], note: `${p.name}, ${p.district}` }; });
  } else hits = PLACES.filter(p => p.kind === lvl && (p.name.toLowerCase().includes(t) || (lvl === 'upazila' && p.district.toLowerCase().startsWith(t)))).map(p => ({ kind: lvl, id: p.id || p.name, name: p.name, note: lvl === 'upazila' ? p.district + ' district' : lvl === 'district' ? p.division + ' division' : '' }));
  hits = hits.sort((a, b) => rank(a.name) - rank(b.name) || a.name.localeCompare(b.name)).slice(0, 14); paintHits();
}
const paintHits = () => { $('hits').innerHTML = hits.map((h, i) => `<li><a href="#" data-i="${i}" class="${i === cur ? 'on' : ''}">${esc(h.name)}<small>${esc(h.note)}</small></a></li>`).join(''); };
const take = h => { $('q').value = ''; $('hits').innerHTML = ''; if (!S.picked.some(p => p.kind === h.kind && p.id === h.id)) toggle({ kind: h.kind, id: h.id }); };
$('q').oninput = find; $('hits').onclick = ev => { const a = ev.target.closest('a'); if (a) { ev.preventDefault(); take(hits[+a.dataset.i]); } };
$('q').onkeydown = ev => { if (ev.key === 'ArrowDown' || ev.key === 'ArrowUp') { ev.preventDefault(); cur = Math.max(0, Math.min(hits.length - 1, cur + (ev.key === 'ArrowDown' ? 1 : -1))); paintHits(); } else if (ev.key === 'Enter' && hits[cur]) take(hits[cur]); else if (ev.key === 'Escape') { $('q').value = ''; find(); } };

// ---------- export
const say = t => { $('status').textContent = t; };
const still = () => new Promise(ok => { const go = () => map.loaded() && map.areTilesLoaded() ? ok() : map.once('idle', go); map.once('idle', go); map.triggerRepaint(); setTimeout(ok, 45000); });
async function render(dpi) {
  const [W, H] = paper(S), k = dpi / 25.4, F = frame(S), el = $('map'), was = map.getPixelRatio(), max = map.painter.context.gl.getParameter(map.painter.context.gl.MAX_RENDERBUFFER_SIZE);
  const ratio = Math.min(F.w * k / el.offsetWidth, max / el.offsetWidth, max / el.offsetHeight);
  busy = true;
  try {
    map.getSource('hot').setData(none); map.setPixelRatio(ratio); await still();
    const cv = document.createElement('canvas'); cv.width = Math.round(W * k); cv.height = Math.round(H * k);
    drawPage(cv.getContext('2d'), k, S, view(), rowsForLegend(), map.getCanvas(), await LOCATOR);
    return { cv, short: map.getCanvas().width < F.w * k * .97 };
  } finally { map.setPixelRatio(was); busy = false; }
}
async function exportMap() {
  await account.ready; if (!account.allowed()) { account.signIn(); return; }
  const type = $('format').value, dpi = +$('dpi').value, b = $('export'); b.disabled = true; say('Drawing the map…');
  if (tool) pick(null); const back = tab; if (tab === 'area') show('page');
  try {
    await still(); scan(); paintInk(); tidy(); await loadSwatches(items.filter(i => !i.draw).map(i => i.key));
    const { cv, short } = await render(dpi), blob = type === 'png' ? await png(cv, dpi) : type === 'pdf' ? await pdf(cv, paper(S), S.title || 'Map') : await jpg(cv);
    if (!blob) throw Error('This device ran out of memory. Try 150 dpi.');
    const a = document.createElement('a'); a.href = URL.createObjectURL(blob); a.download = fileName(S.title) + '.' + type; a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 60000);
    window.lastExport = { w: cv.width, h: cv.height, size: blob.size, name: a.download };
    say(`Saved ${a.download} (${(blob.size / 1e6).toFixed(1)} MB).` + (short ? ' This device limits the size, so the map part is a little softer than asked.' : ''));
  } catch (e) { say('The export failed: ' + e.message); } finally { b.disabled = false; if (back === 'area') show('area'); }
}
$('export').onclick = exportMap;

// ---------- start
if (account.on) { await account.ready; account.watch(u => { $('account').innerHTML = `<button>${u ? 'Sign out' : 'Sign in'}</button>`; $('account').firstChild.onclick = () => u ? account.signOut() : account.signIn(); $('account').firstChild.title = u?.email || ''; $('side').inert = account.lock && !u; if (u) say('Signed in as ' + u.email + '.'); else if (account.lock) account.signIn(); }); }
else say('Sign-in is not switched on yet, so export is open to everyone.');
radios(); layersNow(); mine(); fitDesk(); show('area');
has = await HAS; await recut(); fitArea(); LOCATOR.then(l => { locator = l; ink(); });
new ResizeObserver(fitDesk).observe($('desk'));
window.ready = true;
