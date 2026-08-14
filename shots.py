#!/usr/bin/env python3
"""Render NINELINE screenshots + a self-drawing gameplay GIF from the real ROM
using PyBoy (headless).  Replays level 0's packed solution so the GIF shows the
line drawing itself 1->9.  Output goes to media/.

Note: hardcodes level 0's solution bytes for the GIF; refresh if levels change."""
import os, re
from PIL import Image
from pyboy import PyBoy

ROM = "nineline.gb"
OUT = "media"
os.makedirs(OUT, exist_ok=True)

# level 0's packed solution (paths.c, first row) -> 2-bit dirs
PATHS0 = [15, 0, 168, 170, 253, 127, 170, 218, 255, 167, 170, 213, 112, 61, 242, 39]
DIRS = [(PATHS0[i >> 2] >> ((i & 3) * 2)) & 3 for i in range(63)]
BTN = {0: "up", 1: "down", 2: "left", 3: "right"}

# DMG "classic" green palette, mapped from PyBoy's 4 gray levels (light->dark)
DMG = [(0xE0, 0xF8, 0xD0), (0x88, 0xC0, 0x70), (0x34, 0x68, 0x56), (0x08, 0x18, 0x20)]

# address of the progress array, to seed the Replay-list screenshot
PROG_ADDR = int(re.search(r"([0-9A-Fa-f]{8})\s+_prog\b", open("nineline.map").read()).group(1), 16)

pb = PyBoy(ROM, window="null", sound_emulated=False)
pb.set_emulation_speed(0)


def frame():
    return pb.screen.image.convert("RGB")


def recolor(img):
    """Map the emulator's 4 shades to the DMG green palette."""
    src = img.convert("L")
    px = src.load()
    out = Image.new("RGB", src.size)
    op = out.load()
    for y in range(src.height):
        for x in range(src.width):
            v = px[x, y]
            idx = 0 if v > 200 else 1 if v > 130 else 2 if v > 60 else 3
            op[x, y] = DMG[idx]
    return out


def save(img, name, scale):
    img = recolor(img)
    img = img.resize((img.width * scale, img.height * scale), Image.NEAREST)
    img.save(os.path.join(OUT, name))
    print("wrote", name, img.size)


def press(b, hold=5, after=8):
    pb.button_press(b)
    pb.tick(hold, True)
    pb.button_release(b)
    pb.tick(after, True)


# --- boot -> title ---------------------------------------------------------
pb.tick(160, True)
save(frame(), "title.png", 3)

# seed progress so the Replay list has content (best-star per level, 2 bits each)
stars = [3, 3, 2, 3, 1, 2, 3, 2, 3, 1, 2, 3]
prog = bytearray(125)
for i, s in enumerate(stars):
    prog[i >> 2] |= (s & 3) << ((i & 3) * 2)
for i, b in enumerate(prog):
    pb.memory[PROG_ADDR + i] = b

# --- title -> main menu ----------------------------------------------------
press("start")
pb.tick(30, True)
save(frame(), "menu.png", 3)

# --- HOW TO PLAY (entry index 2) -> back -----------------------------------
press("down"); press("down"); press("a")
pb.tick(30, True)
save(frame(), "howto.png", 3)
press("b")
pb.tick(30, True)

# --- ADVENTURE -> REPLAY list -> back to main menu -------------------------
press("a")                      # ADVENTURE
pb.tick(24, True)
press("down"); press("a")       # REPLAY
pb.tick(30, True)
save(frame(), "replay.png", 3)
press("b"); pb.tick(20, True)   # back to Adventure submenu
press("b"); pb.tick(24, True)   # back to main menu

# --- CHALLENGE -> level 1 --------------------------------------------------
press("down")                   # ADVENTURE -> CHALLENGE
press("a")
pb.tick(45, True)               # load level 1
save(frame(), "gameplay.png", 3)

# --- replay the solution, collecting GIF frames ----------------------------
gif = [recolor(frame())]
for d in DIRS:
    press(BTN[d], hold=4, after=10)     # extra settle for the checkpoint hitstop
    gif.append(recolor(frame()))
pb.tick(60, True)               # let the win fanfare land
gif += [recolor(frame())] * 8   # hold the finished board

gif = [im.resize((im.width * 2, im.height * 2), Image.NEAREST) for im in gif]
gif[0].save(os.path.join(OUT, "gameplay.gif"), save_all=True,
            append_images=gif[1:], duration=90, loop=0, optimize=True)
print("wrote gameplay.gif", len(gif), "frames")

pb.stop()
