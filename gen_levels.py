#!/usr/bin/env python3
"""Generate Zip levels offline and bake them into levels.h.

Strategy (no solver needed -> fast, and always solvable):
  1. Random Hamiltonian path over all 64 cells  ->  THE solution.
  2. Numbers dropped along it in order (1 at start, K at end).
  3. Walls added only on NON-solution edges, so the solution always survives.
     We preferentially wall the biggest "shortcuts" -- adjacent cells that are
     far apart in the solution's order -- since those are what let a player
     skip across the path.  Blocking them is what makes the puzzle hard.

Run:  python3 gen_levels.py [n_levels] [seed]
"""
import sys, random

G = 8
N = G * G
UP, DOWN, LEFT, RIGHT = 1, 2, 4, 8

def nbrs(cell):
    r, c = divmod(cell, G)
    out = []
    if r > 0:     out.append(cell - G)
    if r < G - 1: out.append(cell + G)
    if c > 0:     out.append(cell - 1)
    if c < G - 1: out.append(cell + 1)
    return out

NB = [nbrs(i) for i in range(N)]

def edge(a, b):
    return (a, b) if a < b else (b, a)

# ---- 1. random Hamiltonian path (Warnsdorff + restarts) -----------------
def hamiltonian(rng):
    for _ in range(4000):
        start = rng.randrange(N)
        path = [start]
        seen = 1 << start
        ok = True
        for _ in range(N - 1):
            cur = path[-1]
            cands = [n for n in NB[cur] if not (seen >> n) & 1]
            if not cands:
                ok = False
                break
            rng.shuffle(cands)
            cands.sort(key=lambda n: sum(1 for m in NB[n] if not (seen >> m) & 1))
            nxt = cands[0]
            path.append(nxt)
            seen |= 1 << nxt
        if ok:
            return path
    return None

# ---- 2+3. numbers and walls --------------------------------------------
def make_level(rng, k_numbers, n_walls):
    path = hamiltonian(rng)
    if path is None:
        return None
    pos = {cell: i for i, cell in enumerate(path)}

    inner = sorted(rng.sample(range(1, N - 1), k_numbers - 2))
    idxs = [0] + inner + [N - 1]
    num_cells = [path[i] for i in idxs]
    # cap numbers per row at 4: each is a 2x2 sprite (2 per scanline), and with
    # the cursor's 2 that stays within the Game Boy's 10-sprites-per-line limit.
    rows = [c // G for c in num_cells]
    if any(rows.count(r) > 4 for r in set(rows)):
        return None
    num_at = {num_cells[i]: i + 1 for i in range(k_numbers)}

    sol_edges = {edge(path[i], path[i + 1]) for i in range(N - 1)}

    # candidate walls = non-solution edges, ranked by how big a shortcut they
    # are (distance in solution order); wall the worst `n_walls` of them.
    cands = []
    for a in range(N):
        for b in NB[a]:
            if a < b and edge(a, b) not in sol_edges:
                cands.append((abs(pos[a] - pos[b]), edge(a, b)))
    rng.shuffle(cands)                       # break ties randomly
    cands.sort(key=lambda t: t[0], reverse=True)
    walls = {e for _, e in cands[:n_walls]}
    return num_at, walls, k_numbers, path

def wall_bytes(walls):
    """Pack walls into 1 byte/row each:
       vwall[r] bit c = wall between (r,c) and (r,c+1)   (c = 0..6)
       hwall[r] bit c = wall between (r,c) and (r+1,c)   (c = 0..7, row 7 unused)"""
    vwall = [0] * G
    hwall = [0] * G
    for (a, b) in walls:
        r, c = divmod(a, G)
        if b == a + 1:   vwall[r] |= (1 << c)
        elif b == a + G: hwall[r] |= (1 << c)
    return vwall, hwall

# ---- difficulty metric (offline; no solver needed) ---------------------
def difficulty(path, walls, num_at):
    """Replay the intended solution and count, at each step, how many *wrong*
    legal moves the player could take (temptations). More branching = harder.
    Also count turns as a minor tie-breaker (wigglier path = more to track)."""
    visited = 1 << path[0]
    nextnum = 2
    branch = turns = 0
    for i in range(1, N):
        head = path[i - 1]
        legal = 0
        for nb in NB[head]:
            if (visited >> nb) & 1:            continue
            if edge(head, nb) in walls:        continue
            m = num_at.get(nb, 0)
            if m and m != nextnum:             continue
            legal += 1
        if legal > 1:
            branch += legal - 1
        cur = path[i]
        visited |= 1 << cur
        if num_at.get(cur, 0):
            nextnum += 1
        if i >= 2:
            a, b = path[i - 2], path[i - 1]
            d1 = (b // G - a // G, b % G - a % G)
            d2 = (cur // G - b // G, cur % G - b % G)
            if d1 != d2:
                turns += 1
    return (branch, turns)

# ---- emit levels.h ------------------------------------------------------
def main():
    n_levels = int(sys.argv[1]) if len(sys.argv) > 1 else 12
    seed     = int(sys.argv[2]) if len(sys.argv) > 2 else 1
    rng = random.Random(seed)

    levels = []
    while len(levels) < n_levels:
        k = 9                                    # always 1..9
        # wide wall-count range widens the difficulty spread: many walls =
        # few choices = easy; few walls = open board = hard.
        res = make_level(rng, k, n_walls=rng.randint(8, 26))
        if res is None:
            continue
        num_at, walls, last_num, path = res
        num_cell = [0] * 9
        for cell, num in num_at.items():
            num_cell[num - 1] = cell
        vwall, hwall = wall_bytes(walls)
        diff = difficulty(path, walls, num_at)
        levels.append((diff, last_num, num_cell, vwall, hwall, len(walls)))

    # sort easy -> hard so Marathon ramps up
    levels.sort(key=lambda L: L[0])
    print(f"difficulty range: easiest={levels[0][0]}  "
          f"median={levels[len(levels)//2][0]}  hardest={levels[-1][0]}")

    LEVELS_BANK = 2
    # levels.h: declarations only (struct, count, bank, extern array)
    with open("levels.h", "w") as f:
        f.write("// AUTO-GENERATED by gen_levels.py -- do not edit by hand.\n")
        f.write("typedef struct { unsigned char num_count; unsigned char num_cell[9]; "
                "unsigned char vwall[8]; unsigned char hwall[8]; } Level;\n\n")
        f.write(f"#define N_LEVELS {len(levels)}\n")
        f.write(f"#define LEVELS_BANK {LEVELS_BANK}\n\n")
        f.write("extern const Level levels[N_LEVELS];\n")

    # levels.c: the data, placed in its own ROM bank (freeing bank 0)
    with open("levels.c", "w") as f:
        f.write("// AUTO-GENERATED by gen_levels.py -- do not edit by hand.\n")
        f.write(f"#pragma bank {LEVELS_BANK}\n")
        f.write('#include "levels.h"\n\n')
        f.write("const Level levels[N_LEVELS] = {\n")
        for (diff, last_num, num_cell, vwall, hwall, nw) in levels:
            nc = ", ".join(str(x) for x in num_cell)
            vw = ", ".join(str(x) for x in vwall)
            hw = ", ".join(str(x) for x in hwall)
            f.write(f"  {{ {last_num}, {{ {nc} }}, {{ {vw} }}, {{ {hw} }} }},\n")
        f.write("};\n")

    print(f"levels.h + levels.c: {len(levels)} levels (bank {LEVELS_BANK})")

if __name__ == "__main__":
    main()
