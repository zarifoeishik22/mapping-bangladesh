// The look of the map, shared by the viewer (index.html) and the map maker (make/): colours, zoom levels, symbols,
// layers, and the legend that names them.

// ---------- the site's own map style
export const C = {
  outside: '#EEEBE4', land: '#FCFBF7', village: '#F3E0D5', water: '#A9D6EA', stream: '#90C7E0',
  bUnion: '#937AAE', intl: '#3B3340', bank: '#B08A66', rail: '#5F5F6B', char: '#F0E5C6', forest: '#D2E5C0', hill: '#E9E0D2', bUpazila: '#64427F', wash: '#9467BD',
  building: '#D0AF9D', park: '#DBEACB', works: '#EAE3E9', metro: '#7A5C8E', street: ['#FFFFFF', '#C3BEB3'], path: '#B7AC9B',
  national: ['#FFAB3D', '#B9650C'], zila: ['#FFD45C', '#BF8E15'], regional: ['#FFC04A', '#B87A0E'], upz: ['#F79B85', '#C6624C'], un: ['#FFFFFF', '#8793AA'], vill: '#A89E90',
};

// ---------- what appears at which zoom: the country first, then more as you go closer
export const FROM = {
  rd_regional: 6.5, hq_district: 6.5, b_upazila: 7, railway: 7.5, rd_zila: 8, lbl_river: 8.5, metro: 9, lbl_upazila: 9.3, hq_upazila: 9.3, station: 9.5, rd_upz_p: 9.6, rd_upz_k: 9.6,
  settlement: 10, b_union: 10.3, b_municipal: 10.3, hq_union: 10.6, growth: 10.6, lbl_union: 10.8, ferry: 10.8, embankment: 11.2,
  river_small: 11.6, rd_un_p: 11.6, rd_un_k: 11.6, market: 11.8, uhc: 11.8, police: 11.8, college: 11.8, post: 11.8, fwc: 11.8, bus: 11.8, hospital: 11.8, university: 11.8,
  rd_street: 12, lbl_place: 12.3, sight: 12.4, lbl_road: 12.5,
  rd_va_p: 12.6, rd_va_k: 12.6, fire: 12.6, high: 12.8, madrasa: 12.8, mosque: 12.8, clinic: 12.8, ashrayan: 12.8, temple: 12.8, church: 12.8, pagoda: 12.8,
  pond: 13, rd_path: 13, rd_vb_p: 13.4, rd_vb_k: 13.4, primary: 13.5, school: 13.5, bank: 13.8, building: 14,
};
// ---------- the map maker shows whatever is switched on, from any distance.  class -> the zoom from which the ordinary tiles
// hold every feature of it, and the theme of far/ tiles used below that (the same numbers as in scripts/build_tiles.py)
export const THEMES = { land: 9, road: 10, lane: 10, khal: 10, pond: 10, point: 10, name: 10 };
const all = (theme, list) => Object.fromEntries(Object.entries(list).map(([c, z]) => [c, [z, theme]]));
const FAR = {
  ...all('land', { river_wide: 10, forest: 10, hill: 10, char: 10, settlement: 10, waterbody: 11, park: 11, works: 11 }), pond: [13, 'pond'], river_small: [11, 'khal'],
  ...all('road', { rd_regional: 6, rd_zila: 7, railway: 7, metro: 8, rd_upz_p: 9, rd_upz_k: 9, b_union: 10, b_municipal: 10, embankment: 11, rd_un_p: 11, rd_un_k: 11 }),
  ...all('lane', { rd_va_p: 12, rd_va_k: 12, rd_street: 12, rd_vb_p: 13, rd_vb_k: 13, rd_path: 13 }),
  ...all('point', { hq_district: 6, airport: 6, hq_upazila: 8, station: 8, ferry: 9, hq_union: 10, growth: 10, bus: 10, market: 11, uhc: 11, police: 11, college: 11, post: 11, fwc: 11, hospital: 11, university: 11, fire: 11,
    high: 12, madrasa: 12, mosque: 12, clinic: 12, ashrayan: 12, temple: 12, church: 12, pagoda: 12, sight: 12, primary: 13, school: 13, bank: 13 }),
  ...all('name', { lbl_upazila: 8, lbl_union: 10, lbl_place: 12, river: 8, main: 13, street: 13 }),
};
export const from = k => FROM[k] || 0;
const grow = (...s) => ['interpolate', ['exponential', 1.45], ['zoom'], ...s];

