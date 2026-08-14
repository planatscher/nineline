/*
 * ZIP for Game Boy (GBDK-2020)
 * -----------------------------
 * Draw ONE path that starts on "1", passes the numbers in order, visits every
 * cell exactly once, and ends on the last number.  Walls block movement
 * between adjacent cells.  Levels are baked in from gen_levels.py.
 *
 * Controls:  D-pad = extend/retract path.   B = undo one cell.
 *            A + direction = dash (slide until blocked).
 *            A = next level after a win.        SELECT = quit to menu.
 */
#include <gb/gb.h>
#include <stdint.h>
#include <rand.h>
#include "gfx.h"
#include "levels.h"
#include "paths.h"
#include "gbt_player.h"

/* 7 music tracks (GBT-Player data in ROM banks 4-5).  Each level maps to a
 * fixed track via song_for_level() so a given level always sounds the same and
 * Adventure matches Challenge; the track changes every SONG_EVERY levels. */
#define N_SONGS    7
#define SONG_SPEED 7
#define SONG_START 4      /* index of track 18 in song_data[] -> plays first */
#define SONG_EVERY 3      /* advance to the next track every N levels         */
extern const unsigned char *const mus1_Data[];
extern const unsigned char *const mus4_Data[];
extern const unsigned char *const mus6_Data[];
extern const unsigned char *const mus16_Data[];
extern const unsigned char *const mus18_Data[];
extern const unsigned char *const mus20_Data[];
extern const unsigned char *const mus21_Data[];
const unsigned char *const *const song_data[N_SONGS] = {
    mus1_Data, mus4_Data, mus6_Data, mus16_Data, mus18_Data, mus20_Data, mus21_Data
};
const uint8_t song_bank[N_SONGS] = { 4, 4, 4, 4, 5, 5, 5 };
uint8_t cur_song;         /* track currently playing (index into song_data[]) */

/* connection / wall bits */
#define C_UP     1
#define C_DOWN   2
#define C_LEFT   4
#define C_RIGHT  8

/* Two modes: ADVENTURE (relaxed, sequential, saves progress) and CHALLENGE
 * (lives + score run from level 1).  `challenge` below selects between them. */
#define CHALLENGE_START_BT 5      /* backtracks you begin a Challenge run with */
#define CHALLENGE_FLOOR    4      /* each level tops the budget up to at least this */
#define CHALLENGE_REWARD   2      /* backtracks earned per level cleared */
#define LIVES_START        3      /* Challenge lives (retry a stuck board)          */
#define EXTRA_LIFE_EVERY 200      /* +1 life each time the score crosses this        */

#define HS_COUNT 5                /* high-score table size */

/* sprites: number n (1..9) uses OAM (n-1)*4 .. +3 (a 2x2 of 8x8 tiles);
 * OAM 36..39 = the four cursor corner brackets. */
#define NUM_OAM(n) (((n) - 1) * 4)
#define SPR_CUR0   36

#define GRID     8
#define N_CELLS  (GRID * GRID)
/* cells are 16x16 px = 2x2 tiles; grid is 16x16 tiles, centred on screen */
#define COL0     2               /* tile column of the grid's top-left  */
#define ROW0     2               /* tile row of the grid (rows 0-1 = big HUD) */
#define CTILE(c) (COL0 + (c) * 2)
#define RTILE(r) (ROW0 + (r) * 2)

uint8_t grid_num[GRID][GRID];   /* 0, or 1..9 checkpoint number */
uint8_t wallm[GRID][GRID];      /* wall bits per cell           */
uint8_t sol_cell[N_CELLS];      /* THE solution as an ordered cell list (hints) */
uint8_t sol_len;                /* number of cells in sol_cell                  */
uint8_t hinted;                 /* 1 if a hint was used this level              */
uint8_t visited[GRID][GRID];
uint8_t cmask[GRID][GRID];      /* path-line connections        */
uint8_t path_r[N_CELLS];
uint8_t path_c[N_CELLS];
uint8_t path_len;
uint8_t next_num;
uint8_t num_count;              /* how many numbers this level has */
uint16_t cur_level;             /* 0..N_LEVELS-1 (can exceed 255)   */
uint8_t won;
uint8_t backtracks;             /* undo runs THIS level (for the star rating) */
uint8_t bt_streak;              /* 1 while in a consecutive-undo run       */
uint16_t seconds;               /* elapsed seconds this level */
uint8_t fcount;                 /* frames toward the next second */

uint8_t challenge;               /* 1 = Challenge run, 0 = Adventure (relaxed) */
uint8_t bt_left;                /* Challenge: backtracks remaining (budget) */
uint16_t run_total;             /* Challenge: accumulated score this run    */
uint8_t lives;                  /* Challenge: lives left (heart counter)     */
uint16_t next_life;             /* Challenge: score threshold for next +1 life */
uint8_t game_over;
uint16_t hi[HS_COUNT];          /* high-score table (descending)            */

/* Adventure progress: 2 bits per level = best star rating (0 = unsolved).
 * Solved levels are always a prefix 1..k, since Adventure is sequential. */
#define PROG_BYTES ((N_LEVELS + 3) / 4)
uint8_t prog[PROG_BYTES];

/* battery-backed cartridge RAM lives at 0xA000 (MBC1+RAM+BATTERY) */
#define SRAM ((uint8_t *)0xA000)
/* SRAM map: [0..1] magic 'N''L'  [2..11] hi[5]  [12] progress guard  [13..] prog */
#define PROG_GUARD_OFF 12
#define PROG_DATA_OFF  13
#define PROG_GUARD     0x51        /* bump if the progress format ever changes */

void hs_load(void) {
    uint8_t i;
    ENABLE_RAM;
    if (SRAM[0] == 'N' && SRAM[1] == 'L') {              /* magic present */
        for (i = 0; i < HS_COUNT; i++)
            hi[i] = SRAM[2 + i * 2] | ((uint16_t)SRAM[3 + i * 2] << 8);
    } else {
        for (i = 0; i < HS_COUNT; i++) hi[i] = 0;
    }
    DISABLE_RAM;
}

