# Point this at wherever gbdk lives relative to this Makefile
GBDK   = ../../gbdk
LCC    = $(GBDK)/bin/lcc

ROM    = nineline.gb

# Sources: game code, banked level data, GBT-Player runtime, and one song.
# .s / banked .c files each land in their own ROM bank.
# 7 rotating music tracks live in banks 4 (mus_1/4/6/16) and 5 (mus_18/20/21).
SONGS  = mus_1.c mus_4.c mus_6.c mus_16.c mus_18.c mus_20.c mus_21.c
SONGO  = mus_1.o mus_4.o mus_6.o mus_16.o mus_18.o mus_20.o mus_21.o
SRCS   = main.c levels.c paths.c $(SONGS) gbt_player.s gbt_player_bank1.s
OBJS   = main.o levels.o paths.o $(SONGO) gbt_player.o gbt_player_bank1.o

# MBC1 + RAM + BATTERY (0x03), 8 ROM banks (128KB): banks 0-3 = code/tiles,
# player, levels, paths; banks 4-5 = the 7 songs.  1 SRAM bank.
LCCFLAGS = -Wl-yt0x03 -Wl-yo8 -Wm-ya1 -Wl-j -Wm-ynNINELINE

all: $(ROM)

# gfx.h is cheap to regenerate, so let make rebuild it on demand.
gfx.h: gen_tiles.py
	python3 gen_tiles.py

# levels.h/.c (unique level set) and paths.h/.c (their solutions, for hints) are
# COMMITTED because generating levels is slow (~20 min). Regenerate both with:
#   make levels     (then commit the result)
levels:
	python3 solver.py generate 500 7
	python3 solver.py paths

%.o: %.c gfx.h levels.h paths.h
	$(LCC) $(LCCFLAGS) -c -o $@ $<

%.o: %.s
	$(LCC) $(LCCFLAGS) -c -o $@ $<

$(ROM): $(OBJS)
	$(LCC) $(LCCFLAGS) -o $(ROM) $(OBJS)

clean:
	rm -f *.gb *.map *.sym *.o *.lst *.ihx *.cdb *.adb *.asm *.rst *.noi

.PHONY: all clean levels
