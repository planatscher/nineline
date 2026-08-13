# Point this at wherever gbdk lives relative to this Makefile
GBDK   = ../../gbdk
LCC    = $(GBDK)/bin/lcc

ROM    = nineline.gb

# Sources: game code, banked level data, GBT-Player runtime, and one song.
# .s / banked .c files each land in their own ROM bank.
SRCS   = main.c levels.c song_a.c gbt_player.s gbt_player_bank1.s
OBJS   = main.o levels.o song_a.o gbt_player.o gbt_player_bank1.o

# MBC1 + RAM + BATTERY (0x03), 4 ROM banks (64KB: banks 0-3 hold everything),
# 1 SRAM bank. (Content is ~28KB; 4 banks is the power-of-two floor with music.)
LCCFLAGS = -Wl-yt0x03 -Wl-yo4 -Wm-ya1 -Wl-j -Wm-ynNINELINE

all: $(ROM)

# gfx.h is cheap to regenerate, so let make rebuild it on demand.
gfx.h: gen_tiles.py
	python3 gen_tiles.py

# levels.h / levels.c are the provably-unique level set. Generating them is
# slow (~20 min for 500), so they are COMMITTED and NOT rebuilt automatically.
# To regenerate a fresh unique set:  make levels   (then commit the result).
levels:
	python3 solver.py generate 500 7

%.o: %.c gfx.h levels.h
	$(LCC) $(LCCFLAGS) -c -o $@ $<

%.o: %.s
	$(LCC) $(LCCFLAGS) -c -o $@ $<

$(ROM): $(OBJS)
	$(LCC) $(LCCFLAGS) -o $(ROM) $(OBJS)

clean:
	rm -f *.gb *.map *.sym *.o *.lst *.ihx *.cdb *.adb *.asm *.rst *.noi

.PHONY: all clean levels