// ---------- roads: size and colour say the class; solid = pucca, dashed = katcha
const Z = [6, 9, 11, 14, 16], EDGE = { 6: .4, 9: .7, 11: 1.2, 12: .8, 14: 2, 16: 2.6 };          // EDGE: the darker rim, both sides together
export const ROADS = [   // least important first
  { c: 'rd_path', z: [13, 16], w: [.7, 2], col: C.path, katcha: true },
  { c: 'rd_vb_p', z: [13.4, 16], w: [.8, 2.4], col: C.vill },
  { c: 'rd_vb_k', z: [13.4, 16], w: [.8, 2.4], col: C.vill, katcha: true },
  { c: 'rd_va_p', z: [12.5, 14, 16], w: [1, 2, 3.8], col: C.vill },
  { c: 'rd_va_k', z: [12.5, 14, 16], w: [1, 2, 3.8], col: C.vill, katcha: true },
  { c: 'rd_street', z: [12, 14, 16], w: [.6, 2.2, 6], col: C.street, cased: true },
  { c: 'rd_un_k', w: [.3, .5, .9, 3, 6], col: C.un, cased: true, katcha: true },
  { c: 'rd_un_p', w: [.3, .5, .9, 3, 6], col: C.un, cased: true },
  { c: 'rd_upz_k', w: [.3, .5, 1.2, 4, 8], col: C.upz, cased: true, katcha: true },
  { c: 'rd_upz_p', w: [.3, .5, 1.2, 4, 8], col: C.upz, cased: true },
  { c: 'rd_zila', w: [.5, 1, 2.1, 5.2, 9.5], col: C.zila, cased: true },
  { c: 'rd_regional', w: [.8, 1.4, 2.6, 6.2, 11], col: C.regional, cased: true },
  { c: 'rd_national', w: [1.2, 1.8, 3.2, 7.4, 13], col: C.national, cased: true },
];

