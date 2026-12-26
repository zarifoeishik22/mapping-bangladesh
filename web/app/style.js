// The look of the map, shared by the viewer (index.html) and the map maker (make/): colours, zoom levels, symbols,
// layers, and the legend that names them.

// ---------- the site's own map style
export const C = {
  outside: '#EEEBE4', land: '#FCFBF7', village: '#F3E0D5', water: '#A9D6EA', stream: '#90C7E0',
  bUnion: '#937AAE', intl: '#3B3340', bank: '#B08A66', rail: '#5F5F6B', char: '#F0E5C6', forest: '#D2E5C0', hill: '#E9E0D2', bUpazila: '#64427F', wash: '#9467BD',
  national: ['#FFAB3D', '#B9650C'], zila: ['#FFD45C', '#BF8E15'], regional: ['#FFC04A', '#B87A0E'], upz: ['#F79B85', '#C6624C'], un: ['#FFFFFF', '#8793AA'], vill: '#A89E90',
};

// ---------- what appears at which zoom: the country first, then more as you go closer
export const FROM = {
  rd_regional: 6.5, hq_district: 6.5, railway: 7.5, rd_zila: 8, lbl_upazila: 9.3, hq_upazila: 9.3, rd_upz_p: 9.6, rd_upz_k: 9.6,
  settlement: 10, b_union: 10.3, b_municipal: 10.3, hq_union: 10.6, growth: 10.6, lbl_union: 10.8, embankment: 11.2,
  river_small: 11.6, rd_un_p: 11.6, rd_un_k: 11.6, market: 11.8, uhc: 11.8, police: 11.8, college: 11.8, post: 11.8, fwc: 11.8,
  lbl_place: 12.3,
  rd_va_p: 12.6, rd_va_k: 12.6, high: 12.8, madrasa: 12.8, mosque: 12.8, clinic: 12.8, ashrayan: 12.8,
  rd_vb_p: 13.4, rd_vb_k: 13.4, primary: 13.5, school: 13.5,
  // OpenStreetMap
  o_station: 9.5, o_ferry: 10.8, o_bus: 11.8, o_hospital: 11.8, o_university: 11.8, o_fire: 12.6, o_temple: 12.8, o_church: 12.8, o_pagoda: 12.8,
  o_sight: 12.4, o_bank: 13.8, o_rivername: 8.5,
};
export const from = k => FROM[k] || 0;
const grow = (...s) => ['interpolate', ['exponential', 1.45], ['zoom'], ...s];

