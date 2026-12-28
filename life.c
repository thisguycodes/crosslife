// Magic: The Gathering life counter for 2 to 4 players, for touch readers.
// The top row of panels is turned 180 degrees to face the players across the table.
#include "dessen.h"

#define MAX_PLAYERS 4
#define MIN_LIFE (-99)
#define MAX_LIFE 999
#define MAX_DAMAGE 999
#define LETHAL_DAMAGE 21 // from one commander
#define CENTER 36 // half the size of the high roll button in the middle of the screen
#define DELTA_W 88
#define ROWS 5 // setup rows: Resume, 2, 3 and 4 Players, Starting Life

typedef struct {
  int x, y, w, h, flipped;
} panel_t;

enum { SHOW_LIFE, SHOW_DAMAGE, SHOW_ROLLS };

static int life[MAX_PLAYERS], players;
static int delta[MAX_PLAYERS];               // life change since the player last dismissed it; not saved
static int damage[MAX_PLAYERS][MAX_PLAYERS]; // commander damage: [from][to]
static int rolls[MAX_PLAYERS];
static int showing, attacker; // attacker: whose commander damage SHOW_DAMAGE edits
static int start_life = 40;
static int unsaved;
static int screen_w, screen_h;

static int clamp(int n, int low, int high) { return n < low ? low : n > high ? high : n; }

// ---- Saved game: {"start":40,"life":[40,37],"damage":[[0,3],[0,0]]} ----

static char *put_str(char *p, const char *s) {
  while (*s) *p++ = *s++;
  return p;
}

static char *put_num(char *p, int n) {
  char tmp[10];
  int len = 0;
  if (n < 0) *p++ = '-', n = -n;
  do tmp[len++] = (char)('0' + n % 10);
  while (n /= 10);
  while (len) *p++ = tmp[--len];
  return p;
}

static char *put_list(char *p, const int *values) {
  *p++ = '[';
  for (int i = 0; i < players; i++) {
    if (i) *p++ = ',';
    p = put_num(p, values[i]);
  }
  *p++ = ']';
  return p;
}

static void save(void) {
  char path[128], buf[256], *p = buf;
  p = put_num(put_str(p, "{\"start\":"), start_life);
  p = put_list(put_str(p, ",\"life\":"), life);
  p = put_str(p, ",\"damage\":[");
  for (int i = 0; i < players; i++) p = put_list(i ? put_str(p, ",") : p, damage[i]);
  p = put_str(p, "]}\n");
  int n = dsn_config_path("life.json", path, sizeof path);
  unsaved = n < 0 || dsn_fs_write(path, n, buf, (int)(p - buf)) < 0;
}

static const char *skip_space(const char *p) {
  while (*p == ' ' || *p == '\t' || *p == '\r' || *p == '\n') p++;
  return p;
}

// Moves past `token` and any space around it; 0 when it is not next.
static const char *expect(const char *p, const char *token) {
  if (!p) return 0;
  p = skip_space(p);
  while (*token)
    if (*p++ != *token++) return 0;
  return skip_space(p);
}

static const char *read_num(const char *p, int *out) {
  if (!p) return 0;
  int sign = 1, n = 0, digits = 0;
  if (*p == '-') sign = -1, p++;
  for (; *p >= '0' && *p <= '9'; p++) {
    if (++digits > 3) return 0;
    n = n * 10 + *p - '0';
  }
  *out = sign * n;
  return digits ? p : 0;
}

// Reads "[1,2]" into values, at most MAX_PLAYERS of them, each at least `low`.
static const char *read_list(const char *p, int *values, int *count, int low) {
  p = expect(p, "[");
  for (*count = 0; p && *count < MAX_PLAYERS;) {
    p = read_num(p, &values[*count]);
    if (!p || values[*count] < low) return 0;
    ++*count;
    const char *next = expect(p, ",");
    if (!next) break;
    p = next;
  }
  return expect(p, "]");
}

static const char *read_key(const char *p, const char *key) { return expect(expect(expect(p, ","), key), ":"); }

static void clear_game(void) {
  players = 0;
  for (int i = 0; i < MAX_PLAYERS; i++) {
    life[i] = delta[i] = 0;
    for (int j = 0; j < MAX_PLAYERS; j++) damage[i][j] = 0;
  }
}

