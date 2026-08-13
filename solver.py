#!/usr/bin/env python3
"""NINELINE uniqueness solver (offline / build-time only).

Counts the solutions of a level -- Hamiltonian paths on the 8x8 grid that
start on 1, hit 1..9 in order, fill every cell, end on 9, and never cross a
wall -- stopping early once `cap` solutions are found.  Heavy pruning keeps
the search fast; the demo at the bottom runs it over generated levels with
live console output so you can watch it decide UNIQUE vs MULTIPLE.

Run:  python3 solver.py [n_levels] [seed]
"""
import sys, time

import gen_levels as GL          # reuse NB / edge / make_level

G = 8
N = G * G
FULL = (1 << N) - 1

def _popcount(x):
    return bin(x).count("1")
# use the fast builtin when available (Python 3.10+)
if hasattr(int, "bit_count"):
    _popcount = int.bit_count

def build_nbr_mask(walls):
    """Bitmask of open (non-walled) neighbours for every cell."""
    nm = [0] * N
    for c in range(N):
        m = 0
        for nb in GL.NB[c]:
            if GL.edge(c, nb) not in walls:
                m |= (1 << nb)
        nm[c] = m
    return nm

def _connected_from(start_bit, region, nbr_mask):
    """True if every cell in `region` is reachable from `start_bit` within it."""
    seen = start_bit
    frontier = start_bit
    while frontier:
        nxt = 0
        f = frontier
        while f:
            b = f & (-f); f ^= b
            nxt |= nbr_mask[b.bit_length() - 1]
        newbits = nxt & region & ~seen
        seen |= newbits
        frontier = newbits
    return seen == region

def solve_count(num_at, walls, cap=2, node_cap=3_000_000, stats=None):
    """Return the number of solutions, capped at `cap`.
    stats (optional dict) gets 'nodes' and 'capped' filled in."""
    nbr_mask = build_nbr_mask(walls)
    last = max(num_at.values())
    start  = next(c for c, v in num_at.items() if v == 1)
    target = next(c for c, v in num_at.items() if v == last)
    num = num_at

    sols = 0
    nodes = 0
    capped = False

    def candidates(head, visited, nextnum):
        unvis = FULL & ~visited
        cand = []
        f = nbr_mask[head] & unvis
        while f:
            b = f & (-f); f ^= b
            nb = b.bit_length() - 1
            m = num.get(nb, 0)
            if m and m != nextnum:            # numbers only in order
                continue
            if m == last and (_popcount(visited) + 1) != N:  # 9 must be last
                continue
            cand.append(nb)
        # Warnsdorff: fewest onward moves first -> find/deny solutions fast
        cand.sort(key=lambda nb: _popcount(nbr_mask[nb] & unvis & ~(1 << nb)))
        return cand

    def prunes(nb, visited, count):
        """After tentatively visiting nb, can the rest still be a Ham path?"""
        uv = FULL & ~visited
        H = uv | (1 << nb)                     # remaining region incl. the head
        if nbr_mask[nb] & uv == 0:             # head has nowhere to go
            return False
        u = uv
        while u:
            b = u & (-u); u ^= b
            cc = b.bit_length() - 1
            d = _popcount(nbr_mask[cc] & H)
            if d <= 1 and cc != target:        # stranded, or a forced non-endpoint
                return False
        return _connected_from(1 << nb, H, nbr_mask)

    def dfs(head, visited, count, nextnum):
        nonlocal sols, nodes, capped
        nodes += 1
        if nodes > node_cap:
            capped = True
            return
        if count == N:
            if head == target:
                sols += 1
            return
        for nb in candidates(head, visited, nextnum):
            nv = visited | (1 << nb)
            if (count + 1) < N and not prunes(nb, nv, count + 1):
                continue
            m = num.get(nb, 0)
            dfs(nb, nv, count + 1, nextnum + 1 if m else nextnum)
            if sols >= cap or capped:
                return

    sys.setrecursionlimit(10000)
    dfs(start, 1 << start, 1, 2)
    if stats is not None:
        stats["nodes"] = nodes
        stats["capped"] = capped
    return sols