void hs_save(void) {
    uint8_t i;
    ENABLE_RAM;
    SRAM[0] = 'N'; SRAM[1] = 'L';
    for (i = 0; i < HS_COUNT; i++) {
        SRAM[2 + i * 2] = (uint8_t)(hi[i] & 0xFF);
        SRAM[3 + i * 2] = (uint8_t)(hi[i] >> 8);
    }
    DISABLE_RAM;
}

void hs_insert(uint16_t s) {
    uint8_t i, j;
    for (i = 0; i < HS_COUNT; i++)
        if (s > hi[i]) {
            for (j = HS_COUNT - 1; j > i; j--) hi[j] = hi[j - 1];
            hi[i] = s;
            return;
        }
}

/* --- Adventure progress (battery-backed) ------------------------------ */
void prog_load(void) {
    uint16_t i;
    ENABLE_RAM;
    if (SRAM[PROG_GUARD_OFF] == PROG_GUARD)
        for (i = 0; i < PROG_BYTES; i++) prog[i] = SRAM[PROG_DATA_OFF + i];
    else
        for (i = 0; i < PROG_BYTES; i++) prog[i] = 0;   /* new/old cart */
    DISABLE_RAM;
}

void prog_save(void) {
    uint16_t i;
    ENABLE_RAM;
    SRAM[PROG_GUARD_OFF] = PROG_GUARD;
    for (i = 0; i < PROG_BYTES; i++) SRAM[PROG_DATA_OFF + i] = prog[i];
    DISABLE_RAM;
}

uint8_t prog_get(uint16_t lvl) {            /* best stars for a level, 0 = unsolved */
    return (prog[lvl >> 2] >> ((lvl & 3) * 2)) & 3;
}

void prog_set(uint16_t lvl, uint8_t stars) {   /* keep the best rating */
    uint8_t sh = (uint8_t)((lvl & 3) * 2);
    if (stars > ((prog[lvl >> 2] >> sh) & 3))
        prog[lvl >> 2] = (uint8_t)((prog[lvl >> 2] & ~(3 << sh)) | (stars << sh));
}

uint16_t first_unsolved(void) {             /* resume point; N_LEVELS = all done */
    uint16_t i;
    for (i = 0; i < N_LEVELS; i++) if (prog_get(i) == 0) return i;
    return N_LEVELS;
}

/* top-left of a cell, in sprite coords (screen origin offset by 8,16) */
#define SPR_X(c) (CTILE(c) * 8 + 8)
#define SPR_Y(r) (RTILE(r) * 8 + 16)

void draw_cell(uint8_t r, uint8_t c) {
    uint8_t w = wallm[r][c];
    uint8_t x = CTILE(c), y = RTILE(r);
    uint16_t i;
    if (visited[r][c]) {
        i = w * 16 + cmask[r][c];
        set_bkg_tile_xy(x,     y,     conn_tl[i]);
        set_bkg_tile_xy(x + 1, y,     conn_tr[i]);
        set_bkg_tile_xy(x,     y + 1, conn_bl[i]);
        set_bkg_tile_xy(x + 1, y + 1, conn_br[i]);
    } else {
        set_bkg_tile_xy(x,     y,     empty_tl[w]);
        set_bkg_tile_xy(x + 1, y,     empty_tr[w]);
        set_bkg_tile_xy(x,     y + 1, empty_bl[w]);
        set_bkg_tile_xy(x + 1, y + 1, empty_br[w]);
    }
}

/* place a 2x2 sprite group (numbers and cursor share this shape) */
void move_quad(uint8_t base, uint8_t x, uint8_t y) {
    move_sprite(base + 0, x,     y);
    move_sprite(base + 1, x + 8, y);
    move_sprite(base + 2, x,     y + 8);
    move_sprite(base + 3, x + 8, y + 8);
}

void place_cursor(void) {
    move_quad(SPR_CUR0, SPR_X(path_c[path_len - 1]), SPR_Y(path_r[path_len - 1]));
}


/* --- double-size text (each glyph = a top tile over a bottom tile) --- */
uint8_t big_top(char ch) {
    if (ch >= 'A' && ch <= 'Z') return big_let_t[ch - 'A'];
    if (ch >= '0' && ch <= '9') return big_dig_t[ch - '0'];
    return 0;
}
uint8_t big_bot(char ch) {
    if (ch >= 'A' && ch <= 'Z') return big_let_b[ch - 'A'];
    if (ch >= '0' && ch <= '9') return big_dig_b[ch - '0'];
    return 0;
}
void print_big(uint8_t col, uint8_t row, const char *s) {
    while (*s) {
        set_bkg_tile_xy(col, row,     big_top(*s));
        set_bkg_tile_xy(col, row + 1, big_bot(*s));
        col++; s++;
    }
}
void big_num5(uint8_t col, uint8_t row, uint16_t v) {     /* 5 big digits */
    uint8_t i, dg;
    for (i = 5; i != 0; i--) {
        dg = v % 10;
        set_bkg_tile_xy(col + i - 1, row,     big_dig_t[dg]);
        set_bkg_tile_xy(col + i - 1, row + 1, big_dig_b[dg]);
        v /= 10;
    }
}
void big_num3(uint8_t col, uint8_t row, uint16_t v) {     /* 3 big digits */
    uint8_t i, dg;
    for (i = 3; i != 0; i--) {
        dg = v % 10;
        set_bkg_tile_xy(col + i - 1, row,     big_dig_t[dg]);
        set_bkg_tile_xy(col + i - 1, row + 1, big_dig_b[dg]);
        v /= 10;
    }
}

/* --- Double-height HUD in rows 0-1.  Relaxed: LVL nnn | B nn | m:ss
 *     Challenge:  nnnnn(score) | B nn | HEART nn | m:ss                  --- */