// Reads the rest of the file after "start" into the game: the number of
// players, or 0 when it is damaged. Files from before commander damage
// end after "life".
static int read_game(const char *p) {
  int count, n;
  p = read_list(read_key(p, "\"life\""), life, &count, MIN_LIFE);
  if (!p || count < 2) return 0;
  const char *more = read_key(p, "\"damage\"");
  if (more) {
    p = expect(more, "[");
    for (int i = 0; i < count; i++) {
      p = read_list(i ? expect(p, ",") : p, damage[i], &n, 0);
      if (!p || n != count) return 0;
    }
    p = expect(p, "]");
  }
  p = expect(p, "}");
  return p && !*p ? count : 0;
}

// Reads the saved game. A missing or damaged file leaves no game (players 0).
static void load(int with_start) {
  char path[128], buf[257];
  int saved_start = 0;
  clear_game();
  int n = dsn_config_path("life.json", path, sizeof path);
  if (n < 0 || (n = dsn_fs_read(path, n, buf, sizeof buf - 1)) < 0) return;
  buf[n] = 0;
  const char *p = read_num(expect(expect(expect(buf, "{"), "\"start\""), ":"), &saved_start);
  int count = p && (saved_start == 20 || saved_start == 40) ? read_game(p) : 0;
  if (!count) {
    clear_game();
    return;
  }
  players = count;
  if (with_start) start_life = saved_start;
}

// ---- Setup screen ----

static int row_y(int row) {
  int lh = dsn_line_height(DSN_FONT_TITLE);
  return 2 * lh + 32 + row * (2 * lh + 16);
}

static void draw_setup(void) {
  int lh = dsn_line_height(DSN_FONT_TITLE);
  dsn_clear();
  dsn_text_box(0, 24, screen_w, lh, "Crosslife", 9, DSN_FONT_TITLE, DSN_ALIGN_CENTER, 1, DSN_TEXT_BOLD);
  for (int row = 0; row < ROWS; row++) {
    char buf[48], *p = buf;
    if (row == 0) {
      if (!players) continue;
      p = put_str(p, "Resume  ");
      for (int i = 0; i < players; i++) p = put_num(i ? put_str(p, " / ") : p, life[i]);
    } else if (row == ROWS - 1) {
      p = put_num(put_str(p, "Starting Life: "), start_life);
    } else {
      p = put_str(put_num(p, row + 1), " Players");
    }
    int y = row_y(row), h = 2 * lh;
    dsn_stroke(28, y, screen_w - 56, h, DSN_BLACK, 2, 12, DSN_CORNERS_ALL);
    dsn_text_box(40, y, screen_w - 80, h, buf, (int)(p - buf), row ? DSN_FONT_TITLE : DSN_FONT_BODY, DSN_ALIGN_CENTER,
                 1, 0);
  }
  dsn_refresh();
}

// Returns when a game is ready to play, or 0 to leave the app.
static int setup(void) {
  for (;;) {
    draw_setup();
    int row = -1;
    while (row < 0) {
      int e = dsn_wait_event(), type = DSN_EV_TYPE(e);
      if (type == DSN_EV_BACK) return 0;
      if (type != DSN_EV_TAP) continue;
      int x = DSN_EV_X(e), y = DSN_EV_Y(e), h = 2 * dsn_line_height(DSN_FONT_TITLE);
      if (x < 28 || x >= screen_w - 28) continue;
      for (int i = players ? 0 : 1; i < ROWS; i++)
        if (y >= row_y(i) && y < row_y(i) + h) row = i;
    }
    if (row == ROWS - 1) {
      start_life = 60 - start_life; // 20 or 40
      continue;
    }
    if (row > 0) {
      clear_game();
      players = row + 1;
      for (int i = 0; i < players; i++) life[i] = start_life;
    }
    return 1;
  }
}

// ---- Game screen ----

static panel_t panel(int i) {
  int top = players / 2; // players in the top row: 1, 1, 2
  int flipped = i < top, across = flipped ? top : players - top, col = flipped ? i : i - top;
  int half = screen_h / 2;
  panel_t p = {col * (screen_w / across), flipped ? 0 : half, screen_w / across, flipped ? half : screen_h - half,
               flipped};
  return p;
}