// ---------- map symbols, drawn here: a round badge and a white pictogram
const stroke = (d, w = 1.5) => `<path d="${d}" fill="none" stroke="#fff" stroke-width="${w}" stroke-linecap="round" stroke-linejoin="round"/>`;
const solid = d => `<path d="${d}" fill="#fff"/>`;
const svg = body => `<svg xmlns="http://www.w3.org/2000/svg" width="96" height="96" viewBox="0 0 24 24">${body}</svg>`;
const badge = (colour, art) => svg(`<circle cx="12" cy="12" r="10" fill="${colour}" stroke="#fff" stroke-width="1.6"/>${art}`);
const EDU = '#5A68C9', HEALTH = '#D6455D', PUBLIC = '#53657A', TRADE = '#138A72';
export const ICON = {
  primary: badge(EDU, stroke('M6.8 8.4c1.9-.6 3.8-.2 5.2 1c1.4-1.2 3.3-1.6 5.2-1v7c-1.9-.5-3.8-.1-5.2 1c-1.4-1.1-3.3-1.5-5.2-1zM12 9.6v6.6', 1.3)),
  high: badge(EDU, solid('M5.8 10.4L12 7.6l6.2 2.8L12 13.2z') + stroke('M8.6 12.6v2.6c1.9 1.5 4.9 1.5 6.8 0v-2.6', 1.4)),
  college: badge(EDU, solid('M6.4 10L12 6.6l5.6 3.4z') + stroke('M8.3 11.6v4M12 11.6v4M15.7 11.6v4M6.8 17h10.4', 1.4)),
  madrasa: badge(EDU, solid('M13.8 6.8a5.4 5.4 0 1 0 3.3 8.9a4.6 4.6 0 0 1-3.3-8.9z')),
  mosque: badge('#2F7D5B', solid('M7.5 17v-3.5c0-2.4 2.6-3.2 4.5-5.7c1.9 2.5 4.5 3.3 4.5 5.7V17z')),
  clinic: badge(HEALTH, solid('M10.4 6.8h3.2v3.6h3.6v3.2h-3.6v3.6h-3.2v-3.6H6.8v-3.2h3.6z')),
  uhc: badge(HEALTH, stroke('M8.6 7.4v9.2M15.4 7.4v9.2M8.6 12h6.8', 2.2)),
  fwc: badge(HEALTH, solid('M12 17c-3.2-2.1-5.4-3.8-5.4-6.1a2.8 2.8 0 0 1 5.4-1.1a2.8 2.8 0 0 1 5.4 1.1c0 2.3-2.2 4-5.4 6.1z')),
  police: badge(PUBLIC, solid('M12 6.4l5 1.9v3.6c0 2.8-2 4.6-5 5.8c-3-1.2-5-3-5-5.8V8.3z') + `<path d="M12 8.8l.9 2 2.2.2-1.6 1.5.5 2.1-2-1.1-2 1.1.5-2.1-1.6-1.5 2.2-.2z" fill="${PUBLIC}"/>`),
  post: badge(PUBLIC, stroke('M6.6 8.4h10.8v7.4H6.6zM6.8 8.8l5.2 4.2 5.2-4.2', 1.4)),
  market: badge(TRADE, solid('M6.4 11.2h11.2l-1.4 5.8H7.8z') + stroke('M9.2 11l2-4M14.8 11l-2-4', 1.4)),
  growth: badge(TRADE, solid('M6.2 10.6l1.3-3.4h9l1.3 3.4z') + stroke('M7.8 11.8v5h8.4v-5M11 16.8v-2.8h2v2.8', 1.4)),
  ashrayan: badge('#9A6A41', stroke('M6.2 12L12 7l5.8 5M8.2 11v6h7.6v-6', 1.6)),
  hq_union: svg(`<circle cx="12" cy="12" r="5" fill="#fff" stroke="${C.bUpazila}" stroke-width="2.6"/>`),
  hq_district: badge('#3E2A55', stroke('M12 6.4a5.6 5.6 0 1 0 0 11.2a5.6 5.6 0 0 0 0-11.2z', 1.6) + solid('M12 9.6a2.4 2.4 0 1 0 0 4.8a2.4 2.4 0 0 0 0-4.8z')),
  school: badge(EDU, solid('M12 8.6a3.4 3.4 0 1 0 0 6.8a3.4 3.4 0 0 0 0-6.8z')),
  airport: badge('#4A5E86', solid('M12 5.8c.7 0 1 .8 1 1.7v2.7l4.6 2.7v1.5l-4.6-1.4v2.6l1.3 1v1.1L12 17.2l-2.3.5v-1.1l1.3-1V13l-4.6 1.4v-1.5L11 10.2V7.5c0-.9.3-1.7 1-1.7z')),
  station: badge('#4A5E86', solid('M8.3 6.8h7.4a1 1 0 0 1 1 1v6.2a1.4 1.4 0 0 1-1.4 1.4H8.7a1.4 1.4 0 0 1-1.4-1.4V7.8a1 1 0 0 1 1-1z') + `<path d="M8.9 8.6h6.2v2.7H8.9z" fill="#4A5E86"/>` + stroke('M9 17.3l1-1.6M15 17.3l-1-1.6', 1.2)),
  ferry: badge('#2C7FA8', solid('M6.3 12.2l5.7-1.9 5.7 1.9-1.6 3.7H7.9z') + stroke('M9.2 10.6V8.4h5.6v2.2M12 8.2V6.6', 1.3)),
  bus: badge('#4A5E86', solid('M8 7h8a1 1 0 0 1 1 1v7H7V8a1 1 0 0 1 1-1z') + `<path d="M8.3 8.6h7.4v3H8.3z" fill="#4A5E86"/>` + stroke('M8.8 16.3v.6M15.2 16.3v.6', 1.6)),
  hospital: badge('#B93350', solid('M10.4 6.8h3.2v3.6h3.6v3.2h-3.6v3.6h-3.2v-3.6H6.8v-3.2h3.6z')),
  university: badge(EDU, solid('M5.6 9.8L12 6.8l6.4 3L12 12.8z') + stroke('M8.3 11.8v4.4h7.4v-4.4M17.6 10.4v4', 1.3)),
  fire: badge('#C4512D', solid('M12.4 6c.3 2.4 3.6 3.6 3.6 7a4 4 0 0 1-8 0c0-1.5.8-2.6 1.7-3.4c.1 1 .5 1.5 1.1 1.8c-.2-2 .3-4 1.6-5.4z')),
  temple: badge('#B0662B', solid('M12 5.8l1.2 3.2h1.6l1 3h1.2v4.8H7v-4.8h1.2l1-3h1.6z') + `<path d="M11 13.6h2v3.2h-2z" fill="#B0662B"/>`),
  church: badge('#6D6FA3', solid('M11.2 5.8h1.6v1.5h1.5v1.5h-1.5v1.6l3.7 2.5v3.9H7.5v-3.9l3.7-2.5V8.8H9.7V7.3h1.5z')),
  pagoda: badge('#A87D1E', solid('M12 5.6l.9 2.8 3 1.6-1.5.3 2.6 2.7-1.5.2v3.6h-7v-3.6L7 13l2.6-2.7L8.1 10l3-1.6z')),
  sight: badge('#7A5C8E', stroke('M7 16.8h10M8 9.2h8L12 6.6zM8.9 9.6v5.6M12 9.6v5.6M15.1 9.6v5.6', 1.3)),
  bank: badge('#5C6B53', stroke('M7 16.8h10', 1.4) + '<text x="12" y="14.6" font-family="Arial" font-size="8.5" font-weight="700" fill="#fff" text-anchor="middle">৳</text>'),
  hq_upazila: badge(C.bUpazila, solid('M12 6.4l1.6 3.6 3.9.4-2.9 2.6.8 3.9-3.4-2-3.4 2 .8-3.9-2.9-2.6 3.9-.4z')),
};
export const POINTS = ['bank', 'school', 'primary', 'clinic', 'madrasa', 'sight', 'pagoda', 'church', 'temple', 'high', 'mosque', 'ashrayan', 'post', 'college', 'fire', 'university', 'police', 'fwc', 'bus', 'hospital', 'uhc', 'market', 'growth', 'ferry', 'station', 'airport', 'hq_union', 'hq_upazila', 'hq_district'];   // least important first
const MUST = new Set(['market', 'growth', 'hq_union', 'hq_upazila', 'hq_district']);   // never hidden by their own names