void big_cell(uint8_t col, uint8_t t, uint8_t b) {     /* one 2-tall tile pair */
    set_bkg_tile_xy(col, 0, t);
    set_bkg_tile_xy(col, 1, b);
}
void big_dig(uint8_t col, uint8_t d) { big_cell(col, big_dig_t[d], big_dig_b[d]); }
void big2(uint8_t col, uint8_t v) {                    /* 2 big digits (clamped 99) */
    if (v > 99) v = 99;
    big_dig(col, v / 10);
    big_dig(col + 1, v % 10);
}

/* HUD shifted 1 col right (base col 1) so the row is centred on screen */
void draw_level(void) {                                /* Adventure: L + 3 digits */
    uint16_t lv = cur_level + 1;
    print_big(2, 0, "L");
    big_dig(3, (uint8_t)((lv / 100) % 10));
    big_dig(4, (uint8_t)((lv / 10) % 10));
    big_dig(5, (uint8_t)(lv % 10));
}

void draw_score(void) {                                /* Challenge: cols 1-5 */
    big_num5(1, 0, run_total);
}

void draw_backtracks(void) {                           /* Challenge: budget "B nn" */
    print_big(7, 0, "B");
    big2(8, bt_left);
}

void draw_lives(void) {                                /* heart + 2-digit count */
    big_cell(11, BIG_HEART_T, BIG_HEART_B);
    big2(12, lives);
}

#define TIME_BONUS 120                /* Challenge scoring window (seconds) */
void draw_time(void) {
    /* Challenge shows remaining bonus time counting down 2:00 -> 0:00;
       TRAIN just shows elapsed time. */
    uint16_t t = challenge ? (seconds < TIME_BONUS ? TIME_BONUS - seconds : 0)
                           : seconds;
    uint8_t mn = (uint8_t)(t / 60);
    uint8_t sc = (uint8_t)(t % 60);
    if (mn > 9) mn = 9;
    big_dig(15, mn);
    big_cell(16, BIG_COLON_T, BIG_COLON_B);
    big_dig(17, sc / 10);
    big_dig(18, sc % 10);
}

/* Adventure HUD: live star rating (3 = no undo runs, 2 = <=3, else 1; a hint
 * caps it to 1).  Uses the 2-tall centred star pair so it aligns with L nnn. */
void draw_advstars(void) {
    uint8_t n = backtracks == 0 ? 3 : backtracks <= 3 ? 2 : 1;
    uint8_t i;
    if (hinted && n > 1) n = 1;
    for (i = 0; i < 3; i++) {
        uint8_t full = i < n;
        set_bkg_tile_xy(9 + i, 0, full ? STAR_FT : STAR_ET);
        set_bkg_tile_xy(9 + i, 1, full ? STAR_FB : STAR_EB);
    }
}

void draw_hud(void) {
    if (challenge) { draw_score(); draw_backtracks(); draw_lives(); }
    else           { draw_level(); draw_advstars(); }
    draw_time();
}

uint8_t dir_bit(uint8_t fr, uint8_t fc, uint8_t tr, uint8_t tc) {
    if (tr < fr) return C_UP;
    if (tr > fr) return C_DOWN;
    if (tc < fc) return C_LEFT;
    return C_RIGHT;
}

/* can the head extend to at least one neighbour (a legal forward move)? */
uint8_t can_forward(void) {
    static const int8_t dr[4] = { -1, 1, 0, 0 };
    static const int8_t dc[4] = { 0, 0, -1, 1 };
    uint8_t hr = path_r[path_len - 1], hc = path_c[path_len - 1], i, n;
    for (i = 0; i < 4; i++) {
        int8_t nri = (int8_t)hr + dr[i], nci = (int8_t)hc + dc[i];
        uint8_t nr, nc;
        if (nri < 0 || nri >= GRID || nci < 0 || nci >= GRID) continue;
        nr = (uint8_t)nri; nc = (uint8_t)nci;
        if (wallm[hr][hc] & dir_bit(hr, hc, nr, nc)) continue;
        if (visited[nr][nc]) continue;
        n = grid_num[nr][nc];
        if (n != 0 && n != next_num) continue;
        return 1;
    }
    return 0;
}

/* Challenge: dead when out of backtracks, not mid-undo, and no way forward */
uint8_t is_stuck(void) {
    return (challenge && bt_left == 0 && !bt_streak && !can_forward());
}

/* --- sound effects on the noise channel (4), so they don't clash with the
 *     music, which GBT-Player runs on channels 1-3.  `freq` is a legacy arg;
 *     higher = brighter click.  --- */
void blip(uint16_t freq) {
    uint8_t nr43;
    if      (freq >= 1900) nr43 = 0x28;    /* menu / confirm  */
    else if (freq >= 1700) nr43 = 0x38;    /* step            */
    else if (freq >= 1450) nr43 = 0x50;    /* undo            */
    else                   nr43 = 0x66;    /* denied (buzzy)  */
    NR51_REG |= 0x88;                      /* route channel 4 to L+R */
    NR41_REG = 0x3F;                       /* short length           */
    NR42_REG = 0xF2;                       /* vol 15, fast decay     */
    NR43_REG = nr43;
    NR44_REG = 0xC0;                       /* trigger + length-enable */
}

/* advance the music one frame; call once per rendered frame after vsync() */
void music_update(void) { gbt_update(); }

/* start playing song `i` from the rotation (loops until the next change). */
void play_song(uint8_t i) {
    gbt_play(song_data[i], song_bank[i], SONG_SPEED);
    gbt_loop(1);
    gbt_enable_channels(GBT_CHAN_1 | GBT_CHAN_2 | GBT_CHAN_3);
}

/* fixed track for a level: same sequence as Challenge (starts on SONG_START,
 * advances every SONG_EVERY levels), so a level always plays the same track. */
