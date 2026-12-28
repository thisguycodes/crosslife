// Magic: The Gathering life counter for 2 to 4 players, for touch readers.
// The top row of panels is turned 180 degrees to face the players across the table.
#include "dessen.h"

#define MAX_PLAYERS 4
#define MIN_LIFE (-99)
#define MAX_LIFE 999
#define ROWS 5 // setup rows: Resume, 2, 3 and 4 Players, Starting Life

typedef struct {
  int x, y, w, h, flipped;
} panel_t;

static int life[MAX_PLAYERS], players;
static int start_life = 40;
static int unsaved;
static int screen_w, screen_h;

// ---- Saved game: {"start":40,"life":[40,37]} ----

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

static void save(void) {
  char path[128], buf[64], *p = buf;
  p = put_num(put_str(p, "{\"start\":"), start_life);
  p = put_str(p, ",\"life\":[");
  for (int i = 0; i < players; i++) {
    if (i) *p++ = ',';
    p = put_num(p, life[i]);
  }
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

// Reads the saved game. A missing or damaged file leaves no game (players 0).
static void load(int with_start) {
  char path[128], buf[129];
  int saved_start = 0, count = 0, values[MAX_PLAYERS];
  players = 0;
  int n = dsn_config_path("life.json", path, sizeof path);
  if (n < 0 || (n = dsn_fs_read(path, n, buf, sizeof buf - 1)) < 0) return;
  buf[n] = 0;

  const char *p = read_num(expect(expect(expect(buf, "{"), "\"start\""), ":"), &saved_start);
  p = expect(expect(expect(expect(p, ","), "\"life\""), ":"), "[");
  while (p && count < MAX_PLAYERS) {
    p = read_num(p, &values[count]);
    if (!p || values[count] < MIN_LIFE) return;
    count++;
    const char *next = expect(p, ",");
    if (!next) break;
    p = next;
  }
  p = expect(expect(p, "]"), "}");
  if (!p || *p || count < 2 || (saved_start != 20 && saved_start != 40)) return;

  for (int i = 0; i < count; i++) life[i] = values[i];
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
  dsn_text_box(0, 24, screen_w, lh, "Life Counter", 12, DSN_FONT_TITLE, DSN_ALIGN_CENTER, 1, DSN_TEXT_BOLD);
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

// Height of the -10 / +10 strip on the player's near edge.
static int strip_height(const panel_t *p) { return p->h / 4; }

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

static void draw_centered(const panel_t *p, const char *s, int len, int cx, int cy, int w, int h) {
  int gap = w / 4, x = cx - (len * (w + gap) - gap) / 2;
  for (int i = 0; i < len; i++) draw_char(p, s[i], x + i * (w + gap), cy - h / 2, w, h);
}

static void draw_panel(int i) {
  panel_t p = panel(i);
  int strip = strip_height(&p), main_h = p.h - strip;
  char buf[8];
  int len = (int)(put_num(buf, life[i]) - buf);
  // Three characters and their gaps fit the width, above the - and + marks.
  int marks_y = main_h - 36, w = (p.w - 32) * 2 / 7, tallest = (marks_y - 12) * 3 / 4;
  if (2 * w > tallest) w = tallest / 2;
  draw_centered(&p, buf, len, p.w / 2, (marks_y - 12) / 2, w, 2 * w);
  draw_centered(&p, "-", 1, p.w / 4, marks_y, 32, 64);
  draw_centered(&p, "+", 1, p.w * 3 / 4, marks_y, 32, 64);
  fill(&p, 0, main_h, p.w, 2);
  fill(&p, p.w / 2 - 1, main_h, 2, strip);
  draw_centered(&p, "-10", 3, p.w / 4, main_h + strip / 2, 20, 40);
  draw_centered(&p, "+10", 3, p.w * 3 / 4, main_h + strip / 2, 20, 40);
  if (p.x) dsn_fill(p.x - 2, p.y, 4, p.h, DSN_BLACK);
}

static void draw_game(void) {
  dsn_clear();
  for (int i = 0; i < players; i++) draw_panel(i);
  dsn_fill(0, screen_h / 2 - 2, screen_w, 4, DSN_BLACK);
  if (unsaved) {
    int lh = dsn_line_height(DSN_FONT_BODY), y = (screen_h - lh) / 2;
    dsn_fill(screen_w / 4, y, screen_w / 2, lh, DSN_WHITE);
    dsn_text_box(screen_w / 4, y, screen_w / 2, lh, "Not saved to SD", 15, DSN_FONT_BODY, DSN_ALIGN_CENTER, 1, 0);
  }
  dsn_refresh();
}

// Applies a tap; 0 when it changes nothing.
static int tap(int x, int y) {
  for (int i = 0; i < players; i++) {
    panel_t p = panel(i);
    int px = x - p.x, py = y - p.y;
    if (px < 0 || py < 0 || px >= p.w || py >= p.h) continue;
    if (p.flipped) px = p.w - 1 - px, py = p.h - 1 - py;
    int step = py >= p.h - strip_height(&p) ? 10 : 1;
    int next = life[i] + (px < p.w / 2 ? -step : step);
    if (next < MIN_LIFE) next = MIN_LIFE;
    if (next > MAX_LIFE) next = MAX_LIFE;
    if (next == life[i]) return 0;
    life[i] = next;
    return 1;
  }
  return 0;
}

static void play(void) {
  draw_game();
  for (;;) {
    int e = dsn_wait_event(), type = DSN_EV_TYPE(e);
    if (type == DSN_EV_BACK) return;
    // A slow tap arrives as a long press; it counts once, like any other.
    if (type != DSN_EV_TAP && type != DSN_EV_LONG_PRESS) continue;
    if (!tap(DSN_EV_X(e), DSN_EV_Y(e))) continue;
    draw_game();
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
