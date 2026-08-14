#!/usr/bin/env python3
"""Generate Game Boy tile data (gfx.h) for 16x16 cells.

Each cell is drawn as a 16x16 picture (path-line shape + wall shape) and then
sliced into four 8x8 tiles (TL, TR, BL, BR).  Identical 8x8 tiles are shared.
Lookup tables map (wall_mask, conn_mask) -> the four tile indices, so the game
paints a cell with four set_bkg_tile_xy calls.

Shades: 0=lightest 1=light 2=dark 3=black.  Tile = 16 bytes (2 bitplanes/row).
"""

UP, DOWN, LEFT, RIGHT = 1, 2, 4, 8
BORDER = 1     # light shade (disc rim/digit, faint glyph backgrounds)
LINE   = 3     # black path trail
WALL   = 2     # dark-grey wall (distinct from the black trail)
GRID_LINE = 2  # cell grid lines (one shade darker than before)

def tile_bytes(px):                      # px: 8x8 of colour indices
    out = []
    for row in px:
        lo = hi = 0
        for x, c in enumerate(row):
            bit = 7 - x
            lo |= (c & 1) << bit
            hi |= ((c >> 1) & 1) << bit
        out += [lo, hi]
    return out

import math

def _line_centerline(conn):
    """Sample points along the path centerline: straight runs are segments,
    turns are quarter-circle arcs so corners render rounded."""
    pts = []
    def seg(ax, ay, bx, by, ns=48):
        for i in range(ns + 1):
            t = i / ns
            pts.append((ax + (bx - ax) * t, ay + (by - ay) * t))
    def arc(cx, cy, r, a0, a1, ns=48):
        for i in range(ns + 1):
            a = math.radians(a0 + (a1 - a0) * i / ns)
            pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
    if conn == (UP | DOWN):        seg(8, 0, 8, 16)
    elif conn == (LEFT | RIGHT):   seg(0, 8, 16, 8)
    elif conn == (UP | RIGHT):     arc(16, 0, 8, 90, 180)   # rounded bends
    elif conn == (UP | LEFT):      arc(0, 0, 8, 0, 90)
    elif conn == (DOWN | RIGHT):   arc(16, 16, 8, 180, 270)
    elif conn == (DOWN | LEFT):    arc(0, 16, 8, 270, 360)
    else:                          # 0 or 1 connection: stub with a round cap
        pts.append((8, 8))
        if conn & UP:    seg(8, 8, 8, 0)
        if conn & DOWN:  seg(8, 8, 8, 16)
        if conn & LEFT:  seg(8, 8, 0, 8)
        if conn & RIGHT: seg(8, 8, 16, 8)
    return pts

def cell16(conn, wall, visited):
    g = [[0] * 16 for _ in range(16)]
    for i in range(16):                  # 1px grid line (darker for contrast)
        g[0][i] = g[15][i] = g[i][0] = g[i][15] = GRID_LINE
    if visited:
        R = 2.1                          # ~4px-wide line
        pts = _line_centerline(conn)
        for r in range(16):
            for c in range(16):
                px, py = c + 0.5, r + 0.5
                if min((px - qx) ** 2 + (py - qy) ** 2 for qx, qy in pts) <= R * R:
                    g[r][c] = LINE
    if wall & UP:
        for r in (0, 1, 2):
            for c in range(16): g[r][c] = WALL
    if wall & DOWN:
        for r in (13, 14, 15):
            for c in range(16): g[r][c] = WALL
    if wall & LEFT:
        for c in (0, 1, 2):
            for r in range(16): g[r][c] = WALL
    if wall & RIGHT:
        for c in (13, 14, 15):
            for r in range(16): g[r][c] = WALL
    return g

def quad(g, qy, qx):
    return [[g[qy + y][qx + x] for x in range(8)] for y in range(8)]

# --- intern unique 8x8 tiles + build lookup tables -----------------------
tiles = []
index = {}
def intern(px):
    b = tuple(tile_bytes(px))
    if b not in index:
        index[b] = len(tiles)
        tiles.append(list(b))
    return index[b]

