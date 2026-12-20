"""LGED upazila-map legend: rows, grouping, and the rules that sort every drawn element of the map
into a legend class (so each class can be switched on/off and shown with its own legend swatch).

Elements are classified from their style in the layer SVG (stroke colour/width, glyph characters, font size),
so the result follows what is actually drawn, not what the legend claims (the printed legend colours differ
slightly from the map's: e.g. village road B katcha is #02db00 in the legend and #4ce600 on the map).
"""
import re, math

# (legend text exactly as printed, key, group, kind)   kind: line | symbol | area
ROWS = [
    ('International Boundary', 'b_international', 'Administrative boundary', 'line'),
    ('Division Boundary',      'b_division',      'Administrative boundary', 'line'),
    ('District Boundary',      'b_district',      'Administrative boundary', 'line'),
    ('Upazila Boundary',       'b_upazila',       'Administrative boundary', 'line'),
    ('Union Boundary',         'b_union',         'Administrative boundary', 'line'),
    ('Municipal Boundary',     'b_municipal',     'Administrative boundary', 'line'),
    ('District',               'hq_district',     'Administrative headquarters', 'symbol'),
    ('Upazila',                'hq_upazila',      'Administrative headquarters', 'symbol'),
    ('Union',                  'hq_union',        'Administrative headquarters', 'symbol'),
    ('National Highways',      'rd_national',     'Physical infrastructure', 'line'),
    ('Regional Highways',      'rd_regional',     'Physical infrastructure', 'line'),
    ('Zila Road',              'rd_zila',         'Physical infrastructure', 'line'),
    ('Upazila Road (Pucca)',   'rd_upz_p',        'Physical infrastructure', 'line'),
    ('Upazila Road (Katcha)',  'rd_upz_k',        'Physical infrastructure', 'line'),
    ('Union Road (Pucca)',     'rd_un_p',         'Physical infrastructure', 'line'),
    ('Union Road (Katcha)',    'rd_un_k',         'Physical infrastructure', 'line'),
    ('Village Road A (Pucca)', 'rd_va_p',         'Physical infrastructure', 'line'),
    ('Village Road A (Katcha)', 'rd_va_k',        'Physical infrastructure', 'line'),
    ('Village Road B (Pucca)', 'rd_vb_p',         'Physical infrastructure', 'line'),
    ('Village Road B (Katcha)', 'rd_vb_k',        'Physical infrastructure', 'line'),
    ('Railway Network',        'railway',         'Physical infrastructure', 'line'),
    ('Embankment',             'embankment',      'Physical infrastructure', 'line'),
    ('Wide River with Sandy Area', 'river_wide',  'Natural features', 'area'),
    ('Small River/ Khal',      'river_small',     'Natural features', 'line'),
    ('Water Bodies',           'water',           'Natural features', 'area'),
    ('Forest',                 'forest',          'Natural features', 'area'),
    ('Hill',                   'hill',            'Natural features', 'area'),
    ('Growth Centre',          'growth',          'Socio-economic', 'symbol'),
    ('Rural Market',           'market',          'Socio-economic', 'symbol'),
    ('Police Station',         'police',          'Socio-economic', 'symbol'),
    ('Upazila Health Complex', 'uhc',             'Socio-economic', 'symbol'),
    ('Family welfare Centre',  'fwc',             'Socio-economic', 'symbol'),
    ('Community Clinic',       'clinic',          'Socio-economic', 'symbol'),
    ('Post Office',            'post',            'Socio-economic', 'symbol'),
    ('College',                'college',         'Socio-economic', 'symbol'),
    ('High School',            'high',            'Socio-economic', 'symbol'),
    ('Primary School',         'primary',         'Socio-economic', 'symbol'),
    ('Madrasa',                'madrasa',         'Socio-economic', 'symbol'),
    ('Mosque',                 'mosque',          'Socio-economic', 'symbol'),
    ('Ashrayan/Abasan',        'ashrayan',        'Socio-economic', 'symbol'),
    ('Settlement',             'settlement',      'Socio-economic', 'area'),
]
GROUPS = ['Administrative boundary', 'Administrative headquarters', 'Physical infrastructure',
          'Natural features', 'Socio-economic', 'Labels']
LABEL = {k: t for t, k, g, kind in ROWS}
GROUP = {k: g for t, k, g, kind in ROWS}
KIND = {k: kind for t, k, g, kind in ROWS}
# rows that cover several printed rows because the map draws them identically
LABEL.update(b_upazila='Upazila / district boundary', hq_district='District HQ', hq_upazila='Upazila HQ',
             hq_union='Union HQ', river_wide='Wide river', river_small='Small river / khal',
             market='Rural market', clinic='Community clinic', growth='Growth centre',
             uhc='Upazila health complex', fwc='Family welfare centre', ashrayan='Ashrayan / Abasan',
             high='High school', primary='Primary school')

LABEL_ROWS = [('lbl_union', 'Union & upazila names', 'Aa'), ('lbl_nbr', 'Neighbouring upazila names', 'Aa'),
              ('lbl_place', 'Bazar, hat & place names', 'Aa')]

# symbol glyph stacks (characters of the symbol font) per ArcMap layer-name prefix
SYMBOLS = {
    'Hq_ws': {('%', '['): 'hq_district', ('#', 'Y'): 'hq_upazila', ('$', 'T'): 'hq_union'},
    'Pof':   {('c',): 'police', ('%', 'x'): 'uhc', ('%', '^'): 'fwc', ('þ',): 'post', ('#', '{'): 'college',
              ('G',): 'clinic'},
    'Dpe':   {('#', 'z'): 'primary', ('#', 'y'): 'madrasa', ('#', '|'): 'high', ('#', '{'): 'college',
              ('$', 'T'): 'mosque'},
    'Rdm_cc': {('G',): 'clinic'},
    'Sb_ws': {('$', 'T'): 'market'},
    'Gc_ws': {('#', 'S'): 'growth'},
    'Asp':   {('à',): 'ashrayan'},
}
# printed colours/widths of the road rows (legend swatches), used to match map roads by nearest style
ROAD_STYLE = {  # key: (colour, width)
    'rd_national': ('#000000', 2.88), 'rd_regional': ('#000000', 1.92), 'rd_zila': ('#000000', 1.44),
    'rd_upz_p': ('#ff0000', 1.44), 'rd_upz_k': ('#febe00', 1.44), 'rd_un_p': ('#0081fe', 1.44),
    'rd_un_k': ('#00ff00', 1.44), 'rd_va_p': ('#a900e6', .96), 'rd_va_k': ('#e60000', .96),
    'rd_vb_p': ('#004da8', .96), 'rd_vb_k': ('#02db00', .96),
}
BOUNDARY_WIDTH = {.72: 'b_union', 1.2: 'b_upazila', .48: 'b_municipal', 1.44: 'b_district'}


def rgb(h):
    h = h.lstrip('#')
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def nearest_road(colour, width):
    c = rgb(colour)
    best = min(ROAD_STYLE, key=lambda k: math.dist(c, rgb(ROAD_STYLE[k][0])) + 40 * abs(width - ROAD_STYLE[k][1]))
    return best


def nearest_boundary(width):
    w = min(BOUNDARY_WIDTH, key=lambda x: abs(x - width))
    return BOUNDARY_WIDTH[w]


def symbol_table(layer_name):
    for pre, t in SYMBOLS.items():
        if layer_name.startswith(pre):
            return t
    return None