uint8_t song_for_level(uint16_t lvl) {
    return (uint8_t)((SONG_START + lvl / SONG_EVERY) % N_SONGS);
}
void set_level_song(uint16_t lvl) {      /* switch track only if it changes */
    uint8_t want = song_for_level(lvl);
    if (want != cur_song) { cur_song = want; play_song(want); }
}

/* juice: collecting a numbered checkpoint gives a quick bounce + bright click. */
void checkpoint_pop(uint8_t n, uint8_t r, uint8_t c) {
    static const uint8_t up[6] = { 2, 4, 4, 3, 1, 0 };   /* hop up, settle back */
    uint8_t i, x = SPR_X(c), y = SPR_Y(r), base = NUM_OAM(n);
    NR51_REG |= 0x88; NR41_REG = 0x30; NR42_REG = 0xF3;  /* first click */
    NR43_REG = 0x30; NR44_REG = 0xC0;
    for (i = 0; i < 6; i++) {
        move_quad(base, x, y - up[i]);
        if (i == 2) { NR43_REG = 0x18; NR44_REG = 0xC0; }   /* brighter 2nd click */
        vsync(); music_update();
    }
    move_quad(base, x, y);                               /* restore position */
}

/* juice: level-clear fanfare -- board pulse + a short rising arpeggio, then
 * it settles on the inverted "you won" palette. */
void win_fanfare(void) {
    static const uint8_t note[4] = { 0x30, 0x28, 0x1C, 0x10 };  /* rising */
    uint8_t i, j;
    for (i = 0; i < 4; i++) {
        NR51_REG |= 0x88; NR41_REG = 0x10; NR42_REG = 0xF4;
        NR43_REG = note[i]; NR44_REG = 0xC0;
        BGP_REG = (i & 1) ? 0x1B : 0xE4;                 /* pulse light<->invert */
        for (j = 0; j < 4; j++) { vsync(); music_update(); }
    }
    BGP_REG = 0x1B;                                      /* settle: fanfare invert */
}


void load_level(uint16_t idx) {
    uint8_t r, c, n;
    const Level *L = &levels[idx];

    set_level_song(idx);            /* this level's fixed track (before bank reads) */
    SWITCH_ROM(LEVELS_BANK);        /* level table lives in its own bank */
    num_count = L->num_count;

    for (r = 0; r < GRID; r++)
        for (c = 0; c < GRID; c++) {
            grid_num[r][c] = 0;
            visited[r][c]  = 0;
            cmask[r][c]    = 0;
            wallm[r][c]    = 0;
        }

    /* unpack packed walls (1 byte/row each) into the per-cell mask */
    for (r = 0; r < GRID; r++) {
        for (c = 0; c < GRID - 1; c++)
            if (L->vwall[r] & (1 << c)) {
                wallm[r][c]     |= C_RIGHT;
                wallm[r][c + 1] |= C_LEFT;
            }
        if (r < GRID - 1)
            for (c = 0; c < GRID; c++)
                if (L->hwall[r] & (1 << c)) {
                    wallm[r][c]     |= C_DOWN;
                    wallm[r + 1][c] |= C_UP;
                }
    }

    for (n = 0; n < num_count; n++) {
        uint8_t cell = L->num_cell[n];
        grid_num[cell / GRID][cell % GRID] = n + 1;
    }

    /* start on cell "1" */
    {
        uint8_t cell = L->num_cell[0];
        path_r[0] = cell / GRID;
        path_c[0] = cell % GRID;
    }
    path_len = 1;
    visited[path_r[0]][path_c[0]] = 1;
    next_num = 2;
    won = 0;
    backtracks = 0;
    bt_streak = 0;
    hinted = 0;
    seconds = 0;
    fcount = 0;
    if (challenge && bt_left < CHALLENGE_FLOOR)      /* never start a level near-empty */
        bt_left = CHALLENGE_FLOOR;

    for (r = 0; r < GRID; r++)
        for (c = 0; c < GRID; c++)
            draw_cell(r, c);

    /* number discs (each a 2x2 sprite group) on their cells */
    for (n = 1; n <= 9; n++) {
        if (n <= num_count) {
            uint8_t cell = L->num_cell[n - 1];
            move_quad(NUM_OAM(n), SPR_X(cell % GRID), SPR_Y(cell / GRID));
        } else {
            move_quad(NUM_OAM(n), 0, 0);   /* off-screen = hidden */
        }
    }

    place_cursor();
    draw_hud();
    BGP_REG = 0xE4;

    /* decode the packed unique solution into the ordered sol_cell[] list (hints).
       Done LAST: it switches to the paths bank, so no L->... reads may follow. */
    SWITCH_ROM(PATHS_BANK);
    {
        uint8_t cur = path_r[0] * GRID + path_c[0], nxt, i, dv;
        sol_cell[0] = cur; sol_len = 1;          /* ordered solution cell list */
        for (i = 0; i < N_CELLS - 1; i++) {
            dv = (paths[idx][i >> 2] >> ((i & 3) * 2)) & 3;
            if      (dv == 0) nxt = cur - GRID;
            else if (dv == 1) nxt = cur + GRID;
            else if (dv == 2) nxt = cur - 1;
            else              nxt = cur + 1;
            if (nxt >= N_CELLS) break;               /* defensive: never write OOB */
            cur = nxt;
            sol_cell[sol_len++] = cur;
        }
    }
    SWITCH_ROM(LEVELS_BANK);                          /* leave levels bank active */
}