// Some names are in English, some in Bangla.  MapLibre cannot join Bangla letters, so Bangla names are
// drawn by the browser into small pictures (textImage) and placed as icons.
const bn = (size, colour, weight = 600) => ['concat', `txt|${size}|${colour}|${weight}|`, ['get', 'b']];
const HALO = { 'text-halo-color': 'rgba(252,251,247,.95)', 'text-halo-width': 1.8 };
function names(add) {
  const both = (key, tile, id, sl, minzoom, o) => {
    const placed = o.along ? { 'symbol-placement': 'line', 'symbol-spacing': o.along } : { 'symbol-sort-key': ['coalesce', ['get', 'r'], 0] }, is = ['==', ['get', 'c'], tile];
    if (!o.latin) add(key, { id, type: 'symbol', 'source-layer': sl, minzoom, filter: ['all', is, ['has', 'n']],
      layout: { 'text-field': ['get', 'n'], 'text-font': [o.font], 'text-size': o.size, 'text-max-width': 8, 'text-letter-spacing': o.space || 0, ...placed }, paint: { 'text-color': o.colour, ...HALO } }, tile);
    add(key, { id: id + '-bn', type: 'symbol', 'source-layer': sl, minzoom, filter: ['all', is, ['has', 'b']],
      layout: { 'icon-image': bn(o.px, o.colour, o.weight || 600), 'icon-rotation-alignment': o.along ? 'map' : 'viewport', 'icon-keep-upright': true, ...placed } }, tile);
  };
  both('lbl_road', 'main', 'roadname', 'roadname', 12.5, { along: 320, font: 'Anek Medium', size: 11.5, px: 13, colour: '#6A5D49', weight: 500 });
  both('lbl_road', 'street', 'streetname', 'roadname', 14.5, { along: 260, font: 'Anek Medium', size: 11, px: 12, colour: '#6A6358', weight: 500 });
  both('lbl_river', 'river', 'rivername', 'rivername', 8.5, { along: 420, font: 'Anek Medium', size: ['interpolate', ['linear'], ['zoom'], 9, 11, 14, 14.5], px: 14, colour: '#2E7598', space: .06, weight: 500 });
  both('lbl_place', 'lbl_place', 'placename', 'label', 11.8, { latin: true, px: 14, colour: '#454A55', weight: 500 });
}

// "txt|size|colour|weight|words" -> a crisp picture of the words, in any script
export function textImage(id) {
  const [, size, colour, weight, ...rest] = id.split('|'), words = rest.join('|'), R = 4, px = +size * R, pad = 3 * R;
  const cv = document.createElement('canvas'), g = cv.getContext('2d', { willReadFrequently: true });
  const font = `${weight} ${px}px Anek, "Anek Bangla", sans-serif`;
  g.font = font;
  const lines = words.split('\n'), wide = Math.max(1, ...lines.map(t => g.measureText(t).width)), lead = px * 1.2;
  cv.width = Math.ceil(wide + pad * 2); cv.height = Math.ceil(lead * lines.length + pad * 2);
  g.font = font; g.textAlign = 'center'; g.textBaseline = 'middle'; g.lineJoin = 'round';
  lines.forEach((t, i) => { const y = pad + lead * (i + .54);
    g.strokeStyle = 'rgba(252,251,247,.96)'; g.lineWidth = 3.4 * R; g.strokeText(t, cv.width / 2, y);
    g.fillStyle = colour; g.fillText(t, cv.width / 2, y); });
  return { image: g.getImageData(0, 0, cv.width, cv.height), pixelRatio: R };
}

// lines get finer and symbols smaller towards the country view, down to coloured dots
const thinner = (e, k) => Array.isArray(e) && e[0] === 'interpolate' && e[3] > 6 ? [...e.slice(0, 3), 5, e[4] * k, ...e.slice(3)] : e;
const HELD = /^(ferry|station|airport)-name$/;                              // names of stations are too long for a small-scale map
const BIG = new Set(['hq_district', 'hq_upazila', 'airport', 'growth', 'station', 'uhc']);
export const iconSize = (c, k = 1) => ['interpolate', ['linear'], ['zoom'], ...[[5, .12], [7, .2], [9, .32], [10.5, .47], [12, .66], [14, .94], [16, 1.15]].flatMap(([z, v]) => [z, k * (BIG.has(c) ? Math.min(1.15, v * 1.5) : v)])];

