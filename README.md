# NINELINE

A **Game Boy** puzzle game (a "Zip"-style one-line puzzle) built with [GBDK-2020](https://github.com/gbdk-2020/gbdk-2020).

Draw **one continuous line** that starts on **1**, passes the numbers **1 → 9 in order**, and **fills every cell** on the board — without crossing your own path or a wall.

<p align="center">
  <img src="media/gameplay.gif" width="360" alt="NINELINE gameplay">
</p>

<p align="center">
  <img src="media/title.png" width="300" alt="Title screen">
  &nbsp;
  <img src="media/menu.png" width="300" alt="Menu">
</p>

## Features

- **500 hand-verified-solvable levels**, sorted **easy → hard** so the campaign ramps up.
- **Two ways to play:**
  - **Train** — relaxed, unlimited undo. Choose **Marathon** (levels in order) or **Shuffle** (random).
  - **Challenge** — start with 3 backtracks (+1 per level cleared); it's game over when you're stuck with none left. Score by speed + stars.
- **Scoring & high scores** — `max(0, 60 − seconds) + 10 × stars` per level, with a **battery-backed** top-5 table that survives power-off.
- **Music** on channels 1–3 with sound effects on the noise channel.
- 16×16 cells filling the screen, rounded path rendering, and a path-drawn logo.

## Controls

| Button | In game |
|---|---|
| **D-pad** | Extend / retract the path |
| **A + direction** | Dash (slide until blocked) |
| **B** | Undo one cell |
| **A** | Next level (after a win) |
| **SELECT** | Quit to menu |
| **START** | Menus / confirm |

## Building

Requires **[GBDK-2020](https://github.com/gbdk-2020/gbdk-2020)**, **Python 3**, and **make**.

```bash
# point the build at your GBDK-2020 install
make GBDK=/path/to/gbdk
```

This produces `nineline.gb` (a 64 KB MBC1+RAM+BATTERY ROM). Run it in any Game Boy
emulator (e.g. [SameBoy](https://sameboy.github.io/), mGBA) or on real hardware via a flash cart.

The build regenerates its graphics and levels from the Python generators:
`gen_tiles.py` → `gfx.h`, and `gen_levels.py <count> <seed>` → `levels.h` / `levels.c`.

## Credits

- **Music — “GB Studio Tracks Vol. 1” by Victor Valdez (Mr. V / VHVS).**
  A free asset pack of Game Boy tracks: <https://victorvaldez.itch.io/gb-studio-tracks-vol-1>
  Please support the artist. The music is **not** covered by this project's MIT license.
- **[GBT-Player](https://github.com/AntonioND/gbt-player)** by Antonio Niño Díaz — MIT
  (the music engine; `gbt_player.*`). See [`licenses/gbt-player-LICENSE.txt`](licenses/gbt-player-LICENSE.txt).
- **[GBDK-2020](https://github.com/gbdk-2020/gbdk-2020)** — the toolchain/SDK (not bundled here).

## License

NINELINE's own source code is released under the **MIT License** — see [`LICENSE`](LICENSE).
Third-party components keep their own licenses (see Credits above).