void try_move(int8_t dr, int8_t dc) {
    uint8_t hr = path_r[path_len - 1];
    uint8_t hc = path_c[path_len - 1];
    int8_t  nri = (int8_t)hr + dr;
    int8_t  nci = (int8_t)hc + dc;
    uint8_t nr, nc, n, bit;

    if (nri < 0 || nri >= GRID || nci < 0 || nci >= GRID) return;
    nr = (uint8_t)nri;
    nc = (uint8_t)nci;

    bit = dir_bit(hr, hc, nr, nc);
    if (wallm[hr][hc] & bit) return;                 /* blocked by a wall */

    /* backtrack onto previous cell */
    if (path_len >= 2 && nr == path_r[path_len - 2] && nc == path_c[path_len - 2]) {
        uint8_t on;
        if (!bt_streak && challenge && bt_left == 0) {
            blip(1200);                              /* denied: no backtracks left */
            return;
        }
        on = grid_num[hr][hc];
        if (on != 0 && on == next_num - 1) next_num--;
        cmask[nr][nc] &= ~dir_bit(nr, nc, hr, hc);
        cmask[hr][hc] = 0;
        visited[hr][hc] = 0;
        path_len--;
        draw_cell(hr, hc);
        draw_cell(nr, nc);
        place_cursor();
        if (!bt_streak) {                            /* count a run of undos once */
            bt_streak = 1;
            backtracks++;
            if (challenge && bt_left) bt_left--;
            if (challenge) draw_backtracks(); else draw_advstars();
        }
        blip(1500);                                  /* lower blip = undo */
        return;
    }

    if (visited[nr][nc]) return;                     /* can't cross the path */

    n = grid_num[nr][nc];
    if (n != 0 && n != next_num) return;             /* numbers only in order */

    bt_streak = 0;                                   /* forward move ends the run */
    cmask[hr][hc] |= bit;
    cmask[nr][nc]  = dir_bit(nr, nc, hr, hc);
    visited[nr][nc] = 1;
    path_r[path_len] = nr;
    path_c[path_len] = nc;
    path_len++;
    if (n != 0) next_num++;
    draw_cell(hr, hc);
    draw_cell(nr, nc);
    place_cursor();

    if (path_len == N_CELLS && grid_num[nr][nc] == num_count) {
        uint8_t stars = backtracks == 0 ? 3 : backtracks <= 3 ? 2 : 1;
        uint8_t sc_stars = (hinted && stars > 1) ? 1 : stars;   /* a hint caps to 1 */
        won = 1;
        BGP_REG = 0x1B;                              /* invert = fanfare */
        if (challenge) {
            uint16_t s = (seconds < TIME_BONUS ? (uint16_t)(TIME_BONUS - seconds) : 0)
                         + (uint16_t)10 * sc_stars;
            if ((uint16_t)(run_total + s) < run_total) run_total = 0xFFFF;  /* clamp */
            else run_total += s;
            bt_left += CHALLENGE_REWARD;             /* reward for clearing */
            if (bt_left > 99) bt_left = 99;
            while (lives < 99 && run_total >= next_life) {   /* +1 life per 200 pts */
                lives++;
                next_life += EXTRA_LIFE_EVERY;
            }
            draw_score(); draw_backtracks(); draw_lives();
        } else {                                     /* Adventure: save best stars */
            prog_set(cur_level, sc_stars);
            prog_save();
            draw_advstars();                         /* reflect the final rating */
        }
        win_fanfare();
    } else if (n != 0) {
        checkpoint_pop(n, nr, nc);                   /* collected a checkpoint */
    } else {
        blip(1750);                                  /* higher blip = step */
    }
}

/* B button: retract the path one cell (a dedicated undo). Reuses try_move's
 * backtrack branch by moving toward the previous cell, so it respects the
 * Challenge backtrack budget exactly like reversing with the D-pad. */
void undo(void) {
    if (path_len < 2) return;
    try_move((int8_t)(path_r[path_len - 2] - path_r[path_len - 1]),
             (int8_t)(path_c[path_len - 2] - path_c[path_len - 1]));
}

/* A + direction: keep stepping forward in (dr,dc) until something stops us
 * (wall, edge, own path, or an out-of-order number). Forward-only, so it
 * can't be used to dodge the Challenge backtrack budget. */
void dash(int8_t dr, int8_t dc) {
    uint8_t old;
    /* refuse to "dash" straight back onto the previous cell */
    if (path_len >= 2 &&
        (uint8_t)(path_r[path_len - 1] + dr) == path_r[path_len - 2] &&
        (uint8_t)(path_c[path_len - 1] + dc) == path_c[path_len - 2])
        return;
    while (!won) {
        old = path_len;
        try_move(dr, dc);
        if (path_len <= old) break;          /* didn't advance -> stop */
    }
}

/* --- title screen: path-drawn "NINE LINE" logo + blinking "PRESS START" --- */
void draw_press(uint8_t vis) {
    static const char *P = "PRESS START";
    uint8_t i = 0, col = (20 - 11) / 2;
    while (P[i]) {
        set_bkg_tile_xy(col + i, 14, vis ? big_top(P[i]) : 0);
        set_bkg_tile_xy(col + i, 15, vis ? big_bot(P[i]) : 0);
        i++;
    }
}

void title_screen(void) {
    uint8_t tx, ty, prev = 0, t = 0, vis = 1;
    uint16_t ticks = 0;                   /* how long the player waits = entropy */

    init_bkg(0);
    for (ty = 0; ty < LOGO_TH; ty++)
        for (tx = 0; tx < LOGO_TW; tx++)
            set_bkg_tile_xy(tx, 1 + ty, logo_map[ty * LOGO_TW + tx]);
    draw_press(vis);
    BGP_REG = 0xE4;

    while (1) {
        uint8_t keys = joypad();
        uint8_t pressed = keys & ~prev;
        prev = keys;
        if (pressed & (J_START | J_A)) {
            /* seed RNG: wait time in the high byte, fast divider reg in the low */
            initrand(((uint16_t)ticks << 8) ^ (uint16_t)DIV_REG);
            blip(1923);
            return;
        }
        ticks++;
        if (++t >= 30) { t = 0; vis = !vis; draw_press(vis); }
        vsync(); music_update();
    }
}

/* Generic vertical menu under the NINELINE title. Returns the chosen index,
 * or 255 if B is pressed while allow_back is set. */