// A filled rectangle in the panel as its own player sees it.
static void fill(const panel_t *p, int x, int y, int w, int h) {
  if (p->flipped) x = p->w - x - w, y = p->h - y - h;
  dsn_fill(p->x + x, p->y + y, w, h, DSN_BLACK);
}

// Seven-segment characters: the firmware's fonts are small and cannot be turned 180 degrees.
static void draw_char(const panel_t *p, char c, int x, int y, int w, int h) {
  // Bits: 1 top, 2 top right, 4 bottom right, 8 bottom, 16 bottom left, 32 top left, 64 middle.
  static const unsigned char digits[] = {63, 6, 91, 79, 102, 109, 125, 7, 127, 111};
  int t = w / 5, mid = (h - t) / 2;
  if (c == '+') fill(p, x + (w - t) / 2, y + (h - w) / 2, t, w);
  int bits = c >= '0' && c <= '9' ? digits[c - '0'] : 64;
  if (bits & 1) fill(p, x, y, w, t);
  if (bits & 2) fill(p, x + w - t, y, t, mid + t);
  if (bits & 4) fill(p, x + w - t, y + mid, t, h - mid);
  if (bits & 8) fill(p, x, y + h - t, w, t);
  if (bits & 16) fill(p, x, y + mid, t, h - mid);
  if (bits & 32) fill(p, x, y, t, mid + t);
  if (bits & 64) fill(p, x, y + mid, w, t);
}

// The display works like a segmented LCD: digits and signs have fixed places and are only on or off.
// Draws n in `cells` places of width w that end at `right`: digits fill them from the right, and the
// sign is always in the leftmost one.
static void draw_cells(const panel_t *p, int n, int cells, int show_plus, int right, int cy, int w) {
  int step = w + w / 4, y = cy - w, left = n < 0 ? -n : n;
  if (n < 0 || show_plus) draw_char(p, n < 0 ? '-' : '+', right - w - (cells - 1) * step, y, w, 2 * w);
  for (int x = right - w;; x -= step) {
    draw_char(p, (char)('0' + left % 10), x, y, w, 2 * w);
    if (!(left /= 10)) break;
  }
}

// A line in the panel as its own player sees it.
static void line(const panel_t *p, int x0, int y0, int x1, int y1, int width) {
  if (p->flipped) x0 = p->w - 1 - x0, y0 = p->h - 1 - y0, x1 = p->w - 1 - x1, y1 = p->h - 1 - y1;
  // The firmware thickens lines downwards only, which leaves a vertical one 1 px wide.
  if (x0 == x1) dsn_fill(p->x + x0 - width / 2, p->y + (y0 < y1 ? y0 : y1), width, (y0 < y1 ? y1 - y0 : y0 - y1) + 1, DSN_BLACK);
  else dsn_line(p->x + x0, p->y + y0, p->x + x1, p->y + y1, width, DSN_BLACK);
}

static void triangle(const panel_t *p, int ax, int ay, int bx, int by, int cx, int cy, int color) {
  if (p->flipped) {
    ax = p->w - 1 - ax, bx = p->w - 1 - bx, cx = p->w - 1 - cx;
    ay = p->h - 1 - ay, by = p->h - 1 - by, cy = p->h - 1 - cy;
  }
  dsn_triangle(p->x + ax, p->y + ay, p->x + bx, p->y + by, p->x + cx, p->y + cy, color);
}

// A d20 seen from the front: a hexagon, with its near face when `face` is set.
static void draw_d20(const panel_t *p, int cx, int cy, int r, int width, int face) {
  int side = r * 7 / 8, half = r / 2; // 7/8 is close to sin 60
  const int hex[6][2] = {{0, -r}, {side, -half}, {side, half}, {0, r}, {-side, half}, {-side, -half}};
  for (int i = 0; i < 6; i++) {
    const int *a = hex[i], *b = hex[(i + 1) % 6];
    line(p, cx + a[0], cy + a[1], cx + b[0], cy + b[1], width);
  }
  if (!face) return;
  int near = r * 5 / 9, base = r / 3;
  const int tri[3][2] = {{0, -near}, {near, base}, {-near, base}};
  for (int i = 0; i < 3; i++) {
    const int *a = tri[i], *b = tri[(i + 1) % 3], *corner = hex[i * 2];
    line(p, cx + a[0], cy + a[1], cx + b[0], cy + b[1], width);
    line(p, cx + a[0], cy + a[1], cx + corner[0], cy + corner[1], width);
  }
}