// ---------- roads: size and colour say the class; solid = pucca, dashed = katcha
const Z = [6, 9, 11, 14, 16];
export const ROADS = [   // least important first
  { c: 'rd_vb_p', z: [13.4, 16], w: [.8, 2.4], col: C.vill },
  { c: 'rd_vb_k', z: [13.4, 16], w: [.8, 2.4], col: C.vill, katcha: true },
  { c: 'rd_va_p', z: [12.5, 14, 16], w: [1, 2, 3.8], col: C.vill },
  { c: 'rd_va_k', z: [12.5, 14, 16], w: [1, 2, 3.8], col: C.vill, katcha: true },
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
  o_airport: badge('#4A5E86', solid('M12 5.8c.7 0 1 .8 1 1.7v2.7l4.6 2.7v1.5l-4.6-1.4v2.6l1.3 1v1.1L12 17.2l-2.3.5v-1.1l1.3-1V13l-4.6 1.4v-1.5L11 10.2V7.5c0-.9.3-1.7 1-1.7z')),
  o_station: badge('#4A5E86', solid('M8.3 6.8h7.4a1 1 0 0 1 1 1v6.2a1.4 1.4 0 0 1-1.4 1.4H8.7a1.4 1.4 0 0 1-1.4-1.4V7.8a1 1 0 0 1 1-1z') + `<path d="M8.9 8.6h6.2v2.7H8.9z" fill="#4A5E86"/>` + stroke('M9 17.3l1-1.6M15 17.3l-1-1.6', 1.2)),
  o_ferry: badge('#2C7FA8', solid('M6.3 12.2l5.7-1.9 5.7 1.9-1.6 3.7H7.9z') + stroke('M9.2 10.6V8.4h5.6v2.2M12 8.2V6.6', 1.3)),
  o_bus: badge('#4A5E86', solid('M8 7h8a1 1 0 0 1 1 1v7H7V8a1 1 0 0 1 1-1z') + `<path d="M8.3 8.6h7.4v3H8.3z" fill="#4A5E86"/>` + stroke('M8.8 16.3v.6M15.2 16.3v.6', 1.6)),
  o_hospital: badge('#B93350', solid('M10.4 6.8h3.2v3.6h3.6v3.2h-3.6v3.6h-3.2v-3.6H6.8v-3.2h3.6z')),
  o_university: badge(EDU, solid('M5.6 9.8L12 6.8l6.4 3L12 12.8z') + stroke('M8.3 11.8v4.4h7.4v-4.4M17.6 10.4v4', 1.3)),
  o_fire: badge('#C4512D', solid('M12.4 6c.3 2.4 3.6 3.6 3.6 7a4 4 0 0 1-8 0c0-1.5.8-2.6 1.7-3.4c.1 1 .5 1.5 1.1 1.8c-.2-2 .3-4 1.6-5.4z')),
  o_temple: badge('#B0662B', solid('M12 5.8l1.2 3.2h1.6l1 3h1.2v4.8H7v-4.8h1.2l1-3h1.6z') + `<path d="M11 13.6h2v3.2h-2z" fill="#B0662B"/>`),
  o_church: badge('#6D6FA3', solid('M11.2 5.8h1.6v1.5h1.5v1.5h-1.5v1.6l3.7 2.5v3.9H7.5v-3.9l3.7-2.5V8.8H9.7V7.3h1.5z')),
  o_pagoda: badge('#A87D1E', solid('M12 5.6l.9 2.8 3 1.6-1.5.3 2.6 2.7-1.5.2v3.6h-7v-3.6L7 13l2.6-2.7L8.1 10l3-1.6z')),
  o_sight: badge('#7A5C8E', stroke('M7 16.8h10M8 9.2h8L12 6.6zM8.9 9.6v5.6M12 9.6v5.6M15.1 9.6v5.6', 1.3)),
  o_bank: badge('#5C6B53', stroke('M7 16.8h10', 1.4) + '<text x="12" y="14.6" font-family="Arial" font-size="8.5" font-weight="700" fill="#fff" text-anchor="middle">৳</text>'),
  hq_upazila: badge(C.bUpazila, solid('M12 6.4l1.6 3.6 3.9.4-2.9 2.6.8 3.9-3.4-2-3.4 2 .8-3.9-2.9-2.6 3.9-.4z')),
};
export const OSM_POINTS = ['o_bank', 'o_sight', 'o_pagoda', 'o_church', 'o_temple', 'o_fire', 'o_university', 'o_bus', 'o_hospital', 'o_ferry', 'o_station', 'o_airport'];
export const POINTS = ['school', 'primary', 'clinic', 'madrasa', 'high', 'mosque', 'ashrayan', 'post', 'college', 'police', 'fwc', 'uhc', 'market', 'growth', 'hq_union', 'hq_upazila', 'hq_district'];
const MUST = new Set(['market', 'growth', 'hq_union', 'hq_upazila', 'hq_district']);   // never hidden by their own names