/* path-style NINELINE heading (tile rows 1..3) */
void draw_menulogo(void) {
    uint8_t tx, ty;
    for (ty = 0; ty < MENULOGO_TH; ty++)
        for (tx = 0; tx < MENULOGO_TW; tx++)
            set_bkg_tile_xy(tx, 1 + ty, menulogo_map[ty * MENULOGO_TW + tx]);
}

uint8_t choose(const char *const *items, uint8_t n, uint8_t allow_back) {
    uint8_t sel = 0, prev = joypad(), i;   /* ignore the button held on entry */

    HIDE_SPRITES;
    init_bkg(0);
    draw_menulogo();
    for (i = 0; i < n; i++) print_big(6, 6 + i * 3, items[i]);
    BGP_REG = 0xE4;

    while (1) {
        uint8_t keys = joypad();
        uint8_t pressed = keys & ~prev;
        prev = keys;
        for (i = 0; i < n; i++) {           /* tall selector aligned with the text */
            set_bkg_tile_xy(4, 6 + i * 3, i == sel ? ARROW_T : 0);
            set_bkg_tile_xy(4, 7 + i * 3, i == sel ? ARROW_B : 0);
        }
        if ((pressed & J_UP) && sel > 0)            { sel--; blip(1750); }
        else if ((pressed & J_DOWN) && sel < n - 1) { sel++; blip(1750); }
        else if (pressed & (J_START | J_A))         { blip(1923); return sel; }
        else if (allow_back && (pressed & J_B))     { blip(1500); return 255; }
        vsync(); music_update();
    }
}

void hiscores_screen(void) {
    uint8_t prev = joypad(), i, row;
    init_bkg(0);
    print_big(5, 0, "HIGHSCORES");
    for (i = 0; i < HS_COUNT; i++) {
        row = 3 + i * 2;                                     /* big rows: 3,5,7,9,11 */
        set_bkg_tile_xy(3, row,     big_dig_t[i + 1]);       /* rank 1..5 */
        set_bkg_tile_xy(3, row + 1, big_dig_b[i + 1]);
        big_num5(6, row, hi[i]);
    }
    print_big((20 - 11) / 2, 14, "PRESS START");
    BGP_REG = 0xE4;
    while (1) {
        uint8_t keys = joypad();
        uint8_t pressed = keys & ~prev;
        prev = keys;
        if (pressed & (J_START | J_A | J_B)) { blip(1923); return; }
        vsync(); music_update();
    }
}

/* rules + controls reference, opened from the main menu */
void howto_screen(void) {
    uint8_t prev = joypad();
    HIDE_SPRITES;
    init_bkg(0);
    print_big(4, 0, "HOW TO PLAY");
    /* the puzzle, in three lines */
    print_big(2, 2, "LINE FROM 1 TO 9");
    print_big(2, 4, "FILL EVERY CELL");
    print_big(2, 6, "DONT CROSS WALLS");
    /* controls: action (col 2) + key (col 9) */
    print_big(2, 8,  "MOVE");   print_big(9, 8,  "PAD");
    print_big(2, 10, "DASH");   print_big(9, 10, "A PAD");
    print_big(2, 12, "UNDO");   print_big(9, 12, "B");
    print_big(2, 14, "HINT");   print_big(9, 14, "HOLD START");
    print_big((20 - 11) / 2, 16, "PRESS START");
    BGP_REG = 0xE4;
    while (1) {
        uint8_t keys = joypad();
        uint8_t pressed = keys & ~prev;
        prev = keys;
        if (pressed & (J_START | J_A | J_B)) { blip(1923); return; }
        vsync(); music_update();
    }
}

/* brief flash + low tone when a life is lost (no prompt) */
void lose_life_feedback(void) {
    uint8_t i;
    blip(1100);
    for (i = 0; i < 36; i++) {
        BGP_REG = (i & 8) ? 0x1B : 0xE4;
        vsync(); music_update();
    }
    BGP_REG = 0xE4;
}

void gameover_screen(uint16_t score) {
    uint8_t prev = joypad();
    HIDE_SPRITES;
    init_bkg(0);
    print_big((20 - 9) / 2, 2, "GAME OVER");
    print_big(2, 6, "SCORE");  big_num5(9, 6, score);
    print_big(2, 9, "BEST");   big_num5(9, 9, hi[0]);
    print_big((20 - 11) / 2, 13, "PRESS START");
    BGP_REG = 0xE4;
    while (1) {
        uint8_t keys = joypad();
        uint8_t pressed = keys & ~prev;
        prev = keys;
        if (pressed & (J_START | J_A)) { blip(1923); return; }
        vsync(); music_update();
    }
}

/* arrow direction (0=up 1=down 2=left 3=right) from cell (fr,fc) to a neighbour */
uint8_t arrow_dir(uint8_t fr, uint8_t fc, uint8_t tr, uint8_t tc) {
    if (tr < fr) return 0;
    if (tr > fr) return 1;
    if (tc < fc) return 2;
    return 3;
}

/* draw one full-cell 16x16 arrow (temporary overlay; redraw_board restores it) */
void draw_arrow(uint8_t r, uint8_t c, uint8_t d) {
    uint8_t x = CTILE(c), y = RTILE(r), b = d * 4;
    set_bkg_tile_xy(x,     y,     hint_arrow[b + 0]);
    set_bkg_tile_xy(x + 1, y,     hint_arrow[b + 1]);
    set_bkg_tile_xy(x,     y + 1, hint_arrow[b + 2]);
    set_bkg_tile_xy(x + 1, y + 1, hint_arrow[b + 3]);
}

/* Unified hint: compare the player's path against THE unique solution.
 *  - still on the solution  -> one forward arrow at the head = next move.
 *  - diverged earlier        -> back-arrows along the wrong tail pointing to the
 *    last-correct cell, then a forward arrow there showing the right direction. */