// The sign for going back to the life totals.
static void draw_cross(const panel_t *p, int cx, int cy) {
  int r = 20;
  line(p, cx - r, cy - r, cx + r, cy + r, 6);
  line(p, cx - r, cy + r, cx + r, cy - r, 6);
}

// A filled hexagon of the same shape as the d20.
static void fill_hexagon(const panel_t *p, int cx, int cy, int r, int color) {
  int side = r * 7 / 8, half = r / 2;
  triangle(p, cx, cy - r, cx - side, cy - half, cx + side, cy - half, color);
  triangle(p, cx - side, cy - half, cx + side, cy - half, cx - side, cy + half, color);
  triangle(p, cx + side, cy - half, cx - side, cy + half, cx + side, cy + half, color);
  triangle(p, cx, cy + r, cx - side, cy + half, cx + side, cy + half, color);
}

// The sign for commander damage.
static void draw_crown(const panel_t *p, int cx, int cy, int w) {
  int h = w / 2, x = cx - w / 2, y = cy - w * 5 / 16;
  triangle(p, x, y, x, y + h, x + w * 9 / 20, y + h, DSN_BLACK);
  triangle(p, x + w / 2, y, x + w / 5, y + h, x + w * 4 / 5, y + h, DSN_BLACK);
  triangle(p, x + w - 1, y, x + w - 1, y + h, x + w * 11 / 20, y + h, DSN_BLACK);
  fill(p, x, y + h, w, w / 8);
}

// In the player's own coordinates.
typedef struct {
  int x, y, w, h;
} box_t;

// The row on the player's near edge: the - button, the delta and the + button.
static int controls_y(const panel_t *p) { return p->h * 3 / 4; }

// The - button (side 0), the delta (1) or the + button (2). They fill the row.
static box_t control(const panel_t *p, int which) {
  int side = (p->w - DELTA_W) / 2, y = controls_y(p);
  box_t b = {which == 0 ? 0 : which == 1 ? side : side + DELTA_W, y, which == 1 ? DELTA_W : side, p->h - y};
  return b;
}

static int inside(const box_t *b, int x, int y) { return x >= b->x && x < b->x + b->w && y >= b->y && y < b->y + b->h; }

static void outline(const panel_t *p, box_t b, int margin_x, int margin_y) {
  b.x += margin_x, b.w -= 2 * margin_x, b.y += margin_y, b.h -= 2 * margin_y;
  if (p->flipped) b.x = p->w - b.x - b.w, b.y = p->h - b.y - b.h;
  dsn_stroke(p->x + b.x, p->y + b.y, b.w, b.h, DSN_BLACK, 2, 10, DSN_CORNERS_ALL);
}

static int is_dead(int player) {
  if (life[player] <= 0) return 1;
  for (int from = 0; from < players; from++)
    if (damage[from][player] >= LETHAL_DAMAGE) return 1;
  return 0;
}

static void round_fill(const panel_t *p, int x, int y, int w, int h, int color, int radius) {
  if (p->flipped) x = p->w - x - w, y = p->h - y - h;
  dsn_fill_round(p->x + x, p->y + y, w, h, color, radius, DSN_CORNERS_ALL);
}

// The sign for a dead player, from y down.
#define SKULL_W 88
#define SKULL_H 92
static void draw_skull(const panel_t *p, int cx, int y) {
  round_fill(p, cx - SKULL_W / 2, y, SKULL_W, 68, DSN_BLACK, 32);
  round_fill(p, cx - 26, y + 54, 52, SKULL_H - 54, DSN_BLACK, 8);
  round_fill(p, cx - 32, y + 26, 22, 24, DSN_WHITE, 10);
  round_fill(p, cx + 10, y + 26, 22, 24, DSN_WHITE, 10);
  round_fill(p, cx - 4, y + 50, 8, 12, DSN_WHITE, 3);
  round_fill(p, cx - 12, y + 74, 4, SKULL_H - 74, DSN_WHITE, 0);
  round_fill(p, cx + 8, y + 74, 4, SKULL_H - 74, DSN_WHITE, 0);
}