def is_unique(num_at, walls):
    return solve_count(num_at, walls, cap=2) == 1

def find_solution(num_at, walls, avoid=None, node_cap=3_000_000, stats=None):
    """Return the edge-set of one solution (optionally != `avoid`), or None.
    If `stats` is given, sets stats['capped'] True when the node cap was hit
    (so a None result means 'gave up', not 'proven no such solution')."""
    nbr_mask = build_nbr_mask(walls)
    last = max(num_at.values())
    start  = next(c for c, v in num_at.items() if v == 1)
    target = next(c for c, v in num_at.items() if v == last)
    num = num_at
    res = [None]
    nodes = [0]
    path = [start]

    def candidates(head, visited, nextnum):
        unvis = FULL & ~visited
        cand = []
        f = nbr_mask[head] & unvis
        while f:
            b = f & (-f); f ^= b
            nb = b.bit_length() - 1
            m = num.get(nb, 0)
            if m and m != nextnum:
                continue
            if m == last and (_popcount(visited) + 1) != N:
                continue
            cand.append(nb)
        cand.sort(key=lambda nb: _popcount(nbr_mask[nb] & unvis & ~(1 << nb)))
        return cand

    def prunes(nb, visited):
        uv = FULL & ~visited
        H = uv | (1 << nb)
        if nbr_mask[nb] & uv == 0:
            return False
        u = uv
        while u:
            b = u & (-u); u ^= b
            cc = b.bit_length() - 1
            if _popcount(nbr_mask[cc] & H) <= 1 and cc != target:
                return False
        return _connected_from(1 << nb, H, nbr_mask)

    def dfs(head, visited, count, nextnum):
        if res[0] is not None or nodes[0] > node_cap:
            return
        nodes[0] += 1
        if count == N:
            if head == target:
                es = frozenset(GL.edge(path[i], path[i + 1]) for i in range(N - 1))
                if avoid is None or es != avoid:
                    res[0] = es
            return
        for nb in candidates(head, visited, nextnum):
            nv = visited | (1 << nb)
            if (count + 1) < N and not prunes(nb, nv):
                continue
            m = num.get(nb, 0)
            path.append(nb)
            dfs(nb, nv, count + 1, nextnum + 1 if m else nextnum)
            path.pop()
            if res[0] is not None:
                return

    dfs(start, 1 << start, 1, 2)
    if stats is not None:
        stats["nodes"] = nodes[0]
        stats["capped"] = (res[0] is None and nodes[0] > node_cap)
    return res[0]

def solve_path(num_at, walls, node_cap=3_000_000):
    """Return the ordered solution path (list of 64 cells from '1' to '9'),
    or None. For a unique level this is THE path."""
    nbr_mask = build_nbr_mask(walls)
    last = max(num_at.values())
    start  = next(c for c, v in num_at.items() if v == 1)
    target = next(c for c, v in num_at.items() if v == last)
    num = num_at
    res = [None]
    nodes = [0]
    path = [start]

    def candidates(head, visited, nextnum):
        unvis = FULL & ~visited
        cand = []
        f = nbr_mask[head] & unvis
        while f:
            b = f & (-f); f ^= b
            nb = b.bit_length() - 1
            m = num.get(nb, 0)
            if m and m != nextnum:
                continue
            if m == last and (_popcount(visited) + 1) != N:
                continue
            cand.append(nb)
        cand.sort(key=lambda nb: _popcount(nbr_mask[nb] & unvis & ~(1 << nb)))
        return cand

    def prunes(nb, visited):
        uv = FULL & ~visited
        H = uv | (1 << nb)
        if nbr_mask[nb] & uv == 0:
            return False
        u = uv
        while u:
            b = u & (-u); u ^= b
            cc = b.bit_length() - 1
            if _popcount(nbr_mask[cc] & H) <= 1 and cc != target:
                return False
        return _connected_from(1 << nb, H, nbr_mask)

    def dfs(head, visited, count, nextnum):
        if res[0] is not None or nodes[0] > node_cap:
            return
        nodes[0] += 1
        if count == N:
            if head == target:
                res[0] = path[:]
            return
        for nb in candidates(head, visited, nextnum):
            nv = visited | (1 << nb)
            if (count + 1) < N and not prunes(nb, nv):
                continue
            m = num.get(nb, 0)
            path.append(nb)
            dfs(nb, nv, count + 1, nextnum + 1 if m else nextnum)
            path.pop()
            if res[0] is not None:
                return

    dfs(start, 1 << start, 1, 2)
    return res[0]