void draw_hint(void) {
    uint8_t d = 1, j, lc;                 /* first index where player != solution */
    while (d < path_len &&
           (uint8_t)(path_r[d] * GRID + path_c[d]) == sol_cell[d]) d++;

    if (d >= path_len) {                  /* on track: head is the last-correct cell */
        lc = path_len - 1;
    } else {                              /* diverged at d: undo the wrong tail first */
        lc = d - 1;
        for (j = path_len - 1; j > lc; j--)
            draw_arrow(path_r[j], path_c[j],
                       arrow_dir(path_r[j], path_c[j], path_r[j - 1], path_c[j - 1]));
    }
    /* forward arrow at the last-correct cell -> the correct next solution cell */
    if (lc + 1 < sol_len) {
        uint8_t nr = sol_cell[lc + 1] / GRID, nc = sol_cell[lc + 1] % GRID;
        draw_arrow(path_r[lc], path_c[lc], arrow_dir(path_r[lc], path_c[lc], nr, nc));
    }
}

void redraw_board(void) {                             /* restore the player's own trail */
    uint8_t r, c;
    for (r = 0; r < GRID; r++)
        for (c = 0; c < GRID; c++)
            draw_cell(r, c);
}

void advance_level(void) {
    cur_level = (cur_level + 1) % N_LEVELS;
    load_level(cur_level);                           /* load_level picks the track */
}

/* Play sequential levels from `start`.  `single` = replay one level then return
 * (Adventure Replay); otherwise advance level-to-level until SELECT / game over.
 * The `challenge` global selects Challenge rules vs relaxed Adventure. */
void run_game(uint16_t start, uint8_t single) {
    uint8_t prev = joypad();
    uint8_t hinting = 0;

    game_over = 0;
    if (challenge) {
        bt_left = CHALLENGE_START_BT; run_total = 0;
        lives = LIVES_START; next_life = EXTRA_LIFE_EVERY;
    }
    cur_level = start;

    init_bkg(0);                 /* clear menu remnants outside the grid margins */
    SHOW_SPRITES;
    load_level(cur_level);

    while (1) {
        uint8_t keys = joypad();
        uint8_t pressed = keys & ~prev;
        prev = keys;

        if (!won && (keys & J_START)) {              /* hold START = arrow hint */
            if (!hinting) {
                hinting = 1; hinted = 1; blip(1900); draw_hint();
                if (!challenge) draw_advstars();     /* a hint drops the rating to 1 */
            }
            vsync(); music_update();
            continue;
        }
        if (hinting) { hinting = 0; redraw_board(); vsync(); music_update(); continue; }

        if (pressed & J_SELECT) break;               /* quit to menu */

        if (won) {
            if (pressed & J_A) {                     /* A = next / done */
                if (single) break;                   /* Replay: back to caller */
                advance_level();
            }
        } else {
            uint8_t fast = keys & J_A;               /* hold A to dash */
            if (pressed & J_UP)    { if (fast) dash(-1, 0); else try_move(-1, 0); }
            if (pressed & J_DOWN)  { if (fast) dash(1, 0);  else try_move(1, 0); }
            if (pressed & J_LEFT)  { if (fast) dash(0, -1); else try_move(0, -1); }
            if (pressed & J_RIGHT) { if (fast) dash(0, 1);  else try_move(0, 1); }
            if (pressed & J_B)     undo();           /* dedicated undo */
            if (++fcount >= 60) {                    /* ~60 fps -> 1 second */
                fcount = 0;
                if (seconds < 599) seconds++;
                draw_time();
            }
            if (is_stuck()) {                        /* Challenge: stuck -> lose a life */
                if (lives > 0) lives--;
                draw_lives();
                lose_life_feedback();
                if (lives == 0) {
                    hs_insert(run_total);
                    hs_save();
                    gameover_screen(run_total);
                    break;
                }
                load_level(cur_level);               /* retry this board (floor refills) */
                SHOW_SPRITES;
                prev = joypad();
            }
        }
        vsync(); music_update();
    }
    HIDE_SPRITES;
}

/* Adventure > Replay: pick any already-solved level and play it again. */
#define REPLAY_VIS 7                          /* list rows shown at once */
#define REPLAY_Y0  2                          /* first list tile-row      */

/* one list row: [arrow] LVL nnn  ***  at tile-row y (spans y..y+1) */
void replay_row(uint16_t lv, uint16_t maxlvl, uint8_t y, uint8_t sel_lv) {
    uint8_t c, s, st;
    for (c = 1; c < 14; c++) { set_bkg_tile_xy(c, y, 0); set_bkg_tile_xy(c, y + 1, 0); }
    if (lv >= maxlvl) return;                 /* empty row */
    if (lv == sel_lv) { set_bkg_tile_xy(2, y, ARROW_T); set_bkg_tile_xy(2, y + 1, ARROW_B); }
    big_num3(4, y, lv + 1);                    /* cols 4..6 */
    st = prog_get(lv);
    for (s = 0; s < 3; s++) {                   /* stars cols 9..11, centred on the pair */
        uint8_t full = s < st;
        set_bkg_tile_xy(9 + s, y,     full ? STAR_FT : STAR_ET);
        set_bkg_tile_xy(9 + s, y + 1, full ? STAR_FB : STAR_EB);
    }
}