// Where a panel's three life digits and its skull go, whether or not they are on.
typedef struct {
  int digit_w, right, cy; // the digits' width, right edge and middle
  int skull_x, skull_y;   // the skull's middle and top
} places_t;

static places_t places(const panel_t *p) {
  // The skull is above the digits, clear of the button in the middle of the screen.
  int skull_y = CENTER + 10, top = skull_y + SKULL_H + 14, tallest = controls_y(p) - 10 - top;
  int w = (p->w - 32) * 2 / 7;
  if (2 * w > tallest) w = tallest / 2;
  // The tens and ones are centered where the hundreds still fit beside them, else all three are.
  int gap = w / 4, all = 3 * w + 2 * gap, right = p->w / 2 + w + gap / 2;
  if (right - all < 12) right = (p->w + all) / 2;
  places_t at = {w, right, top + w, p->w / 2, skull_y};
  return at;
}

static void draw_button(const panel_t *p, int which, char mark) {
  box_t b = control(p, which);
  outline(p, b, 8, 8);
  draw_char(p, mark, b.x + b.w / 2 - 16, b.y + b.h / 2 - 32, 32, 64);
}

static void draw_delta(const panel_t *p, int n) {
  box_t b = control(p, 1);
  outline(p, b, 0, 22);
  draw_cells(p, n, 4, n > 0, p->w / 2 + 32, b.y + b.h / 2, 14); // a sign and three digits
}

// Players who tie for the highest roll all win.
static int won_roll(int player) {
  for (int i = 0; i < players; i++)
    if (rolls[i] > rolls[player]) return 0;
  return 1;
}

static void draw_panel(int i) {
  panel_t p = panel(i);
  if (p.x) dsn_fill(p.x - 2, p.y, 4, p.h, DSN_BLACK);
  if (showing == SHOW_ROLLS) {
    if (won_roll(i)) { // a thick frame around the die
      fill_hexagon(&p, p.w / 2, p.h / 2, 122, DSN_BLACK);
      fill_hexagon(&p, p.w / 2, p.h / 2, 98, DSN_WHITE);
    }
    draw_d20(&p, p.w / 2, p.h / 2, 100, 4, 0);
    draw_cells(&p, rolls[i], 2, 0, p.w / 2 + 45, p.h / 2, 40);
    return;
  }
  if (showing == SHOW_DAMAGE && i == attacker) {
    draw_cross(&p, p.w / 2, p.h / 2); // the attacker's own panel is a way out
    return;
  }

  places_t at = places(&p);
  if (is_dead(i)) draw_skull(&p, at.skull_x, at.skull_y);
  draw_cells(&p, showing == SHOW_DAMAGE ? damage[attacker][i] : life[i], 3, 0, at.right, at.cy, at.digit_w);
  draw_button(&p, 0, '-');
  draw_button(&p, 2, '+');
  if (showing == SHOW_DAMAGE) draw_crown(&p, p.w / 2, (controls_y(&p) + p.h) / 2, 48);
  else if (delta[i]) draw_delta(&p, delta[i]);
}

static void draw_game(void) {
  dsn_clear();
  for (int i = 0; i < players; i++) draw_panel(i);
  int cx = screen_w / 2, cy = screen_h / 2;
  dsn_fill(0, cy - 2, screen_w, 4, DSN_BLACK);
  // The middle always holds one sign, so the dividing lines never change. The d20 rolls; the others go back.
  panel_t screen = {0, 0, screen_w, screen_h, 0};
  dsn_fill(cx - CENTER, cy - CENTER, 2 * CENTER, 2 * CENTER, DSN_WHITE);
  if (showing == SHOW_LIFE) draw_d20(&screen, cx, cy, CENTER - 2, 2, 1);
  else if (showing == SHOW_ROLLS) draw_cross(&screen, cx, cy);
  else {
    screen.flipped = panel(attacker).flipped; // the crown faces its commander's player
    draw_crown(&screen, cx, cy, 56);
  }
  if (unsaved) {
    int lh = dsn_line_height(DSN_FONT_BODY), w = cx - CENTER - 8;
    dsn_fill(0, cy - lh / 2, w, lh, DSN_WHITE);
    dsn_text_box(0, cy - lh / 2, w, lh, "Not saved", 9, DSN_FONT_BODY, DSN_ALIGN_CENTER, 1, 0);
  }
  dsn_refresh();
}