// ---------- map layers, bottom to top.  ids: legend class -> map layer ids
// everywhere: the map maker's version, in which nothing waits for a zoom level and no symbol gives way to another
export function buildLayers(everywhere = false) {
  const layers = [{ id: 'bg', type: 'background', paint: { 'background-color': C.outside } }];
  const ids = {};                                   // legend class -> map layer ids
  const keep = (c, l) => { layers.push(l); if (c) (ids[c] ||= []).push(l.id); };
  const add = (c, l, tile = c) => {
    if (l.type !== 'background') l.source ||= 't';
    if (!everywhere) { if (from(c) && !l.minzoom) l.minzoom = from(c); return keep(c, l); }
    delete l.minzoom; delete l.maxzoom;
    if (c === 'settlement') l.paint['fill-color'] = ['interpolate', ['linear'], ['zoom'], 6, '#E3B49B', 9, '#E9C5B2', 11.5, C.village];     // small pale patches vanish from afar
    if (HELD.test(l.id)) l.minzoom = 9.5;
    if (l.type === 'line') l.paint['line-width'] = thinner(l.paint['line-width'], c.startsWith('b_') ? .35 : .1);
    if (l.type === 'symbol' && ICON[c]) Object.assign(l.layout, { 'icon-size': iconSize(c), 'icon-allow-overlap': true, 'icon-ignore-placement': true });
    const f = FAR[tile]; if (!f) return keep(c, l);
    keep(c, { ...l, id: l.id + '~far', source: 'far-' + f[1], maxzoom: Math.max(f[0], l.minzoom || 0) }); keep(c, { ...l, minzoom: Math.max(f[0], l.minzoom || 0) });
  };
  const is = c => ['==', ['get', 'c'], c];
  const round = { 'line-join': 'round', 'line-cap': 'round' }, butt = { 'line-join': 'round' };
  const area = (c, colour) => add(c, { id: c, type: 'fill', 'source-layer': 'area', filter: is(c), paint: { 'fill-color': colour, 'fill-antialias': false } });
  const way = (c, id, o) => add(c, { id, type: 'line', 'source-layer': 'line', filter: is(c), ...o });

  add(null, { id: 'land', type: 'fill', 'source-layer': 'division', paint: { 'fill-color': C.land } });
  add('river_wide', { id: 'sea', type: 'fill', 'source-layer': 'sea', paint: { 'fill-color': C.water, 'fill-antialias': false } }, 'sea');     // the sea and the channels between the islands
  area('hill', C.hill); area('forest', C.forest); area('park', C.park); area('works', C.works); area('settlement', C.village); area('char', C.char); area('pond', C.water); area('waterbody', C.water); area('river_wide', C.water);
  add('building', { id: 'building', type: 'fill', source: 'buildings', 'source-layer': 'building', paint: { 'fill-color': everywhere ? ['interpolate', ['linear'], ['zoom'], 7, '#B07F69', 11, '#BC917D', 14, C.building] : C.building, 'fill-antialias': false } });
  add('building', { id: 'building-edge', type: 'line', source: 'buildings', 'source-layer': 'building', paint: { 'line-color': '#B28F7D', 'line-width': ['interpolate', ['linear'], ['zoom'], 15, 0, 17, .9] } });
  way('river_small', 'river_small', { layout: round, paint: { 'line-color': C.stream, 'line-width': grow(11, .8, 16, 3) } });
  way('embankment', 'embankment', { layout: butt, paint: { 'line-color': C.bank, 'line-width': grow(11, 1.2, 16, 4) } });
  way('embankment', 'embankment-ticks', { layout: butt, paint: { 'line-color': C.bank, 'line-width': grow(11, 3.5, 16, 10), 'line-dasharray': [.18, 1.1] } });
  way('railway', 'railway', { layout: round, paint: { 'line-color': C.rail, 'line-width': grow(7, .7, 9, 1.4, 11, 2.2, 16, 5) } });
  way('railway', 'railway-ties', { layout: butt, paint: { 'line-color': '#fff', 'line-width': grow(7, .2, 9, .6, 11, 1, 16, 3), 'line-dasharray': [3, 3] } });

  way('metro', 'metro', { layout: round, paint: { 'line-color': C.metro, 'line-width': grow(9, 1.2, 11, 2, 16, 5) } });

  const stops = (z, w) => grow(...z.flatMap((v, i) => [v, w[i]]));
  for (const r of ROADS) if (r.cased)
    way(r.c, r.c + '-casing', { layout: round, paint: { 'line-color': r.col[1], 'line-width': stops(r.z || Z, r.w.map((w, i) => w + EDGE[(r.z || Z)[i]])) } });
  for (const r of ROADS) {
    const width = stops(r.z || Z, r.w);
    if (!r.cased) {
      way(r.c, r.c, { layout: r.katcha ? butt : round, paint: { 'line-color': r.col, 'line-width': width, ...(r.katcha && { 'line-dasharray': [3, 1.8] }) } });
    } else if (!r.katcha) {
      way(r.c, r.c, { layout: round, paint: { 'line-color': r.col[0], 'line-width': width } });
    } else {
      way(r.c, r.c + '-bed', { layout: round, paint: { 'line-color': '#fff', 'line-width': width } });
      way(r.c, r.c, { layout: butt, paint: { 'line-color': r.col === C.un ? r.col[1] : r.col[0], 'line-width': width, 'line-dasharray': [2.2, 1.6] } });
    }
  }
  way('b_union', 'b_union', { layout: butt, paint: { 'line-color': C.bUnion, 'line-width': grow(10, .8, 11, 1.1, 14, 1.7, 16, 2.4), 'line-dasharray': [4, 2.5] } });
  way('b_municipal', 'b_municipal', { layout: round, paint: { 'line-color': C.bUpazila, 'line-width': grow(10, 1, 11, 1.4, 16, 3), 'line-dasharray': [.1, 2] } });
  const outline = (c, sl, id, paint) => add(c, { id, type: 'line', 'source-layer': sl, layout: round, paint });
  outline('b_upazila', 'upazila', 'b_upazila-wash', { 'line-color': C.wash, 'line-opacity': ['interpolate', ['linear'], ['zoom'], 9, 0, 10, .2], 'line-width': grow(9, 4, 11, 7, 14, 12, 16, 16) });
  outline('b_upazila', 'upazila', 'b_upazila', { 'line-color': C.bUpazila, 'line-opacity': ['interpolate', ['linear'], ['zoom'], 7, .35, 10, .9], 'line-width': grow(7, .4, 9, .8, 11, 1.6, 14, 2.4, 16, 3.2) });
  outline('b_district', 'district', 'b_district', { 'line-color': '#4F3369', 'line-opacity': .85, 'line-width': grow(5, .5, 7, .9, 9, 1.7, 11, 2.8, 16, 5) });
  outline('b_division', 'division', 'b_division', { 'line-color': '#35214A', 'line-width': grow(5, 1.1, 7, 1.8, 9, 2.6, 11, 3.8, 16, 6.5) });
  way('b_international', 'b_international', { layout: round, paint: { 'line-color': C.intl, 'line-width': grow(5, 1.2, 9, 2.4, 11, 3.2, 16, 6) } });
  add(null, { id: 'here-union', type: 'fill', 'source-layer': 'union', minzoom: 9, paint: { 'fill-opacity': 0 } });
  add(null, { id: 'here', type: 'fill', 'source-layer': 'upazila', paint: { 'fill-opacity': 0 } });   // tells which upazila is in view

  names(add);
  const ICON_SIZE = ['interpolate', ['linear'], ['zoom'], 6, .55, 9, .68, 11, .8, 13, .92, 15, 1.08, 17, 1.25];
  for (const c of POINTS) add(c, { id: c, type: 'symbol', 'source-layer': 'point', filter: is(c),
    layout: { 'icon-image': c, 'icon-size': ICON_SIZE, 'icon-allow-overlap': MUST.has(c), 'icon-ignore-placement': MUST.has(c), 'icon-padding': 0 } });

  for (const c of ['ferry', 'station', 'airport']) add(c, { id: c + '-name', type: 'symbol', 'source-layer': 'point', minzoom: c === 'airport' ? 8.5 : 11.5, filter: ['all', is(c), ['has', 'n']],
    layout: { 'text-field': ['get', 'n'], 'text-font': ['Anek Medium'], 'text-size': 11, 'text-offset': [0, 1.1], 'text-anchor': 'top', 'text-max-width': 8 }, paint: { 'text-color': '#3D4F75', ...HALO } });

  const name = (c, o) => add(c, { id: c, type: 'symbol', 'source-layer': 'label', filter: ['all', is(c), ['has', 'n']],
    layout: { 'text-field': ['get', 'n'], 'symbol-sort-key': ['coalesce', ['get', 'r'], 0], 'text-font': [o.font], 'text-size': o.size, 'text-anchor': ['get', 'anchor'], 'text-max-width': 10,
      'text-letter-spacing': o.space || 0, 'text-transform': o.upper ? 'uppercase' : 'none',
      'text-offset': ['match', ['get', 'anchor'], 'bottom', ['literal', [0, -o.gap]], 'top', ['literal', [0, o.gap]], ['literal', [0, 0]]] },
    paint: { 'text-color': o.colour, ...HALO } });
  name('lbl_place', { font: 'Anek Medium', size: ['interpolate', ['linear'], ['zoom'], 12, 11.5, 16, 15], colour: '#4C515C', gap: .95 });
  name('lbl_union', { font: 'Anek SemiBold', size: ['interpolate', ['linear'], ['zoom'], 11, 11.5, 16, 17], colour: '#57417A', upper: true, space: .12, gap: .75 });
  name('lbl_upazila', { font: 'Anek Bold', size: ['interpolate', ['linear'], ['zoom'], 9, 13, 11, 19, 16, 28], colour: '#1D2130', gap: .75 });
  const region = (id, kind, o) => add(id, { id, type: 'symbol', 'source-layer': 'admin_label', filter: ['==', ['get', 'k'], kind], minzoom: o.from, maxzoom: o.to,
    layout: { 'text-field': ['get', 'name'], 'text-font': [o.font], 'text-size': o.size, 'text-transform': o.upper ? 'uppercase' : 'none', 'text-letter-spacing': o.space || 0 },
    paint: { 'text-color': o.colour, ...HALO } });
  region('lbl_district', 'district', { from: 6.8, to: 9.3, font: 'Anek SemiBold', size: ['interpolate', ['linear'], ['zoom'], 6, 10.5, 9, 15], colour: '#3D2A52' });
  region('lbl_division', 'division', { from: 0, to: 6.8, font: 'Anek Bold', size: 14, colour: '#35214A', upper: true, space: .14 });
  return { layers, ids };
}