intern([[0] * 8 for _ in range(8)])      # ensure a BLANK tile exists (index 0)

def quads_of(conn, wall, visited):
    g = cell16(conn, wall, visited)
    return (intern(quad(g, 0, 0)), intern(quad(g, 0, 8)),
            intern(quad(g, 8, 0)), intern(quad(g, 8, 8)))

E_TL = [0]*16; E_TR = [0]*16; E_BL = [0]*16; E_BR = [0]*16
C_TL = [0]*256; C_TR = [0]*256; C_BL = [0]*256; C_BR = [0]*256
for wall in range(16):
    E_TL[wall], E_TR[wall], E_BL[wall], E_BR[wall] = quads_of(0, wall, False)
    for conn in range(16):
        q = quads_of(conn & ~wall, wall, True)
        i = wall * 16 + conn
        C_TL[i], C_TR[i], C_BL[i], C_BR[i] = q

# --- number discs: 16x16 circle + big digit, sliced into 4 sprite tiles --
DIGITS = {
    1:["010","110","010","010","111"], 2:["111","001","111","100","111"],
    3:["111","001","111","001","111"], 4:["101","101","111","001","001"],
    5:["111","100","111","001","111"], 6:["111","100","111","101","111"],
    7:["111","001","001","001","001"], 8:["111","101","111","101","111"],
    9:["111","101","111","001","111"],
}

# Bold 5x7 digits for the (ring-less) grid numbers -- scaled x2 they fill the cell.
BIGDIGITS = {
    1:["00100","01100","00100","00100","00100","00100","01110"],
    2:["01110","10001","00001","00110","01000","10000","11111"],
    3:["11110","00001","00001","01110","00001","00001","11110"],
    4:["00010","00110","01010","10010","11111","00010","00010"],
    5:["11111","10000","11110","00001","00001","10001","01110"],
    6:["00110","01000","10000","11110","10001","10001","01110"],
    7:["11111","00001","00010","00100","01000","01000","01000"],
    8:["01110","10001","10001","01110","10001","10001","01110"],
    9:["01110","10001","10001","01111","00001","00010","01100"],
}

# --- 3x5 glyph patterns (source for the big double-height font) ---
FONT = {
    'L':["100","100","100","100","111"], 'V':["101","101","101","010","010"],
    'B':["110","101","110","101","110"], ':':["000","010","000","010","000"],
    0:["111","101","101","101","111"], **DIGITS,
}

STAR = ["...##...", "...##...", "########", ".######.",
        "..####..", ".##..##.", ".#....#.", "........"]
def star_tile(color):
    g = [[0] * 8 for _ in range(8)]
    for r, line in enumerate(STAR):
        for c, ch in enumerate(line):
            if ch == '#':
                g[r][c] = color
    return g
STAR_FULL  = intern(star_tile(LINE))       # earned  = black star
STAR_EMPTY = intern(star_tile(BORDER))     # unearned = faint star

# 2-tile-tall star pair: the 8px star centred across a 16px column so it lines
# up with the vertical centre of a big (2-tall) number in list rows.
def star_pair(color):
    g = [[0] * 8 for _ in range(16)]
    for r, line in enumerate(STAR):
        for c, ch in enumerate(line):
            if ch == '#':
                g[4 + r][c] = color
    return intern(g[0:8]), intern(g[8:16])
STAR_FT, STAR_FB = star_pair(LINE)         # full  top / bottom
STAR_ET, STAR_EB = star_pair(BORDER)       # empty top / bottom

# --- directional hint arrows: full 16x16 cell markers, one per direction.
# BG tiles can't be flipped on DMG, so all four are baked explicitly. Each is a
# solid black arrow on a light-outlined pad so it reads over empty AND path cells.
def _arrow_up(x, y):                         # canonical: tip top-centre
    cx = 7.5
    if 2 <= y <= 9 and abs(x - cx) <= (y - 2) * 0.85: return True   # head
    if 9 <= y <= 13 and abs(x - cx) <= 2.5:           return True   # shaft
    return False