static int change_life(int i, int step) {
  int next = clamp(life[i] + step, MIN_LIFE, MAX_LIFE), change = next - life[i];
  life[i] = next;
  delta[i] = clamp(delta[i] + change, -999, 999);
  return change != 0;
}

// Commander damage is also lost life, so both move together or not at all.
static int change_damage(int to, int step) {
  int *total = &damage[attacker][to];
  int change = clamp(*total + step, 0, MAX_DAMAGE) - *total;
  change = life[to] - clamp(life[to] - change, MIN_LIFE, MAX_LIFE);
  *total += change;
  return change_life(to, -change);
}

enum { IGNORED, REDRAW, REDRAW_AND_SAVE };

static int press(int x, int y, int is_long) {
  if (showing == SHOW_ROLLS) {
    showing = SHOW_LIFE;
    return REDRAW;
  }
  int dx = x - screen_w / 2, dy = y - screen_h / 2;
  if (dx >= -CENTER && dx < CENTER && dy >= -CENTER && dy < CENTER) {
    if (showing == SHOW_DAMAGE) {
      showing = SHOW_LIFE;
      return REDRAW;
    }
    for (int i = 0; i < players; i++) rolls[i] = (int)(dsn_random() % 20) + 1;
    showing = SHOW_ROLLS;
    return REDRAW;
  }
  for (int i = 0; i < players; i++) {
    panel_t p = panel(i);
    int px = x - p.x, py = y - p.y;
    if (px < 0 || py < 0 || px >= p.w || py >= p.h) continue;
    if (p.flipped) px = p.w - 1 - px, py = p.h - 1 - py;
    box_t minus = control(&p, 0), middle = control(&p, 1), plus = control(&p, 2);
    int step = inside(&plus, px, py) - inside(&minus, px, py);
    if (is_long) step *= 10;

    if (showing == SHOW_DAMAGE) {
      if (i != attacker) return step && change_damage(i, step) ? REDRAW_AND_SAVE : IGNORED;
      showing = SHOW_LIFE;
      return REDRAW;
    }
    if (step) return change_life(i, step) ? REDRAW_AND_SAVE : IGNORED;
    if (delta[i] && inside(&middle, px, py)) {
      delta[i] = 0;
      return REDRAW;
    }
    if (!is_long || py >= controls_y(&p)) return IGNORED;
    attacker = i;
    showing = SHOW_DAMAGE;
    return REDRAW;
  }
  return IGNORED;
}

static void play(void) {
  showing = SHOW_LIFE;
  draw_game();
  for (;;) {
    int e = dsn_wait_event(), type = DSN_EV_TYPE(e), result = IGNORED;
    if (type == DSN_EV_BACK) {
      if (showing == SHOW_LIFE) return;
      showing = SHOW_LIFE;
      result = REDRAW;
    } else if (type == DSN_EV_TAP || type == DSN_EV_LONG_PRESS) {
      result = press(DSN_EV_X(e), DSN_EV_Y(e), type == DSN_EV_LONG_PRESS);
    }
    if (result == IGNORED) continue;
    draw_game();
    if (result != REDRAW_AND_SAVE) continue;
    // Saved on every change: an app is not told about sleep and has no timer.
    int was_unsaved = unsaved;
    save();
    if (unsaved != was_unsaved) draw_game();
  }
}

int main(void) {
  screen_w = dsn_screen_width();
  screen_h = dsn_screen_height();
  load(1);
  while (setup()) {
    play();
    // A new game nobody touched leaves the saved one in place. After a failed
    // save the totals in memory are the only copy, so they stay.
    if (!unsaved) load(0);
  }
  return 0;
}