export const sources = base => ({
  t: { type: 'vector', tiles: [base + 'tiles/{z}/{x}/{y}.pbf'], minzoom: 4, maxzoom: 13, bounds: [87.9, 20.5, 92.8, 26.7] },
  buildings: { type: 'vector', tiles: [base + 'building/{z}/{x}/{y}.pbf'], minzoom: 4, maxzoom: 14, bounds: [87.9, 20.5, 92.8, 26.7] },     // from afar: fewer, larger squares of the same total area
});
export const farSources = base => Object.fromEntries(Object.entries(THEMES).map(([t, z]) => ['far-' + t, { type: 'vector', tiles: [`${base}far/${t}/{z}/{x}/{y}.pbf`], minzoom: 4, maxzoom: z, bounds: [87.9, 20.5, 92.8, 26.7] }]));

const uri = s => 'data:image/svg+xml;charset=utf-8,' + encodeURIComponent(s);
export const picture = s => new Promise((ok, bad) => { const i = new Image(); i.onload = () => ok(i); i.onerror = bad; i.src = uri(s); });
export async function addImages(map) {
  map.on('styleimagemissing', ev => { if (!ev.id.startsWith('txt|') || map.hasImage(ev.id)) return; const t = textImage(ev.id); map.addImage(ev.id, t.image, { pixelRatio: t.pixelRatio }); });
  await Promise.all([document.fonts.load('600 16px "Anek Bangla"', '\u0995'), document.fonts.load('500 16px "Anek Bangla"', '\u0995'), document.fonts.load('600 16px Anek'), document.fonts.load('500 16px Anek'), document.fonts.load('700 16px Anek')]);
  await Promise.all(POINTS.map(async k => map.addImage(k, await picture(ICON[k]), { pixelRatio: 4 })));
}