def arrow16(d):                              # 0=up 1=down 2=left 3=right
    g = [[0] * 16 for _ in range(16)]
    for i in range(16): g[0][i] = g[15][i] = g[i][0] = g[i][15] = BORDER  # pad edge
    for y in range(16):
        for x in range(16):
            if   d == 0: hit = _arrow_up(x, y)
            elif d == 1: hit = _arrow_up(x, 15 - y)
            elif d == 2: hit = _arrow_up(y, x)
            else:        hit = _arrow_up(y, 15 - x)
            if hit: g[y][x] = LINE
    return g
HINT_ARROW = []                              # 4 dirs x 4 quads (tl,tr,bl,br)
for _d in range(4):
    _g = arrow16(_d)
    HINT_ARROW += [intern(quad(_g, 0, 0)), intern(quad(_g, 0, 8)),
                   intern(quad(_g, 8, 0)), intern(quad(_g, 8, 8))]

# --- letters for the title screen (3x5) -----------------------------------
LETTERS = {
    'A':["010","101","111","101","101"], 'B':["110","101","110","101","110"],
    'C':["011","100","100","100","011"], 'D':["110","101","101","101","110"],
    'E':["111","100","110","100","111"], 'F':["111","100","110","100","100"],
    'G':["011","100","101","101","011"], 'H':["101","101","111","101","101"],
    'I':["111","010","010","010","111"], 'J':["001","001","001","101","010"],
    'K':["101","110","100","110","101"], 'L':["100","100","100","100","111"],
    'M':["101","111","111","101","101"], 'N':["101","110","111","011","101"],
    'O':["111","101","101","101","111"], 'P':["111","101","111","100","100"],
    'Q':["111","101","101","110","011"], 'R':["111","101","110","101","101"],
    'S':["111","100","111","001","111"], 'T':["111","010","010","010","010"],
    'U':["101","101","101","101","111"], 'V':["101","101","101","101","010"],
    'W':["101","101","111","111","101"], 'X':["101","101","010","101","101"],
    'Y':["101","101","010","010","010"], 'Z':["111","001","010","100","111"],
}

def big_arrow():                            # tall right-pointing selector (8x16)
    g = [[0] * 8 for _ in range(16)]
    for y in range(16):
        w = int(7.5 - abs(y - 7.5))         # widest at the vertical centre (tip)
        for x in range(max(0, w)):
            g[y][x] = LINE
    return intern(g[0:8]), intern(g[8:16])
ARROW_T, ARROW_B = big_arrow()

# --- double-size font for menu / high-score / game-over screens.
#     Each glyph is the 3x5 font scaled x2 into 8x16 = two stacked 8x8 tiles. ---
def big_glyph(pat):
    g = [[0] * 8 for _ in range(16)]
    for dr, line in enumerate(pat):
        for dc, ch in enumerate(line):
            if ch == '1':
                for yy in range(2):
                    for xx in range(2):
                        g[3 + dr * 2 + yy][1 + dc * 2 + xx] = LINE
    return intern(g[0:8]), intern(g[8:16])
# Only the letters that actually appear in menu / high-score / game-over text.
BIG_USED = set("ABCDEFGHIKLMNOPRSTUVWY")  # J Q X Z are never shown big
BIG_LET_T, BIG_LET_B = [0] * 26, [0] * 26
for i in range(26):
    ch = chr(65 + i)
    if ch in BIG_USED:
        BIG_LET_T[i], BIG_LET_B[i] = big_glyph(LETTERS[ch])
BIG_DIG_T, BIG_DIG_B = [0] * 10, [0] * 10
for i in range(10):
    BIG_DIG_T[i], BIG_DIG_B[i] = big_glyph(FONT[i])
BIG_COLON_T, BIG_COLON_B = big_glyph(FONT[':'])      # for the double-height clock

def big_heart():                                     # 8x16 heart, aligned to digit rows 3-12
    pat = ["00000000", "00000000", "00000000", "01100110",
           "11111111", "11111111", "11111111", "01111110",
           "01111110", "00111100", "00111100", "00011000",
           "00011000", "00000000", "00000000", "00000000"]
    g = [[LINE if ch == '1' else 0 for ch in row] for row in pat]
    return intern(g[0:8]), intern(g[8:16])