// ---------- OpenStreetMap: the second base map, from our own tiles
export const O = {
  wood: '#C9DFB4', green: '#DBEACB', farm: '#F6F2E2', built: '#EEE9E2', works: '#EAE3E9', wet: '#D3E6DF', water: '#A9D6EA',
  trunk: ['#F6A85E', '#C9742A'], primary: ['#FACB7C', '#CC9438'], secondary: ['#FCE9A6', '#CDB155'], tertiary: ['#FFFFFF', '#B9B3A6'], minor: ['#FFFFFF', '#CFCABF'], path: '#B7AC9B',
};
const OSM_ROADS = [
  ['minor', 12, [12, 14, 16], [.6, 2.2, 6]], ['tertiary', 10, [10, 12, 14, 16], [.6, 1.6, 4, 8]], ['secondary', 8, [8, 10, 12, 14, 16], [.5, 1.1, 2.4, 5, 9.5]],
  ['primary', 6, [6, 9, 12, 14, 16], [.5, 1.3, 3, 6, 11]], ['trunk', 5, [5, 7, 9, 12, 14, 16], [.6, 1, 1.8, 3.6, 7, 12.5]],
];
function osmBase(add) {
  const is = c => ['==', ['get', 'c'], c], L = (key, l) => add(key, { source: 'osm', ...l });
  const round = { 'line-join': 'round', 'line-cap': 'round' };
  L('o_land', { id: 'o_land', type: 'fill', 'source-layer': 'o_land', paint: { 'fill-antialias': false, 'fill-color': ['match', ['get', 'c'], 'wood', O.wood, 'green', O.green, 'farm', O.farm, 'built', O.built, O.works] } });
  L('o_water', { id: 'o_waterway', type: 'line', 'source-layer': 'o_waterway', layout: round, paint: { 'line-color': '#9CCDE4',
    'line-width': ['interpolate', ['exponential', 1.5], ['zoom'], 7, ['match', ['get', 'c'], 'river', .6, .2], 12, ['match', ['get', 'c'], 'river', 1.6, .8], 16, ['match', ['get', 'c'], 'river', 6, 2.4]] } });
  L('o_water', { id: 'o_water', type: 'fill', 'source-layer': 'o_water', paint: { 'fill-antialias': false, 'fill-color': ['match', ['get', 'c'], 'wet', O.wet, O.water] } });
  L('o_road', { id: 'o_path', type: 'line', 'source-layer': 'o_road', minzoom: 13, filter: is('path'), paint: { 'line-color': O.path, 'line-width': grow(13, .7, 16, 2), 'line-dasharray': [3, 1.8] } });
  const w = (z, v, more = 0) => grow(...z.flatMap((q, i) => [q, v[i] + (more && [.4, .7, 1.1, 1.6, 2, 2.4][i + 6 - z.length])]));
  for (const [c, z0, z, v] of OSM_ROADS) L('o_road', { id: 'o_' + c + '-casing', type: 'line', 'source-layer': 'o_road', minzoom: z0, filter: is(c), layout: round, paint: { 'line-color': O[c][1], 'line-width': w(z, v, 1) } });
  for (const [c, z0, z, v] of OSM_ROADS) L('o_road', { id: 'o_' + c, type: 'line', 'source-layer': 'o_road', minzoom: z0, filter: is(c), layout: round, paint: { 'line-color': O[c][0], 'line-width': w(z, v) } });
  L('o_rail', { id: 'o_rail', type: 'line', 'source-layer': 'o_rail', minzoom: 7, layout: round, paint: { 'line-color': ['match', ['get', 'c'], 'metro', '#7A5C8E', C.rail], 'line-width': grow(7, .7, 9, 1.4, 11, 2.2, 16, 5) } });
  L('o_rail', { id: 'o_rail-ties', type: 'line', 'source-layer': 'o_rail', minzoom: 9, filter: is('rail'), layout: { 'line-join': 'round' }, paint: { 'line-color': '#fff', 'line-width': grow(9, .6, 11, 1, 16, 3), 'line-dasharray': [3, 3] } });
}