def make_unique_level(rng, k=9, max_walls=60, node_cap=600_000, on_wall=None):
    """Build a provably-unique level: random Hamiltonian solution + numbers,
    then add minimal walls (counterexample-guided) until only that path works.
    Boards whose uniqueness can't be *proven* within node_cap are abandoned and
    a fresh path is tried, so the batch never stalls.
    Returns (num_at, walls, path) or None."""
    for _ in range(400):
        path = GL.hamiltonian(rng)
        if path is None:
            continue
        inner = sorted(rng.sample(range(1, N - 1), k - 2))
        idxs = [0] + inner + [N - 1]
        cells = [path[i] for i in idxs]
        rows = [c // G for c in cells]
        if any(rows.count(r) > 4 for r in set(rows)):     # sprite/scanline cap
            continue
        num_at = {cells[i]: i + 1 for i in range(k)}
        sol = frozenset(GL.edge(path[i], path[i + 1]) for i in range(N - 1))

        walls = set()
        while len(walls) <= max_walls:
            st = {}
            alt = find_solution(num_at, walls, avoid=sol, node_cap=node_cap, stats=st)
            if alt is None:
                if st.get("capped"):
                    break                                 # too slow to verify -> new path
                return num_at, walls, path                # proven unique
            killers = [e for e in alt if e not in sol and e not in walls]
            if not killers:
                break
            walls.add(rng.choice(killers))
            if on_wall:
                on_wall(len(walls))
    return None

# --------------------------------------------------------------------------
def main():
    n_levels = int(sys.argv[1]) if len(sys.argv) > 1 else 20
    seed     = int(sys.argv[2]) if len(sys.argv) > 2 else 7
    CAP = 999
    import random
    rng = random.Random(seed)

    print(f"NINELINE uniqueness solver  --  {n_levels} levels, seed {seed}")
    print("counting solutions per level (a good puzzle has exactly 1)\n")
    print(f"{'lvl':>3} {'walls':>5} {'solutions':>10} {'verdict':<7} {'nodes':>8} {'time':>7}")
    print("-" * 50)

    counts, uniq, t_all, made = [], 0, time.time(), 0
    while made < n_levels:
        res = GL.make_level(rng, 9, n_walls=rng.randint(8, 26))
        if res is None:
            continue
        num_at, walls, last, path = res
        made += 1

        sys.stdout.write(f"{made:>3} {len(walls):>5}   solving...")
        sys.stdout.flush()

        st = {}
        t0 = time.time()
        c = solve_count(num_at, walls, cap=CAP, node_cap=2_000_000, stats=st)
        dt = time.time() - t0

        shown = f"{CAP}+" if (c >= CAP or st.get("capped")) else str(c)
        verdict = "UNIQUE" if c == 1 else "MULTI"
        counts.append(c)
        if c == 1:
            uniq += 1
        sys.stdout.write(
            f"\r{made:>3} {len(walls):>5} {shown:>10} {verdict:<7} "
            f"{st.get('nodes', 0):>8} {dt:>6.2f}s        \n")
        sys.stdout.flush()

    counts.sort()
    med = counts[len(counts) // 2]
    print("-" * 50)
    print(f"UNIQUE: {uniq}/{n_levels}    "
          f"solutions per level  min={counts[0]}  median={med}  max={'999+' if counts[-1] >= CAP else counts[-1]}    "
          f"({time.time() - t_all:.1f}s)")
    print("\n=> today's levels are far from unique; the wall-adding loop that "
          "uses this solver\n   is what will force each down to a single solution.")

def demo_unique():
    n_levels = int(sys.argv[2]) if len(sys.argv) > 2 else 8
    seed     = int(sys.argv[3]) if len(sys.argv) > 3 else 7
    import random
    rng = random.Random(seed)

    print(f"NINELINE unique-level generator  --  {n_levels} levels, seed {seed}")
    print("start with 0 walls, then add one wall per alternative solution until unique\n")

    t_all = time.time()
    wall_counts = []
    for i in range(n_levels):
        sys.stdout.write(f"level {i + 1:>3}:  adding walls ")
        sys.stdout.flush()
        t0 = time.time()
        res = make_unique_level(rng, on_wall=lambda n: (sys.stdout.write("."), sys.stdout.flush()))
        dt = time.time() - t0
        if res is None:
            print("  (gave up)")
            continue
        num_at, walls, path = res
        chk = solve_count(num_at, walls, cap=2)          # verify: must be exactly 1
        wall_counts.append(len(walls))
        print(f"  -> {len(walls)} walls, solutions={chk}  "
              f"[{'UNIQUE' if chk == 1 else 'BUG!'}]  {dt:.2f}s")

    wall_counts.sort()
    print(f"\nall unique.  walls used: min={wall_counts[0]} "
          f"median={wall_counts[len(wall_counts)//2]} max={wall_counts[-1]}  "
          f"(total {time.time() - t_all:.1f}s)")

def generate():
    """Generate N provably-unique levels, sort easy->hard, write levels.h/.c."""
    n    = int(sys.argv[2]) if len(sys.argv) > 2 else 500
    seed = int(sys.argv[3]) if len(sys.argv) > 3 else 7
    import random
    rng = random.Random(seed)

    print(f"Generating {n} UNIQUE levels (seed {seed}) ...")
    levels = []
    t0 = time.time()
    while len(levels) < n:
        res = make_unique_level(rng)
        if res is None:
            continue
        num_at, walls, path = res
        num_cell = [0] * 9
        for cell, num in num_at.items():
            num_cell[num - 1] = cell
        vwall, hwall = GL.wall_bytes(walls)
        diff = GL.difficulty(path, walls, num_at)
        levels.append((diff, num_cell, vwall, hwall, len(walls)))
        if len(levels) % 10 == 0 or len(levels) == n:
            el = time.time() - t0
            print(f"  {len(levels):>4}/{n}   {el:5.0f}s   {el/len(levels):.2f}s/lvl")

    levels.sort(key=lambda L: L[0])                        # easy -> hard
    wc = sorted(L[4] for L in levels)
    LEVELS_BANK = 2
    with open("levels.h", "w") as f:
        f.write("// AUTO-GENERATED by solver.py generate -- provably-unique levels.\n")
        f.write("#ifndef LEVELS_H\n#define LEVELS_H\n")
        f.write("typedef struct { unsigned char num_count; unsigned char num_cell[9]; "
                "unsigned char vwall[8]; unsigned char hwall[8]; } Level;\n\n")
        f.write(f"#define N_LEVELS {len(levels)}\n#define LEVELS_BANK {LEVELS_BANK}\n\n")
        f.write("extern const Level levels[N_LEVELS];\n#endif\n")
    with open("levels.c", "w") as f:
        f.write("// AUTO-GENERATED by solver.py generate -- provably-unique levels.\n")
        f.write(f"#pragma bank {LEVELS_BANK}\n#include \"levels.h\"\n\n")
        f.write("const Level levels[N_LEVELS] = {\n")
        for (diff, num_cell, vwall, hwall, nw) in levels:
            nc = ", ".join(str(x) for x in num_cell)
            vw = ", ".join(str(x) for x in vwall)
            hw = ", ".join(str(x) for x in hwall)
            f.write(f"  {{ 9, {{ {nc} }}, {{ {vw} }}, {{ {hw} }} }},\n")
        f.write("};\n")
    print(f"\nWrote levels.h + levels.c: {len(levels)} unique levels.")
    print(f"walls per level: min={wc[0]} median={wc[len(wc)//2]} max={wc[-1]}  "
          f"(total {time.time() - t0:.0f}s)")

def gen_paths():
    """Recover each committed level's unique solution and pack it (63 direction
    steps x 2 bits = 16 bytes) into paths.h / paths.c.  No regeneration: the
    levels are unique, so their single solution is deterministic."""
    import re, time
    PATHS_BANK = 3
    rows = re.findall(r"\{\s*9,\s*\{([^}]*)\},\s*\{([^}]*)\},\s*\{([^}]*)\}\s*\}",
                      open("levels.c").read())
    print(f"Recovering solution paths for {len(rows)} levels ...")
    packed_all = []
    t0 = time.time()
    for idx, row in enumerate(rows):
        nc = [int(x) for x in row[0].split(",")]
        vw = [int(x) for x in row[1].split(",")]
        hw = [int(x) for x in row[2].split(",")]
        num_at = {nc[i]: i + 1 for i in range(9)}
        walls = set()
        for r in range(G):
            for c in range(G - 1):
                if vw[r] & (1 << c): walls.add(GL.edge(r * G + c, r * G + c + 1))
            if r < G - 1:
                for c in range(G):
                    if hw[r] & (1 << c): walls.add(GL.edge(r * G + c, (r + 1) * G + c))
        p = solve_path(num_at, walls)
        assert p and len(p) == N and p[0] == nc[0], f"level {idx}: no/short path"
        packed = [0] * 16
        for i in range(N - 1):                     # 63 steps, 2 bits each
            a, b = p[i], p[i + 1]
            dv = 0 if b == a - G else 1 if b == a + G else 2 if b == a - 1 else 3
            packed[i // 4] |= (dv & 3) << ((i % 4) * 2)
        packed_all.append(packed)
        if (idx + 1) % 100 == 0:
            print(f"  {idx + 1}/{len(rows)}  ({time.time() - t0:.0f}s)")

    with open("paths.h", "w") as f:
        f.write("// AUTO-GENERATED by solver.py paths -- packed unique solutions.\n")
        f.write('#ifndef PATHS_H\n#define PATHS_H\n#include "levels.h"\n\n')
        f.write(f"#define PATHS_BANK {PATHS_BANK}\n#define PATH_BYTES 16\n\n")
        f.write("extern const unsigned char paths[N_LEVELS][PATH_BYTES];\n#endif\n")
    with open("paths.c", "w") as f:
        f.write("// AUTO-GENERATED by solver.py paths -- packed unique solutions.\n")
        f.write(f"#pragma bank {PATHS_BANK}\n#include \"paths.h\"\n\n")
        f.write("const unsigned char paths[N_LEVELS][PATH_BYTES] = {\n")
        for packed in packed_all:
            f.write("  { " + ", ".join(str(b) for b in packed) + " },\n")
        f.write("};\n")
    print(f"Wrote paths.h + paths.c: {len(rows)} paths ({time.time() - t0:.0f}s)")

if __name__ == "__main__":
    mode = sys.argv[1] if len(sys.argv) > 1 else ""
    if mode == "unique":
        demo_unique()
    elif mode == "generate":
        generate()
    elif mode == "paths":
        gen_paths()
    else:
        main()