/* Adventure > Replay: scrollable list of solved levels with their best stars. */
void replay_picker(void) {
    uint16_t maxlvl = first_unsolved();      /* solved levels are 0..maxlvl-1 */
    uint16_t sel = 0, top = 0;
    uint8_t prev, i, redraw = 1;

    HIDE_SPRITES;
    init_bkg(0);
    if (maxlvl == 0) {                       /* nothing solved yet */
        print_big((20 - 9) / 2, 6, "NO LEVELS");
        print_big((20 - 6) / 2, 8, "SOLVED");
        print_big((20 - 11) / 2, 12, "PRESS START");
        BGP_REG = 0xE4;
        prev = joypad();
        while (1) {
            uint8_t k = joypad(), p = k & ~prev; prev = k;
            if (p & (J_START | J_A | J_B)) { blip(1500); return; }
            vsync(); music_update();
        }
    }
    print_big((20 - 6) / 2, 0, "REPLAY");
    print_big(3, 16, "A PLAY  B BACK");
    BGP_REG = 0xE4;
    prev = joypad();
    while (1) {
        uint8_t k = joypad(), p = k & ~prev; prev = k;
        if      ((p & J_DOWN)  && sel + 1 < maxlvl) { sel++; redraw = 1; blip(1750); }
        else if ((p & J_UP)    && sel > 0)          { sel--; redraw = 1; blip(1750); }
        else if  (p & J_RIGHT) { sel = (sel + REPLAY_VIS < maxlvl) ? sel + REPLAY_VIS : maxlvl - 1; redraw = 1; blip(1750); }
        else if  (p & J_LEFT)  { sel = (sel >= REPLAY_VIS) ? sel - REPLAY_VIS : 0; redraw = 1; blip(1750); }
        else if  (p & J_B)     { blip(1500); return; }
        else if  (p & (J_START | J_A)) {
            blip(1923);
            challenge = 0;
            run_game(sel, 1);                /* replay this one level, then return */
            maxlvl = first_unsolved();        /* may have grown if you cleared ahead */
            HIDE_SPRITES; init_bkg(0);
            BGP_REG = 0xE4;                   /* undo the win-fanfare invert */
            print_big((20 - 6) / 2, 0, "REPLAY");
            print_big(3, 16, "A PLAY  B BACK");
            prev = joypad(); redraw = 1;
        }
        if (redraw) {
            if (sel < top) top = sel;                       /* keep sel on screen */
            else if (sel >= top + REPLAY_VIS) top = sel - REPLAY_VIS + 1;
            for (i = 0; i < REPLAY_VIS; i++)
                replay_row(top + i, maxlvl, REPLAY_Y0 + i * 2, sel);
            redraw = 0;
        }
        vsync(); music_update();
    }
}

/* Adventure submenu: CONTINUE (resume at first unsolved) or REPLAY. */
void adventure_menu(void) {
    static const char *const AM[2] = { "CONTINUE", "REPLAY" };
    uint8_t sel = 0, prev = joypad(), i, refresh = 1;

    while (1) {
        if (refresh) {
            HIDE_SPRITES; init_bkg(0);
            draw_menulogo();
            for (i = 0; i < 2; i++) print_big(6, 6 + i * 3, AM[i]);
            BGP_REG = 0xE4;
            prev = joypad(); refresh = 0;
        }
        {
            uint8_t keys = joypad(), pressed = keys & ~prev; prev = keys;
            for (i = 0; i < 2; i++) {
                set_bkg_tile_xy(4, 6 + i * 3, i == sel ? ARROW_T : 0);
                set_bkg_tile_xy(4, 7 + i * 3, i == sel ? ARROW_B : 0);
            }
            if      ((pressed & J_UP) && sel > 0)     { sel--; blip(1750); }
            else if ((pressed & J_DOWN) && sel < 1)   { sel++; blip(1750); }
            else if  (pressed & J_B)                  { blip(1500); return; }
            else if  (pressed & (J_START | J_A)) {
                blip(1923);
                if (sel == 0) {                       /* CONTINUE */
                    uint16_t st = first_unsolved();
                    if (st >= N_LEVELS) st = N_LEVELS - 1;   /* all solved: replay last */
                    challenge = 0;
                    run_game(st, 0);
                } else {                              /* REPLAY */
                    replay_picker();
                }
                refresh = 1;
            }
        }
        vsync(); music_update();
    }
}

void main(void) {
    uint8_t n;

    set_bkg_data(0, N_BG_TILES, bg_tiles);

    /* sprite tiles (loaded once): slot 0 cursor, 1..36 the nine number discs */
    set_sprite_data(0, 1, cursor_tile);
    set_sprite_data(1, N_DISC_TILES, disc_tiles);
    for (n = 1; n <= 9; n++) {
        uint8_t oam = NUM_OAM(n), ts = 1 + (n - 1) * 4;
        set_sprite_tile(oam + 0, ts + 0);
        set_sprite_tile(oam + 1, ts + 1);
        set_sprite_tile(oam + 2, ts + 2);
        set_sprite_tile(oam + 3, ts + 3);
    }
    for (n = 0; n < 4; n++) set_sprite_tile(SPR_CUR0 + n, 0);
    set_sprite_prop(SPR_CUR0 + 1, S_FLIPX);
    set_sprite_prop(SPR_CUR0 + 2, S_FLIPY);
    set_sprite_prop(SPR_CUR0 + 3, S_FLIPX | S_FLIPY);

    /* object palette: sprite index 1 -> WHITE, 2 -> grey, 3 -> black, so the
       number discs get a solid white fill (index 1) with black ring/digit. */
    OBP0_REG = 0xE0;

    init_bkg(0);
    SHOW_BKG;
    DISPLAY_ON;
    HIDE_SPRITES;

    /* start the menu music (channels 1-3); SFX use the noise channel (4).
       Each level then picks its own fixed track via load_level/song_for_level. */
    cur_song = SONG_START;
    play_song(cur_song);

    hs_load();
    prog_load();
    title_screen();

    {
        static const char *const MAIN_MENU[4]  =
            { "ADVENTURE", "CHALLENGE", "HOW TO PLAY", "HIGHSCORES" };
        while (1) {
            uint8_t sel = choose(MAIN_MENU, 4, 0);      /* top menu: no back */
            if      (sel == 0) { adventure_menu(); }    /* relaxed, saves progress */
            else if (sel == 1) { challenge = 1; run_game(0, 0); }  /* score run 1->500 */
            else if (sel == 2) { howto_screen(); }
            else               { hiscores_screen(); }
        }
    }
}