// Names from OpenStreetMap are in English or in Bangla.  MapLibre cannot join Bangla letters, so Bangla names are
// drawn by the browser into small pictures (textImage) and placed as icons.
const bn = (size, colour, weight = 600) => ['concat', `txt|${size}|${colour}|${weight}|`, ['get', 'b']];
function osmNames(add) {
  const halo = { 'text-halo-color': 'rgba(252,251,247,.95)', 'text-halo-width': 1.7 };
  const both = (key, id, sl, minzoom, filter, o) => {
    const placed = o.along ? { 'symbol-placement': 'line', 'symbol-spacing': o.along } : {};
    const sort = o.sort ? { 'symbol-sort-key': ['coalesce', ['get', 'r'], 0] } : {};
    add(key, { id, type: 'symbol', source: 'osm', 'source-layer': sl, minzoom, filter: ['all', filter, ['has', 'n']],
      layout: { 'text-field': ['get', 'n'], 'text-font': [o.font], 'text-size': o.size, 'text-max-width': 8, 'text-letter-spacing': o.space || 0, ...placed, ...sort }, paint: { 'text-color': o.colour, ...halo } });
    add(key, { id: id + '-bn', type: 'symbol', source: 'osm', 'source-layer': sl, minzoom, filter: ['all', filter, ['has', 'b']],
      layout: { 'icon-image': bn(o.px, o.colour, o.weight || 600), 'icon-rotation-alignment': o.along ? 'map' : 'viewport', 'icon-keep-upright': true, ...placed, ...sort } });
  };
  const one = c => ['==', ['get', 'c'], c], any = (...c) => ['in', ['get', 'c'], ['literal', c]];
  both('o_names', 'o_roadname', 'o_road', 12.5, any('trunk', 'primary', 'secondary', 'tertiary'), { along: 320, font: 'Anek Medium', size: 11.5, px: 13, colour: '#6A5D49', weight: 500 });
  both('o_names', 'o_streetname', 'o_road', 14.5, one('minor'), { along: 260, font: 'Anek Medium', size: 11, px: 12, colour: '#6A6358', weight: 500 });
  both('o_rivername', 'o_rivername', 'o_waterway', 8.5, one('river'), { along: 420, font: 'Anek Medium', size: ['interpolate', ['linear'], ['zoom'], 9, 11, 14, 14.5], px: 14, colour: '#2E7598', space: .06, weight: 500 });
  both('o_names', 'o_hamlet', 'o_place', 13, one('hamlet'), { sort: 1, font: 'Anek Medium', size: 11.5, px: 13, colour: '#5B606B', weight: 500 });
  both('o_names', 'o_village', 'o_place', 11.5, any('village', 'suburb'), { sort: 1, font: 'Anek Medium', size: 12.5, px: 14, colour: '#454A55', weight: 500 });
  both('o_names', 'o_town', 'o_place', 8, one('town'), { sort: 1, font: 'Anek SemiBold', size: ['interpolate', ['linear'], ['zoom'], 8, 11.5, 13, 17], px: 16, colour: '#2C3040' });
  both('o_names', 'o_city', 'o_place', 5, one('city'), { sort: 1, font: 'Anek Bold', size: ['interpolate', ['linear'], ['zoom'], 6, 12, 12, 21], px: 18, colour: '#1D2130', weight: 700 });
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

// ---------- map layers, bottom to top.  ids: legend class -> map layer ids
export function buildLayers() {
  const layers = [{ id: 'bg', type: 'background', paint: { 'background-color': C.outside } }];
  const ids = {};                                   // legend class -> map layer ids
  const add = (c, l) => { if (l.type !== 'background') l.source ||= 't'; if (from(c)) l.minzoom = from(c); layers.push(l); if (c) (ids[c] ||= []).push(l.id); };
  const is = c => ['==', ['get', 'c'], c];
  const round = { 'line-join': 'round', 'line-cap': 'round' }, butt = { 'line-join': 'round' };
  const area = (c, colour) => add(c, { id: c, type: 'fill', 'source-layer': 'area', filter: is(c), paint: { 'fill-color': colour, 'fill-antialias': false } });
  const way = (c, id, o) => add(c, { id, type: 'line', 'source-layer': 'line', filter: is(c), ...o });

  add(null, { id: 'land', type: 'fill', 'source-layer': 'division', paint: { 'fill-color': C.land } });
  add('nodata', { id: 'nodata', type: 'fill', 'source-layer': 'nodata', paint: { 'fill-pattern': 'hatch' } });
  osmBase(add);
  area('hill', C.hill); area('forest', C.forest); area('settlement', C.village); area('char', C.char); area('waterbody', C.water); area('river_wide', C.water);
  way('river_small', 'river_small', { layout: round, paint: { 'line-color': C.stream, 'line-width': grow(11, .8, 16, 3) } });
  way('embankment', 'embankment', { layout: butt, paint: { 'line-color': C.bank, 'line-width': grow(11, 1.2, 16, 4) } });
  way('embankment', 'embankment-ticks', { layout: butt, paint: { 'line-color': C.bank, 'line-width': grow(11, 3.5, 16, 10), 'line-dasharray': [.18, 1.1] } });
  way('railway', 'railway', { layout: round, paint: { 'line-color': C.rail, 'line-width': grow(7, .7, 9, 1.4, 11, 2.2, 16, 5) } });
  way('railway', 'railway-ties', { layout: butt, paint: { 'line-color': '#fff', 'line-width': grow(7, .2, 9, .6, 11, 1, 16, 3), 'line-dasharray': [3, 3] } });

  const stops = (z, w) => grow(...z.flatMap((v, i) => [v, w[i]]));
  for (const r of ROADS) if (r.cased)
    way(r.c, r.c + '-casing', { layout: round, paint: { 'line-color': r.col[1], 'line-width': stops(Z, r.w.map((w, i) => w + [.4, .7, 1.2, 2, 2.6][i])) } });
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

  osmNames(add);
  const ICON_SIZE = ['interpolate', ['linear'], ['zoom'], 6, .55, 9, .68, 11, .8, 13, .92, 15, 1.08, 17, 1.25];
  for (const c of POINTS) add(c, { id: c, type: 'symbol', 'source-layer': 'point', filter: is(c),
    layout: { 'icon-image': c, 'icon-size': ICON_SIZE, 'icon-allow-overlap': MUST.has(c), 'icon-ignore-placement': MUST.has(c), 'icon-padding': 0 } });

  for (const c of OSM_POINTS) add(c, { id: c, type: 'symbol', source: 'osm', 'source-layer': 'o_poi', filter: is(c),
    layout: { 'icon-image': c, 'icon-size': ICON_SIZE, 'icon-padding': 0,
      ...(['o_airport', 'o_station', 'o_ferry'].includes(c) && { 'text-field': ['step', ['zoom'], '', c === 'o_airport' ? 8.5 : 11.5, ['coalesce', ['get', 'n'], '']], 'text-font': ['Anek Medium'], 'text-size': 11, 'text-offset': [0, 1.1], 'text-anchor': 'top', 'text-optional': true, 'text-max-width': 8 }) },
    paint: { 'text-color': '#3D4F75', 'text-halo-color': 'rgba(252,251,247,.95)', 'text-halo-width': 1.6 } });

  const HALO = { 'text-halo-color': 'rgba(252,251,247,.95)', 'text-halo-width': 1.8 };
  const name = (c, o) => add(c, { id: c, type: 'symbol', 'source-layer': 'label', filter: is(c),
    layout: { 'text-field': ['get', 't'], 'text-font': [o.font], 'text-size': o.size, 'text-anchor': ['get', 'anchor'], 'text-max-width': 10,
      'text-letter-spacing': o.space || 0, 'text-transform': o.upper ? 'uppercase' : 'none',
      'text-offset': ['match', ['get', 'anchor'], 'bottom', ['literal', [0, -o.gap]], 'top', ['literal', [0, o.gap]], ['literal', [0, 0]]] },
    paint: { 'text-color': o.colour, ...HALO } });
  name('lbl_place', { font: 'Anek Medium', size: ['interpolate', ['linear'], ['zoom'], 12, 11.5, 16, 15], colour: '#4C515C', gap: .95 });
  name('lbl_union', { font: 'Anek SemiBold', size: ['interpolate', ['linear'], ['zoom'], 11, 11.5, 16, 17], colour: '#57417A', upper: true, space: .12, gap: .75 });
  name('lbl_upazila', { font: 'Anek Bold', size: ['interpolate', ['linear'], ['zoom'], 9, 13, 11, 19, 16, 28], colour: '#1D2130', gap: .75 });
  const region = (id, kind, o) => add('lbl_region', { id, type: 'symbol', 'source-layer': 'admin_label', filter: ['==', ['get', 'k'], kind], maxzoom: o.to,
    layout: { 'text-field': ['get', 'name'], 'text-font': [o.font], 'text-size': o.size, 'text-transform': o.upper ? 'uppercase' : 'none', 'text-letter-spacing': o.space || 0 },
    paint: { 'text-color': o.colour, ...HALO } });
  region('lbl_district', 'district', { to: 9.3, font: 'Anek SemiBold', size: ['interpolate', ['linear'], ['zoom'], 6, 10.5, 9, 15], colour: '#3D2A52' });
  layers[layers.length - 1].minzoom = 6.8;
  region('lbl_division', 'division', { to: 6.8, font: 'Anek Bold', size: 14, colour: '#35214A', upper: true, space: .14 });
  return { layers, ids };
}

export const sources = base => ({
  t: { type: 'vector', tiles: [base + 'tiles/{z}/{x}/{y}.pbf'], minzoom: 4, maxzoom: 13, bounds: [87.9, 20.5, 92.8, 26.7] },
  osm: { type: 'vector', tiles: [base + 'osm/{z}/{x}/{y}.pbf'], minzoom: 5, maxzoom: 13, bounds: [87.9, 20.5, 92.8, 26.7] },
});

const uri = s => 'data:image/svg+xml;charset=utf-8,' + encodeURIComponent(s);
export const picture = s => new Promise((ok, bad) => { const i = new Image(); i.onload = () => ok(i); i.onerror = bad; i.src = uri(s); });
export async function addImages(map) {
  map.on('styleimagemissing', ev => { if (!ev.id.startsWith('txt|') || map.hasImage(ev.id)) return; const t = textImage(ev.id); map.addImage(ev.id, t.image, { pixelRatio: t.pixelRatio }); });
  await Promise.all([document.fonts.load('600 16px "Anek Bangla"', '\u0995'), document.fonts.load('500 16px "Anek Bangla"', '\u0995'), document.fonts.load('600 16px Anek'), document.fonts.load('500 16px Anek'), document.fonts.load('700 16px Anek')]);
  await Promise.all([...POINTS, ...OSM_POINTS].map(async k => map.addImage(k, await picture(ICON[k]), { pixelRatio: 4 })));
  map.addImage('hatch', await picture('<svg xmlns="http://www.w3.org/2000/svg" width="16" height="16"><rect width="16" height="16" fill="#F4F1EA"/><path d="M0 16L16 0M-4 4L4-4M12 20L20 12" stroke="#CFC9BA" stroke-width="1.6"/></svg>'), { pixelRatio: 1 });
}

// ---------- legend swatches
const art = (body) => `<svg width="30" height="20" viewBox="0 0 30 20">${body}</svg>`;
const seg = (colour, width, dash, cap = 'round') => `<path d="M3 10H27" stroke="${colour}" stroke-width="${width}" stroke-linecap="${cap}" ${dash ? `stroke-dasharray="${dash}"` : ''}/>`;
const LEGEND_W = { rd_regional: 4.5, rd_national: 5, rd_zila: 4, rd_upz_p: 3.2, rd_upz_k: 3.2, rd_un_p: 2.8, rd_un_k: 2.8, rd_va_p: 2, rd_va_k: 2, rd_vb_p: 1.2, rd_vb_k: 1.2 };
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
  else if (c === 'nodata') d.innerHTML = art('<rect x="5" y="4" width="20" height="12" fill="#F4F1EA" stroke="#CFC9BA"/><path d="M7 16l10-12M15 16l10-12" stroke="#CFC9BA" stroke-width="1.4"/>');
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
  else if (c === 'o_road') d.innerHTML = art(`<path d="M3 13H27" stroke="${O.trunk[1]}" stroke-width="5"/><path d="M3 13H27" stroke="${O.trunk[0]}" stroke-width="3.4"/><path d="M3 5H27" stroke="${O.tertiary[1]}" stroke-width="3.6"/><path d="M3 5H27" stroke="#fff" stroke-width="2.2"/>`);
  else if (c === 'o_water') d.innerHTML = art(`<path d="M4 13C9 4 13 6 16 10s8 5 11-3" fill="none" stroke="${O.water}" stroke-width="5.5" stroke-linecap="round"/>`);
  else if (c === 'o_land') d.innerHTML = art(`<path d="M4 4h11v12H4z" fill="${O.wood}"/><path d="M15 4h11v12H15z" fill="${O.built}"/>`);
  else if (c === 'o_rail') d.innerHTML = art(seg(C.rail, 4) + seg('#fff', 2, '6 6', 'butt'));
  else {
    const t = { lbl_union: ['AB', 600, '#57417A', 11], lbl_upazila: ['Ab', 700, '#1D2130', 14], lbl_place: ['Ab', 500, '#4C515C', 12], lbl_region: ['AB', 700, '#35214A', 12],
      o_names: ['Ab', 600, '#2C3040', 13], o_rivername: ['Ab', 500, '#2E7598', 13] }[c];
    d.innerHTML = art(t ? `<text x="15" y="14.5" text-anchor="middle" font-family="Anek, sans-serif" font-weight="${t[1]}" font-size="${t[3]}" fill="${t[2]}">${t[0]}</text>` : '');
  }
  return d.innerHTML;
}
export const LEGEND = [
  ['Boundaries', [['b_international', 'International boundary'], ['b_division', 'Division boundary'], ['b_district', 'District boundary'], ['b_upazila', 'Upazila boundary'], ['b_union', 'Union boundary'], ['b_municipal', 'Municipal boundary']]],
  ['Headquarters', [['hq_district', 'District HQ'], ['hq_upazila', 'Upazila HQ'], ['hq_union', 'Union HQ']]],
  ['Roads', [['rd_national', 'National highway'], ['rd_regional', 'Regional highway'], ['rd_zila', 'Zila road'], ['rd_upz_p', 'Upazila road, pucca'], ['rd_upz_k', 'Upazila road, katcha'], ['rd_un_p', 'Union road, pucca'], ['rd_un_k', 'Union road, katcha'], ['rd_va_p', 'Village road A, pucca'], ['rd_va_k', 'Village road A, katcha'], ['rd_vb_p', 'Village road B, pucca'], ['rd_vb_k', 'Village road B, katcha'], ['railway', 'Railway'], ['embankment', 'Embankment']]],
  ['Land & water', [['forest', 'Forest'], ['hill', 'Hill'], ['river_wide', 'Wide river'], ['river_small', 'Small river / khal'], ['waterbody', 'Water body'], ['char', 'Char (sandbar)'], ['nodata', 'No LGED map']]],
  ['Places & services', [['growth', 'Growth centre'], ['market', 'Rural market'], ['police', 'Police station'], ['uhc', 'Upazila health complex'], ['fwc', 'Family welfare centre'], ['clinic', 'Community clinic'], ['post', 'Post office'], ['college', 'College'], ['high', 'High school'], ['primary', 'Primary school'], ['school', 'School (type not marked)'], ['madrasa', 'Madrasa'], ['mosque', 'Mosque'], ['ashrayan', 'Ashrayan / Abasan'], ['settlement', 'Settlement']]],
  ['OpenStreetMap', [['o_road', 'Roads and paths'], ['o_water', 'Rivers and water'], ['o_land', 'Land use'], ['o_rail', 'Railway'], ['o_names', 'Place and street names']], 'osm'],
  ['More places', [['o_airport', 'Airport'], ['o_station', 'Railway station'], ['o_ferry', 'Ferry ghat'], ['o_bus', 'Bus station'], ['o_hospital', 'Hospital'], ['o_university', 'University'], ['o_fire', 'Fire station'], ['o_temple', 'Temple'], ['o_church', 'Church'], ['o_pagoda', 'Pagoda'], ['o_sight', 'Monument or museum'], ['o_bank', 'Bank'], ['o_rivername', 'River names']], 'more'],
  ['Names', [['lbl_region', 'Division & district names'], ['lbl_upazila', 'Upazila names'], ['lbl_union', 'Union names'], ['lbl_place', 'Bazar & place names']]],
];

// What the two base maps switch off: with OpenStreetMap underneath, LGED's own ground, roads and names step aside.
export const GROUND = ['rd_national', 'rd_regional', 'rd_zila', 'rd_upz_p', 'rd_upz_k', 'rd_un_p', 'rd_un_k', 'rd_va_p', 'rd_va_k', 'rd_vb_p', 'rd_vb_k', 'railway', 'embankment',
  'forest', 'hill', 'river_wide', 'river_small', 'waterbody', 'char', 'nodata', 'settlement', 'lbl_region', 'lbl_upazila', 'lbl_union', 'lbl_place'];
export const OSM_GROUND = ['o_road', 'o_water', 'o_land', 'o_rail', 'o_names'];
export const OFF_AT_FIRST = [...OSM_GROUND, 'o_bank'];