// ---------- legend swatches
const art = (body) => `<svg width="30" height="20" viewBox="0 0 30 20">${body}</svg>`;
const seg = (colour, width, dash, cap = 'round') => `<path d="M3 10H27" stroke="${colour}" stroke-width="${width}" stroke-linecap="${cap}" ${dash ? `stroke-dasharray="${dash}"` : ''}/>`;
const LEGEND_W = { rd_regional: 4.5, rd_national: 5, rd_zila: 4, rd_upz_p: 3.2, rd_upz_k: 3.2, rd_un_p: 2.8, rd_un_k: 2.8, rd_va_p: 2, rd_va_k: 2, rd_vb_p: 1.2, rd_vb_k: 1.2, rd_street: 2.4, rd_path: 1.2 };
export function swatchSVG(c) {
  const d = { innerHTML: '' };
  const r = ROADS.find(r => r.c === c);
  if (ICON[c]) d.innerHTML = `<svg width="30" height="20" viewBox="0 0 30 20"><g transform="translate(5 0) scale(.8333)">${ICON[c].replace(/<svg[^>]*>|<\/svg>/g, '')}</g></svg>`;
  else if (r) {
    const wd = LEGEND_W[c];
    d.innerHTML = art(!r.cased ? seg(r.col, wd, r.katcha && '5 3', r.katcha ? 'butt' : 'round')
      : seg(r.col[1], wd + 2) + (r.katcha ? seg('#fff', wd) + seg(r.col === C.un ? r.col[1] : r.col[0], wd, '5 3', 'butt') : seg(r.col[0], wd)));
  }
  else if (c === 'b_district') d.innerHTML = art(seg('#4F3369', 3));
  else if (c === 'b_division') d.innerHTML = art(seg('#35214A', 4.5));
  else if (c === 'b_upazila') d.innerHTML = art(`<g opacity=".22">${seg(C.wash, 9)}</g>` + seg(C.bUpazila, 2.2));
  else if (c === 'b_union') d.innerHTML = art(seg(C.bUnion, 1.6, '6 3', 'butt'));
  else if (c === 'b_municipal') d.innerHTML = art(seg(C.bUpazila, 2.2, '.1 5'));
  else if (c === 'b_international') d.innerHTML = art(seg(C.intl, 3.5));
  else if (c === 'railway') d.innerHTML = art(seg(C.rail, 4) + seg('#fff', 2, '6 6', 'butt'));
  else if (c === 'embankment') d.innerHTML = art(seg(C.bank, 1.8) + seg(C.bank, 8, '1.5 5', 'butt'));
  else if (c === 'waterbody') d.innerHTML = art(`<ellipse cx="15" cy="10" rx="10" ry="6" fill="${C.water}"/>`);
  else if (c === 'forest') d.innerHTML = art(`<path d="M5 14L8 6l8-2 4 3 6-1 1 8-7 3-9-2z" fill="${C.forest}" stroke="#AFCB98"/>`);
  else if (c === 'hill') d.innerHTML = art(`<path d="M4 16L11 6l4 5 3-4 8 9z" fill="${C.hill}" stroke="#CBBDA6"/>`);
  else if (c === 'char') d.innerHTML = art(`<ellipse cx="15" cy="10" rx="11" ry="5.5" fill="${C.char}" stroke="#DCCB9A"/>`);
  else if (c === 'river_wide') d.innerHTML = art(`<path d="M4 13C9 4 13 6 16 10s8 5 11-3" fill="none" stroke="${C.water}" stroke-width="5.5" stroke-linecap="round"/>`);
  else if (c === 'river_small') d.innerHTML = art(`<path d="M4 13C9 4 13 6 16 10s8 5 11-3" fill="none" stroke="${C.stream}" stroke-width="1.8" stroke-linecap="round"/>`);
  else if (c === 'settlement') d.innerHTML = art(`<path d="M5 14L8 6l8-2 4 3 6-1 1 8-7 3-9-2z" fill="${C.village}" stroke="#DDBFAE"/>`);
  else if (c === 'building') d.innerHTML = art(`<path d="M6 5h7v6H6zM16 4h8v4h-3v5h-5zM7 14h6v3H7zM17 15h7v3h-7z" fill="${C.building}" stroke="#B28F7D" stroke-width=".8"/>`);
  else if (c === 'metro') d.innerHTML = art(seg(C.metro, 3.2));
  else if (c === 'park') d.innerHTML = art(`<path d="M5 14L8 6l8-2 4 3 6-1 1 8-7 3-9-2z" fill="${C.park}" stroke="#BCD3A6"/>`);
  else if (c === 'works') d.innerHTML = art(`<path d="M5 15V5h8v3h12v7z" fill="${C.works}" stroke="#CDBFCA"/>`);
  else if (c === 'pond') d.innerHTML = art(`<rect x="7" y="6" width="7" height="8" rx="1" fill="${C.water}"/><rect x="17" y="8" width="6" height="5" rx="1" fill="${C.water}"/>`);
  else {
    const t = { lbl_union: ['AB', 600, '#57417A', 11], lbl_upazila: ['Ab', 700, '#1D2130', 14], lbl_place: ['Ab', 500, '#4C515C', 12], lbl_division: ['AB', 700, '#35214A', 12], lbl_district: ['Ab', 600, '#3D2A52', 13],
      lbl_road: ['Ab', 500, '#6A5D49', 12], lbl_river: ['Ab', 500, '#2E7598', 13] }[c];
    d.innerHTML = art(t ? `<text x="15" y="14.5" text-anchor="middle" font-family="Anek, sans-serif" font-weight="${t[1]}" font-size="${t[3]}" fill="${t[2]}">${t[0]}</text>` : '');
  }
  return d.innerHTML;
}
export const LEGEND = [
  ['Boundaries', [['b_international', 'International boundary'], ['b_division', 'Division boundary'], ['b_district', 'District boundary'], ['b_upazila', 'Upazila boundary'], ['b_union', 'Union boundary'], ['b_municipal', 'Municipal boundary']]],
  ['Headquarters', [['hq_district', 'District HQ'], ['hq_upazila', 'Upazila HQ'], ['hq_union', 'Union HQ']]],
  ['Roads', [['rd_national', 'National highway'], ['rd_regional', 'Regional highway'], ['rd_zila', 'Zila road'], ['rd_upz_p', 'Upazila road, pucca'], ['rd_upz_k', 'Upazila road, katcha'], ['rd_un_p', 'Union road, pucca'], ['rd_un_k', 'Union road, katcha'], ['rd_va_p', 'Village road A, pucca'], ['rd_va_k', 'Village road A, katcha'], ['rd_vb_p', 'Village road B, pucca'], ['rd_vb_k', 'Village road B, katcha'], ['rd_street', 'Town street'], ['rd_path', 'Lane or footpath']]],
  ['Rail & embankment', [['railway', 'Railway'], ['metro', 'Metro rail'], ['embankment', 'Embankment']]],
  ['Land', [['settlement', 'Settlement'], ['building', 'Building'], ['forest', 'Forest'], ['hill', 'Hill'], ['park', 'Park or open green'], ['works', 'Industrial or commercial area'], ['char', 'Char (sandbar)']]],
  ['Water', [['river_wide', 'Wide river'], ['river_small', 'Small river / khal'], ['waterbody', 'Water body'], ['pond', 'Pond']]],
  ['Schools', [['primary', 'Primary school'], ['high', 'High school'], ['college', 'College'], ['university', 'University'], ['madrasa', 'Madrasa'], ['school', 'School (type not marked)']]],
  ['Health', [['uhc', 'Upazila health complex'], ['hospital', 'Hospital'], ['clinic', 'Community clinic'], ['fwc', 'Family welfare centre']]],
  ['Markets & services', [['growth', 'Growth centre'], ['market', 'Rural market'], ['police', 'Police station'], ['fire', 'Fire station'], ['post', 'Post office'], ['bank', 'Bank'], ['ashrayan', 'Ashrayan / Abasan']]],
  ['Worship', [['mosque', 'Mosque'], ['temple', 'Temple'], ['church', 'Church'], ['pagoda', 'Pagoda']]],
  ['Travel & sights', [['airport', 'Airport'], ['station', 'Railway station'], ['ferry', 'Ferry ghat'], ['bus', 'Bus station'], ['sight', 'Monument or museum']]],
  ['Names', [['lbl_division', 'Division names'], ['lbl_district', 'District names'], ['lbl_upazila', 'Upazila names'], ['lbl_union', 'Union names'], ['lbl_place', 'Bazar & village names'], ['lbl_river', 'River names'], ['lbl_road', 'Road & street names']]],
];
export const OFF_AT_FIRST = ['bank'];
