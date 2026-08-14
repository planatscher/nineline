# NINELINE

A **Game Boy** logic puzzle (a "Zip"-style one-line puzzle) built with [GBDK-2020](https://github.com/gbdk-2020/gbdk-2020).

Draw **one continuous line** that starts on **1**, passes the numbers **1 → 9 in order**, and **fills every cell** on the board — without crossing your own path or a wall. Every level has **exactly one solution**.

<p align="center">
  <img src="media/gameplay.gif" width="360" alt="NINELINE gameplay">
</p>

<p align="center">
  <img src="media/title.png" width="240" alt="Title screen">
  &nbsp;
  <img src="media/menu.png" width="240" alt="Menu">
  &nbsp;
  <img src="media/howto.png" width="240" alt="How to play">
</p>

## Features

- **500 provably-unique levels** — each is verified by an offline solver to have a *single* solution, so every move is a real deduction (no "close enough" paths).
- **Difficulty curve** — levels are sorted **easy → hard**: gentle, wall-heavy boards early; wide-open boards (as few as 4 walls) late.
- **Two ways to play** (pick the level order — **Marathon** = 1→500 in order, **Shuffle** = random — for either):
  - **Train** — relaxed, unlimited undo, no timer pressure.
  - **Challenge** — start with **3 lives** and **5 backtracks**; clearing a level refills backtracks (+2, and always to at least 4). Get stuck with no backtracks and you lose a life; lose all three and it's game over. Earn an **extra life every 200 points**. Scored, with a countdown per level.
- **Hints** — stuck on a level? **Hold START** for a directional arrow hint (see below). Free in Train; caps the level to 1 star in Challenge.
- **Scoring & high scores** — `max(0, 120 − seconds) + 10 × stars` per level (0–3 stars by how few undos you used), with a **battery-backed** top-5 table that survives power-off.
- **Rotating soundtrack** — 7 Game Boy tracks (GBT-Player, channels 1–3) that change as you progress, with sound effects on the noise channel.
- Full-screen 16×16 board, rounded path rendering, and a path-drawn logo.

## Controls

| Button | Action |
|---|---|
| **D-pad** | Extend / retract the path |
| **A + direction** | Dash — slide until something stops you |
| **B** | Undo one cell |
| **Hold START** (in a level) | Show a directional hint |
| **A** | Next level (after a win) |
| **SELECT** | Quit to the menu |
| **START** | Menus / confirm |

## How the hint works

Because every level has exactly **one** solution, any wrong move eventually leaves you stuck. **Hold START** and NINELINE compares your line against the solution:

- **Still on track** → a single arrow on your current cell points to the correct next move.
- **You went wrong earlier** → arrows trace *back* along your path to the last cell that was still correct, then a forward arrow there shows the direction you should have taken. In other words: "undo to here, then go this way."

The clock keeps running while you peek, and in **Challenge** a hinted level is capped to 1 star — so a hint helps, but it isn't free.

## Scoring

Each cleared level scores:

```
max(0, 120 − seconds)  +  10 × stars
```

- **Time** — a per-level bonus that counts **down from 2:00**. Solve fast to keep it; it never goes negative.
- **Stars** — **3** for a no-undo solve, **2** for ≤3 undos, **1** otherwise (a hint caps this at 1).

Scores accumulate across a Challenge run and the top **5** are kept in battery-backed save RAM. Train is unscored — play it to learn a board with no pressure.

## Play it

Grab `nineline.gb` from the [latest release](https://github.com/planatscher/nineline/releases) and run it in a Game Boy
emulator ([SameBoy](https://sameboy.github.io/), mGBA, …) or flash it to a cartridge. It's a 64 KB MBC1 ROM with battery-backed save for high scores.

## Building from source

Requires **[GBDK-2020](https://github.com/gbdk-2020/gbdk-2020)**, **Python 3**, and **make**.

```bash
make GBDK=/path/to/gbdk        # -> nineline.gb
```

- `gen_tiles.py` → `gfx.h` (graphics) is regenerated automatically by `make`.
- `levels.h` / `levels.c` (the 500 unique levels) are **committed** because generating them is slow. To make a fresh set:
  ```bash
  make levels                  # runs: python3 solver.py generate 500 7  (~20 min)
  ```

## How the levels are made

`solver.py` is an offline tool (never runs on the Game Boy):

- It counts a level's solutions with a heavily-pruned search (connectivity, dead-end, and number-order pruning).
- `make_unique_level` builds a random solution, drops the numbers along it, then **adds minimal walls one at a time** — each wall kills an alternative solution without breaking the intended one — until exactly one solution remains.

```bash
python3 solver.py                 # count solutions of random levels (they are NOT unique without the walls)
python3 solver.py unique 8 7      # watch walls being added until a level is unique
python3 solver.py generate 500 7  # write levels.h / levels.c
```

The Game Boy only ever stores the finished numbers + walls (26 bytes per level).

## Credits

- **Music — “Mr. V’s Jukebox” by Victor Valdez (Mr. V / VHVS).**
  A free asset pack of Game Boy tracks: <https://victorvaldez.itch.io/mrvsjukebox>
  NINELINE uses 7 of these tracks, rotating as you play. Please support the artist. The music is **not** covered by this project's MIT license.
- **[GBT-Player](https://github.com/AntonioND/gbt-player)** by Antonio Niño Díaz — MIT
  (the music engine; `gbt_player.*`). See [`licenses/gbt-player-LICENSE.txt`](licenses/gbt-player-LICENSE.txt).
- **[GBDK-2020](https://github.com/gbdk-2020/gbdk-2020)** — the toolchain/SDK (not bundled here).

## License

NINELINE's own source code is released under the **MIT License** — see [`LICENSE`](LICENSE).
Third-party components keep their own licenses (see Credits above).
