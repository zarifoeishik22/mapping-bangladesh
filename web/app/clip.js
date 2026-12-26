// Joins the picked areas into one shape and makes the mask that hides everything outside it.
// Uses Clipper (window.ClipperLib), working in Web Mercator decimetres so that neighbours close up exactly.

const R = 6378137, K = 10, rad = Math.PI / 180;
const fwd = ([x, y]) => ({ X: Math.round(R * x * rad * K), Y: Math.round(R * Math.log(Math.tan(Math.PI / 4 + y * rad / 2)) * K) });
const inv = p => [+(p.X / K / R / rad).toFixed(6), +((2 * Math.atan(Math.exp(p.Y / K / R)) - Math.PI / 2) / rad).toFixed(6)];
const rings = g => g.type === 'Polygon' ? [g.coordinates] : g.type === 'MultiPolygon' ? g.coordinates : [];
const close = r => (r.push(r[0]), r);

function offset(paths, by) {
  const C = ClipperLib, o = new C.ClipperOffset(2, 40), out = new C.Paths();
  o.AddPaths(paths, C.JoinType.jtMiter, C.EndType.etClosedPolygon);
  o.Execute(out, by * K);
  return out;
}

/** list of GeoJSON polygons -> {geometry, mask, soft, bbox, outline}; null when the list is empty */
export function join(geoms) {
  if (!geoms.length) return null;
  const C = ClipperLib;
  let paths = [];
  for (const g of geoms) {
    // each area on its own first, so its holes are read as holes
    const one = new C.Clipper(), got = new C.Paths();
    for (const poly of rings(g)) one.AddPaths(poly.map(r => r.slice(0, -1).map(fwd)), C.PolyType.ptSubject, true);
    one.Execute(C.ClipType.ctUnion, got, C.PolyFillType.pftEvenOdd, C.PolyFillType.pftEvenOdd);
    paths.push(...(geoms.length > 1 ? offset(got, 18) : got));       // 18 m: enough to close the seams between neighbours
  }
  const all = new C.Clipper(), tree = new C.PolyTree();
  all.AddPaths(paths, C.PolyType.ptSubject, true);
  let merged = new C.Paths();
  all.Execute(C.ClipType.ctUnion, merged, C.PolyFillType.pftNonZero, C.PolyFillType.pftNonZero);
  if (geoms.length > 1) merged = offset(merged, -18);
  const last = new C.Clipper();
  last.AddPaths(merged, C.PolyType.ptSubject, true);
  last.Execute(C.ClipType.ctUnion, tree, C.PolyFillType.pftNonZero, C.PolyFillType.pftNonZero);
  const polys = C.JS.PolyTreeToExPolygons(tree).filter(e => Math.abs(C.Clipper.Area(e.outer)) > 4e4 * K * K * .01);
  // between several areas, a hole under 1 sq km is a mismatch of outlines, not a place somebody left out
  const coords = polys.map(e => [close(e.outer.map(inv)), ...e.holes.filter(h => Math.abs(C.Clipper.Area(h)) > (geoms.length > 1 ? 1.2e6 : 2e4) * K * K).map(h => close(h.map(inv)))]);
  const geometry = { type: 'MultiPolygon', coordinates: coords };
  const world = [[60, 0], [120, 0], [120, 45], [60, 45], [60, 0]];
  const mask = { type: 'MultiPolygon', coordinates: [[world, ...coords.map(p => p[0])], ...coords.flatMap(p => p.slice(1).map(h => [h]))] };
  return { geometry, mask, soft: thin(geometry, 1500), bbox: bounds(geometry) };
}

export function bounds(g) {
  let a = 180, b = 90, c = -180, d = -90;
  for (const p of rings(g)) for (const [x, y] of p[0]) { a = Math.min(a, x); b = Math.min(b, y); c = Math.max(c, x); d = Math.max(d, y); }
  return [a, b, c, d];
}

// fewer corners for the "is this label inside?" test, which runs for every label
function thin(g, most) {
  let out = g, tol = 1e-4;
  const count = q => q.coordinates.flat().reduce((n, r) => n + r.length, 0);
  while (count(out) > most && tol < .1) {
    out = { type: 'MultiPolygon', coordinates: g.coordinates.map(p => p.map(r => peucker(r, tol)).filter(r => r.length > 3)).filter(p => p.length) };
    tol *= 1.8;
  }
  return out.coordinates.length ? out : g;
}
function peucker(pts, tol) {
  const keep = new Uint8Array(pts.length), stack = [[0, pts.length >> 1], [pts.length >> 1, pts.length - 1]];
  keep[0] = keep[pts.length >> 1] = keep[pts.length - 1] = 1;
  while (stack.length) {
    const [a, b] = stack.pop(), [ax, ay] = pts[a], dx = pts[b][0] - ax, dy = pts[b][1] - ay, len = Math.hypot(dx, dy) || 1e-12;
    let far = 0, at = 0;
    for (let i = a + 1; i < b; i++) {
      const px = pts[i][0] - ax, py = pts[i][1] - ay, t = Math.max(0, Math.min(1, (px * dx + py * dy) / len / len)), d = Math.hypot(px - t * dx, py - t * dy);
      if (d > far) { far = d; at = i; }
    }
    if (far > tol) { keep[at] = 1; stack.push([a, at], [at, b]); }
  }
  return pts.filter((_, i) => keep[i]);
}

/** a circle of so many km around a point, as a polygon */
export function circle([x, y], km) {
  const out = [], ky = km / 111.195, kx = ky / Math.cos(y * rad);
  for (let i = 0; i <= 96; i++) { const a = i / 96 * 2 * Math.PI; out.push([x + kx * Math.cos(a), y + ky * Math.sin(a)]); }
  out[96] = out[0];
  return { type: 'Polygon', coordinates: [out] };
}
export function km([x1, y1], [x2, y2]) {
  const a = Math.sin((y2 - y1) * rad / 2) ** 2 + Math.cos(y1 * rad) * Math.cos(y2 * rad) * Math.sin((x2 - x1) * rad / 2) ** 2;
  return 2 * 6371 * Math.asin(Math.sqrt(a));
}
export function areaKm2(g) {
  let s = 0;
  for (const p of rings(g)) p.forEach((r, k) => { let a = 0; const c = Math.cos(r[0][1] * rad);
    for (let i = 1; i < r.length; i++) a += (r[i][0] - r[i - 1][0]) * (r[i][1] + r[i - 1][1] - 2 * r[0][1]); s += (k ? -1 : 1) * Math.abs(a / 2) * c * 111.32 * 110.7; });
  return s;
}