BIG_HEART_T, BIG_HEART_B = big_heart()

# --- big "NINE / LINE" logo drawn as the game's own path: thick round-capped
#     strokes with fat node dots. Letters are line segments on a 3x5 node grid. ---
STROKES = {
    'N': [((0,4),(0,0)), ((0,0),(2,4)), ((2,4),(2,0))],
    'I': [((1,0),(1,4))],
    'E': [((0,0),(0,4)), ((0,0),(2,0)), ((0,2),(2,2)), ((0,4),(2,4))],
    'L': [((0,0),(0,4)), ((0,4),(2,4))],
}
def render_logo():
    TW, TH = 20, 12
    W, H = TW * 8, TH * 8
    cv = [[0] * W for _ in range(H)]
    ux, uy, sr, nr = 9, 8, 2.4, 3.6          # unit x/y, stroke radius, node radius
    def dseg(px, py, ax, ay, bx, by):
        dx, dy = bx - ax, by - ay
        dd = dx * dx + dy * dy
        if dd == 0:
            return math.hypot(px - ax, py - ay)
        t = ((px - ax) * dx + (py - ay) * dy) / dd
        t = 0.0 if t < 0 else 1.0 if t > 1 else t
        return math.hypot(px - (ax + t * dx), py - (ay + t * dy))
    def stroke(ax, ay, bx, by):
        x0, x1 = int(min(ax, bx) - sr - 1), int(max(ax, bx) + sr + 2)
        y0, y1 = int(min(ay, by) - sr - 1), int(max(ay, by) + sr + 2)
        for py in range(max(0, y0), min(H, y1)):
            for px in range(max(0, x0), min(W, x1)):
                if dseg(px + 0.5, py + 0.5, ax, ay, bx, by) <= sr:
                    cv[py][px] = LINE
    def node(nx, ny):
        for py in range(max(0, int(ny - nr - 1)), min(H, int(ny + nr + 2))):
            for px in range(max(0, int(nx - nr - 1)), min(W, int(nx + nr + 2))):
                if (px + 0.5 - nx) ** 2 + (py + 0.5 - ny) ** 2 <= nr * nr:
                    cv[py][px] = LINE
    def word(s, ox, oy):
        adv = 3 * ux
        for i, ch in enumerate(s):
            lx = ox + i * adv
            nodes = set()
            for (a, b) in STROKES[ch]:
                ax, ay = lx + a[0]*ux, oy + a[1]*uy
                bx, by = lx + b[0]*ux, oy + b[1]*uy
                stroke(ax, ay, bx, by)
                nodes.add((ax, ay)); nodes.add((bx, by))
            for (nx, ny) in nodes:
                node(nx, ny)
    span = lambda s: (len(s) - 1) * 3 * ux + 2 * ux
    word("NINE", (W - span("NINE")) // 2, 6)
    word("LINE", (W - span("LINE")) // 2, 6 + 4 * uy + 16)
    m = []
    for ty in range(TH):
        for tx in range(TW):
            tile = [[cv[ty*8 + y][tx*8 + x] for x in range(8)] for y in range(8)]
            m.append(intern(tile))
    return m, TW, TH
logo_map, LOGO_TW, LOGO_TH = render_logo()

def render_menu_logo():
    """Compact one-line path-style 'NINELINE' for the menu heading."""
    word = "NINELINE"
    TW, TH = 20, 3
    W, H = TW * 8, TH * 8
    cv = [[0] * W for _ in range(H)]
    ux, uy, sr, nr = 6, 5, 1.15, 2.7        # thin strokes, fat endpoint nodes
    def dseg(px, py, ax, ay, bx, by):
        dx, dy = bx - ax, by - ay
        dd = dx * dx + dy * dy
        if dd == 0:
            return math.hypot(px - ax, py - ay)
        t = ((px - ax) * dx + (py - ay) * dy) / dd
        t = 0.0 if t < 0 else 1.0 if t > 1 else t
        return math.hypot(px - (ax + t * dx), py - (ay + t * dy))
    def stroke(ax, ay, bx, by):
        x0, x1 = int(min(ax, bx) - sr - 1), int(max(ax, bx) + sr + 2)
        y0, y1 = int(min(ay, by) - sr - 1), int(max(ay, by) + sr + 2)
        for py in range(max(0, y0), min(H, y1)):
            for px in range(max(0, x0), min(W, x1)):
                if dseg(px + 0.5, py + 0.5, ax, ay, bx, by) <= sr:
                    cv[py][px] = LINE
    def node(nx, ny):
        for py in range(max(0, int(ny - nr - 1)), min(H, int(ny + nr + 2))):
            for px in range(max(0, int(nx - nr - 1)), min(W, int(nx + nr + 2))):
                if (px + 0.5 - nx) ** 2 + (py + 0.5 - ny) ** 2 <= nr * nr:
                    cv[py][px] = LINE
    # proportional spacing: advance by each letter's real ink width + a fixed
    # gap, so a narrow 'I' doesn't leave big holes beside it.
    def lbounds(ch):
        cols = [p[0] for seg in STROKES[ch] for p in seg]
        return min(cols), max(cols)
    GAP = 1.0
    xs, x = [], 0.0
    for i, ch in enumerate(word):
        xs.append(x)
        if i < len(word) - 1:
            x += (lbounds(ch)[1] - lbounds(word[i + 1])[0] + GAP) * ux
    l0 = lbounds(word[0])[0]
    rN = lbounds(word[-1])[1]
    ink_w = (xs[-1] + rN * ux) - (xs[0] + l0 * ux)
    ox = (W - ink_w) / 2 - (xs[0] + l0 * ux)
    oy = (H - 4 * uy) // 2
    for i, ch in enumerate(word):
        lx = xs[i] + ox
        nodes = set()
        for (a, b) in STROKES[ch]:
            ax, ay = lx + a[0]*ux, oy + a[1]*uy
            bx, by = lx + b[0]*ux, oy + b[1]*uy
            stroke(ax, ay, bx, by)
            nodes.add((ax, ay)); nodes.add((bx, by))
        for (nx, ny) in nodes:
            node(nx, ny)
    m = []
    for ty in range(TH):
        for tx in range(TW):
            m.append(intern([[cv[ty*8 + y][tx*8 + x] for x in range(8)] for y in range(8)]))
    return m, TW, TH
menulogo_map, MENULOGO_TW, MENULOGO_TH = render_menu_logo()

def disc16(n):
    # Sprite: palette index 0 is TRANSPARENT, so the disc must be opaque (1..3).
    # A LIGHT disc (shade 1) with a thick BLACK ring (shade 3) + BLACK digit reads
    # far better on a real DMG than a light digit on a dark disc: dark-on-light
    # numerals stay crisp, and the ring makes the token pop off the light board.
    # No circle: just a big bold BLACK number (index 3) with a thin WHITE outline
    # (index 1, remapped to white via OBP0=0xE0 in main.c).  On the light board the
    # outline is invisible; where the path runs behind the number it separates the
    # black digit from the black line so the numeral stays crisp.
    g = [[0]*16 for _ in range(16)]          # 0 = transparent
    pat = BIGDIGITS[n]                        # 5 wide x 7 tall
    ox, oy = 3, 1                             # x2 -> 10x14, centred in the 16x16 cell
    for dr, line in enumerate(pat):
        for dc, ch in enumerate(line):
            if ch == '1':
                for yy in range(2):
                    for xx in range(2):
                        g[oy + dr*2 + yy][ox + dc*2 + xx] = LINE   # black stroke
    # thin (1px) white OUTLINE around the strokes (idx1 -> white via OBP0).
    # Invisible on an empty cell (white == board); where the path runs behind the
    # number it separates the black digit from the black line.
    out = [row[:] for row in g]
    for r in range(16):
        for c in range(16):
            if g[r][c] == 0 and any(
                    0 <= r+dr < 16 and 0 <= c+dc < 16 and g[r+dr][c+dc] == LINE
                    for dr in (-1, 0, 1) for dc in (-1, 0, 1)):
                out[r][c] = BORDER           # white halo (idx1)
    return out

def cursor_tile():                        # top-left corner bracket (flipped for others)
    g = [[0]*8 for _ in range(8)]
    for i in range(4):
        g[0][i] = LINE
        g[i][0] = LINE
    g[1][1] = LINE
    return g

# each disc -> 4 tiles in TL,TR,BL,BR order (indices 1.. in sprite VRAM)
discs = []
for n in range(1, 10):
    g = disc16(n)
    for (qy, qx) in ((0,0),(0,8),(8,0),(8,8)):
        discs.append(tile_bytes(quad(g, qy, qx)))
cur = tile_bytes(cursor_tile())

def emit_tiles(name, tl):
    flat = [b for t in tl for b in t]
    out = [f"const unsigned char {name}[] = {{"]
    for i in range(0, len(flat), 16):
        out.append("    " + ", ".join(f"0x{b:02X}" for b in flat[i:i+16]) + ",")
    out.append("};")
    return "\n".join(out)

def emit_bytes(name, data):
    out = [f"const unsigned char {name}[] = {{"]
    for i in range(0, len(data), 16):
        out.append("    " + ", ".join(str(b) for b in data[i:i+16]) + ",")
    out.append("};")
    return "\n".join(out)

with open("gfx.h", "w") as f:
    f.write("// AUTO-GENERATED by gen_tiles.py -- do not edit by hand.\n")
    f.write(f"#define N_BG_TILES {len(tiles)}\n")
    f.write(f"#define N_DISC_TILES {len(discs)}\n\n")
    f.write(emit_tiles("bg_tiles", tiles) + "\n\n")
    f.write(f"#define STAR_FULL {STAR_FULL}\n#define STAR_EMPTY {STAR_EMPTY}\n")
    f.write(f"#define STAR_FT {STAR_FT}\n#define STAR_FB {STAR_FB}\n")
    f.write(f"#define STAR_ET {STAR_ET}\n#define STAR_EB {STAR_EB}\n")
    f.write(f"#define ARROW_T {ARROW_T}\n#define ARROW_B {ARROW_B}\n")
    f.write(f"#define BIG_COLON_T {BIG_COLON_T}\n#define BIG_COLON_B {BIG_COLON_B}\n")
    f.write(f"#define BIG_HEART_T {BIG_HEART_T}\n#define BIG_HEART_B {BIG_HEART_B}\n")
    f.write(f"#define LOGO_TW {LOGO_TW}\n#define LOGO_TH {LOGO_TH}\n")
    f.write(f"#define MENULOGO_TW {MENULOGO_TW}\n#define MENULOGO_TH {MENULOGO_TH}\n\n")
    f.write(emit_bytes("big_let_t", BIG_LET_T) + "\n\n")
    f.write(emit_bytes("big_let_b", BIG_LET_B) + "\n\n")
    f.write(emit_bytes("big_dig_t", BIG_DIG_T) + "\n\n")
    f.write(emit_bytes("big_dig_b", BIG_DIG_B) + "\n\n")
    f.write(emit_bytes("logo_map", logo_map) + "\n\n")
    f.write(emit_bytes("menulogo_map", menulogo_map) + "\n\n")
    f.write(emit_bytes("hint_arrow", HINT_ARROW) + "\n\n")
    for nm, arr in (("empty_tl",E_TL),("empty_tr",E_TR),("empty_bl",E_BL),("empty_br",E_BR),
                    ("conn_tl",C_TL),("conn_tr",C_TR),("conn_bl",C_BL),("conn_br",C_BR)):
        f.write(emit_bytes(nm, arr) + "\n\n")
    f.write(emit_tiles("disc_tiles", discs) + "\n\n")
    f.write(emit_tiles("cursor_tile", [cur]) + "\n")

print(f"gfx.h: {len(tiles)} bg tiles (budget {len(tiles)}/256), "
      f"{len(discs)} discs, 1 cursor")
