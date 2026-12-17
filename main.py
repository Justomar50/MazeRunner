import math
import os
import random
import sys
from collections import deque

import pygame

import config
import monster_ai

# ---------------- INITIALIZATION ----------------
try:
    pygame.mixer.pre_init(44100, -16, 2, 512)
except pygame.error:
    pass

pygame.init()
pygame.key.set_repeat(240, 45)

info = pygame.display.Info()
SCREEN_WIDTH = max(800, info.current_w)
SCREEN_HEIGHT = max(600, info.current_h)
screen = pygame.display.set_mode((SCREEN_WIDTH, SCREEN_HEIGHT), pygame.NOFRAME)
pygame.display.set_caption("Maze Runner")
clock = pygame.time.Clock()
FPS = 60
HUD_HEIGHT = 56

# ---------------- PIXEL DUNGEON PALETTE ----------------
BG_DARK = (18, 13, 24)
BRICK = (122, 59, 46)
BRICK_DARK = (90, 42, 32)
BRICK_LIGHT = (156, 84, 64)
MOSS = (74, 120, 52)
MOSS_DARK = (50, 86, 38)
STONE_A = (61, 58, 75)
STONE_B = (70, 66, 88)
STONE_EDGE = (44, 41, 56)
STONE_CRACK = (32, 29, 42)
PEBBLE = (120, 116, 130)

GOLD = (244, 196, 48)
GOLD_LIGHT = (255, 243, 160)
GOLD_DARK = (176, 128, 24)
BLOOD_RED = (214, 58, 58)
SLIME_GREEN = (90, 209, 90)
SLIME_DARK = (46, 139, 46)
ICE_BLUE = (130, 205, 255)
ICE_DARK = (40, 100, 170)
HEALTH_GREEN = (96, 200, 96)

PANEL_BG = (38, 29, 42)
PANEL_BORDER = (104, 78, 64)
TEXT_MAIN = (240, 232, 214)
TEXT_MUTED = (165, 150, 140)
FOG_COLOR = (10, 6, 16)

DIFF_COLORS = {"Easy": HEALTH_GREEN, "Medium": GOLD, "Hard": BLOOD_RED, "Custom": TEXT_MUTED}


def shade(color, amount):
    return tuple(max(0, min(255, c + amount)) for c in color)


# ---------------- PIXEL FONT (rendered small, scaled up without smoothing) ----------------
_font_cache = {}
_text_cache = {}


def pixel_text(text, scale=2, color=TEXT_MAIN, base=14):
    key = (text, scale, color, base)
    surf = _text_cache.get(key)
    if surf is None:
        font = _font_cache.get(base)
        if font is None:
            font = pygame.font.Font(None, base)
            _font_cache[base] = font
        raw = font.render(text, False, color)
        surf = pygame.transform.scale(raw, (raw.get_width() * scale, raw.get_height() * scale))
        if len(_text_cache) > 800:
            _text_cache.clear()
        _text_cache[key] = surf
    return surf


def blit_text(surface, text, pos, scale=2, color=TEXT_MAIN, center=False, shadow=True, base=14):
    surf = pixel_text(text, scale, color, base)
    x, y = pos
    if center:
        x -= surf.get_width() // 2
    if shadow:
        surface.blit(pixel_text(text, scale, (0, 0, 0), base), (x + scale, y + scale))
    surface.blit(surf, (x, y))
    return surf.get_width(), surf.get_height()


def draw_pixel_panel(surface, rect, fill=PANEL_BG, border=PANEL_BORDER, px=3):
    rect = pygame.Rect(rect)
    pygame.draw.rect(surface, (0, 0, 0), rect)
    inner = rect.inflate(-px * 2, -px * 2)
    pygame.draw.rect(surface, border, inner)
    core = inner.inflate(-px * 2, -px * 2)
    pygame.draw.rect(surface, fill, core)
    pygame.draw.rect(surface, shade(fill, 18), (core.x, core.y, core.w, px))
    pygame.draw.rect(surface, shade(fill, -14), (core.x, core.bottom - px, core.w, px))
    return core


# ---------------- AUDIO ----------------
is_muted = False
previous_volume = 0.5
music_loaded = False
base_dir = os.path.dirname(os.path.abspath(__file__))
music_path = os.path.join(base_dir, "Tranquil.mp3")
if pygame.mixer.get_init() and os.path.exists(music_path):
    try:
        pygame.mixer.music.load(music_path)
        pygame.mixer.music.set_volume(previous_volume)
        pygame.mixer.music.play(-1)
        music_loaded = True
    except pygame.error:
        music_loaded = False


def toggle_mute():
    global is_muted, previous_volume
    if not is_muted:
        if music_loaded and pygame.mixer.get_init():
            previous_volume = pygame.mixer.music.get_volume()
            pygame.mixer.music.set_volume(0)
        is_muted = True
    else:
        if music_loaded and pygame.mixer.get_init():
            pygame.mixer.music.set_volume(previous_volume)
        is_muted = False


# ---------------- SETTINGS MANAGEMENT ----------------
SETTINGS_SCHEMA = [
    ("Rows", "ROWS", 5, 150, "Number of rows in the generated maze"),
    ("Cols", "COLS", 5, 150, "Number of columns in the generated maze"),
    ("Tile Size", "TILE_SIZE", 20, 120, "Pixel size of each maze cell"),
    ("Player Vision", "PLAYER_VISION", 1, 40, "Torch light radius around the Knight"),
    ("Monster Vision", "MONSTER_VISION", 0, 20, "Light radius around the Slime (0 = hidden in darkness)"),
    ("Player Speed", "PLAYER_SPEED", 20, 200, "Knight movement speed (higher = faster)"),
    ("Monster Speed", "MONSTER_SPEED", 15, 200, "A* Slime movement speed (higher = faster)"),
]

# ---------------- DIFFICULTY LEVELS ----------------
DIFFICULTY_LEVELS = ["Easy", "Medium", "Hard"]
DIFFICULTY_PRESETS = {
    "Easy":   {"Rows": 25, "Cols": 35, "Player Vision": 8, "Monster Vision": 2, "Player Speed": 90, "Monster Speed": 45},
    "Medium": {"Rows": 41, "Cols": 51, "Player Vision": 6, "Monster Vision": 0, "Player Speed": 85, "Monster Speed": 65},
    "Hard":   {"Rows": 61, "Cols": 71, "Player Vision": 4, "Monster Vision": 0, "Player Speed": 85, "Monster Speed": 85},
}
# Head start before the Hunter begins chasing (milliseconds)
GRACE_PERIOD_MS = {"Easy": 3000, "Medium": 1500, "Hard": 0, "Custom": 1500}
DIFFICULTY_TIPS = {
    "Easy": "Small dungeon, wide torch light, slow Slime, 3s head start",
    "Medium": "Balanced dungeon size, light and Slime speed, 1.5s head start",
    "Hard": "Huge dungeon, dim torch, fast Slime, no head start",
    "Custom": "Custom values - use LEFT/RIGHT to pick a preset again",
}


def apply_difficulty_preset(settings, level):
    settings["Difficulty"] = level
    for key, val in DIFFICULTY_PRESETS[level].items():
        settings[key] = val


def load_settings_dict():
    data = {}
    for label, attr, min_v, max_v, _ in SETTINGS_SCHEMA:
        val = getattr(config, attr, min_v)
        data[label] = max(min_v, min(max_v, int(val)))
    level = str(getattr(config, "DIFFICULTY", "Medium"))
    data["Difficulty"] = level if level in DIFFICULTY_LEVELS or level == "Custom" else "Medium"
    return data


def save_settings_dict(settings):
    cfg_path = os.path.join(base_dir, "config.py")
    with open(cfg_path, "w", encoding="utf-8") as f:
        f.write(f'DIFFICULTY = "{settings["Difficulty"]}"\n')
        config.DIFFICULTY = settings["Difficulty"]
        for label, attr, _, _, _ in SETTINGS_SCHEMA:
            val = int(settings[label])
            setattr(config, attr, val)
            f.write(f"{attr} = {val}\n")


# ---------------- PIXEL ART SPRITES (8x8 grids) ----------------
KNIGHT_FRAMES = [
    ["..1111..",
     ".122221.",
     ".1233321",
     "..1331..",
     ".444444.",
     "44544544",
     "..4..4..",
     ".66..66."],
    ["..1111..",
     ".122221.",
     ".1233321",
     "..1331..",
     ".444444.",
     "44544544",
     ".4....4.",
     "66....66"],
]
KNIGHT_PALETTE = {"1": (158, 158, 158), "2": (210, 210, 214), "3": (34, 34, 34),
                  "4": (42, 95, 191), "5": GOLD, "6": (90, 59, 30)}

SLIME_FRAMES = [
    ["........",
     "..1111..",
     ".142221.",
     "12322321",
     "12222221",
     "11222211",
     ".111111.",
     "........"],
    ["........",
     "........",
     "..1111..",
     ".142221.",
     "12322321",
     "12222221",
     "11111111",
     "........"],
]
SLIME_PALETTE = {"1": SLIME_DARK, "2": SLIME_GREEN, "3": (17, 17, 17), "4": (230, 255, 230)}
SLIME_FROZEN_PALETTE = {"1": ICE_DARK, "2": ICE_BLUE, "3": (17, 17, 17), "4": (240, 250, 255)}

COIN_FRAMES = [
    ["..1111..",
     ".122221.",
     "12322221",
     "12322221",
     "12322221",
     "12222221",
     ".122221.",
     "..1111.."],
    ["...11...",
     "..1221..",
     "..1321..",
     "..1321..",
     "..1321..",
     "..1221..",
     "..1221..",
     "...11..."],
    ["...11...",
     "...11...",
     "...11...",
     "...11...",
     "...11...",
     "...11...",
     "...11...",
     "...11..."],
]
COIN_PALETTE = {"1": GOLD_DARK, "2": GOLD, "3": GOLD_LIGHT}

POTION_SPRITE = [
    "...22...",
    "...22...",
    "..1331..",
    ".134431.",
    ".144441.",
    ".144441.",
    "..1111..",
    "........",
]
POTION_PALETTE = {"1": (30, 30, 40), "2": (140, 90, 50), "3": (210, 235, 255), "4": (70, 130, 255)}

FLAME_FRAMES = [
    ["..1...",
     ".121..",
     ".1221.",
     "122321",
     "123321",
     ".1331.",
     "..55..",
     "..55.."],
    ["...1..",
     "..121.",
     ".1221.",
     "123221",
     "123321",
     ".1331.",
     "..55..",
     "..55.."],
]
FLAME_PALETTE = {"1": (200, 48, 24), "2": (244, 140, 40), "3": (255, 230, 120), "5": (90, 59, 30)}


def make_sprite(rows, palette, size):
    """Builds a tiny pixel-art surface from a text grid and scales it up with hard edges."""
    w, h = len(rows[0]), len(rows)
    raw = pygame.Surface((w, h), pygame.SRCALPHA)
    for y, row in enumerate(rows):
        for x, ch in enumerate(row):
            if ch != ".":
                raw.set_at((x, y), palette[ch])
    if isinstance(size, tuple):
        return pygame.transform.scale(raw, size)
    return pygame.transform.scale(raw, (size, size))


# ---------------- PROCEDURAL 16x16 TILE TEXTURES ----------------
def paint_brick_wall(rng, variant):
    surf = pygame.Surface((16, 16))
    surf.fill(BRICK)
    for row in range(4):
        y0 = row * 4
        for x in range(16):
            surf.set_at((x, y0), BRICK_DARK)
        offset = 0 if row % 2 == 0 else 4
        for vx in (offset, (offset + 8) % 16):
            for y in range(y0, y0 + 4):
                surf.set_at((vx, y), BRICK_DARK)
        for x in range(16):
            if tuple(surf.get_at((x, y0 + 1)))[:3] == BRICK:
                surf.set_at((x, y0 + 1), BRICK_LIGHT)
    for _ in range(12):
        x, y = rng.randrange(16), rng.randrange(16)
        if tuple(surf.get_at((x, y)))[:3] == BRICK:
            surf.set_at((x, y), shade(BRICK, rng.choice((-14, 10))))
    if variant == 1:  # mossy
        for _ in range(16):
            x = rng.randrange(16)
            y = min(15, int(abs(rng.gauss(0, 3.5))))
            surf.set_at((x, y), rng.choice((MOSS, MOSS_DARK)))
    elif variant == 2:  # cracked
        x, y = rng.randrange(4, 12), 1
        while y < 15:
            surf.set_at((x, y), STONE_CRACK)
            x = max(1, min(14, x + rng.choice((-1, 0, 1))))
            y += 1
    return surf


def paint_stone_floor(rng, variant):
    surf = pygame.Surface((16, 16))
    for y in range(16):
        for x in range(16):
            slab = ((x // 8) + (y // 8)) % 2
            surf.set_at((x, y), STONE_A if slab == 0 else STONE_B)
    for i in range(16):
        surf.set_at((i, 0), STONE_EDGE)
        surf.set_at((0, i), STONE_EDGE)
        surf.set_at((i, 8), STONE_EDGE)
        surf.set_at((8, i), STONE_EDGE)
    for _ in range(10):
        x, y = rng.randrange(1, 16), rng.randrange(1, 16)
        surf.set_at((x, y), shade(tuple(surf.get_at((x, y)))[:3], rng.choice((-10, 8))))
    if variant == 1:  # crack
        x, y = rng.randrange(2, 14), rng.randrange(2, 6)
        for _ in range(7):
            surf.set_at((x, y), STONE_CRACK)
            x = max(1, min(15, x + rng.choice((-1, 1))))
            y = min(15, y + 1)
    elif variant == 2:  # pebbles
        for _ in range(3):
            x, y = rng.randrange(2, 14), rng.randrange(2, 14)
            surf.set_at((x, y), PEBBLE)
            surf.set_at((x + 1, y), shade(PEBBLE, -25))
    return surf


def paint_stairs():
    surf = pygame.Surface((16, 16))
    surf.fill((20, 14, 24))
    for k in range(4):
        light = (196, 190, 184) if k % 2 == 0 else (146, 140, 136)
        pygame.draw.rect(surf, light, (k * 2, k * 4, 16 - k * 2, 3))
        pygame.draw.rect(surf, (70, 64, 62), (k * 2, k * 4 + 3, 16 - k * 2, 1))
    pygame.draw.rect(surf, GOLD_DARK, (0, 0, 16, 16), 1)
    return surf


def build_graphics_cache(tile_size):
    ts = tile_size
    rng = random.Random(1337)
    sprite_size = max(8, int(ts * 0.86))
    knight = [make_sprite(f, KNIGHT_PALETTE, sprite_size) for f in KNIGHT_FRAMES]
    return {
        "walls": [pygame.transform.scale(paint_brick_wall(rng, v), (ts, ts)) for v in (0, 0, 0, 1, 2)],
        "floors": [pygame.transform.scale(paint_stone_floor(rng, v), (ts, ts)) for v in (0, 0, 0, 1, 2)],
        "stairs": pygame.transform.scale(paint_stairs(), (ts, ts)),
        "knight_r": knight,
        "knight_l": [pygame.transform.flip(s, True, False) for s in knight],
        "slime": [make_sprite(f, SLIME_PALETTE, sprite_size) for f in SLIME_FRAMES],
        "slime_frozen": [make_sprite(f, SLIME_FROZEN_PALETTE, sprite_size) for f in SLIME_FRAMES],
        "coin": [make_sprite(f, COIN_PALETTE, max(6, int(ts * 0.5))) for f in COIN_FRAMES],
        "potion": make_sprite(POTION_SPRITE, POTION_PALETTE, max(8, int(ts * 0.62))),
        "sprite_size": sprite_size,
    }


# ---------------- GAME SESSION CLASS ----------------
class GameSession:
    DIRS = [(0, -1), (1, 0), (0, 1), (-1, 0)]

    def __init__(self, settings):
        self.apply_settings(settings)
        self.fog_enabled = True
        self.show_astar_path = False
        self.reset()

    def apply_settings(self, settings):
        self.rows = max(5, int(settings["Rows"]))
        self.cols = max(5, int(settings["Cols"]))
        self.tile_size = max(20, int(settings["Tile Size"]))
        self.player_vision = max(1, int(settings["Player Vision"]))
        self.monster_vision = max(0, int(settings["Monster Vision"]))
        self.base_move_delay = 6400 // max(1, int(settings["Player Speed"]))
        self.base_hunter_delay = 6400 // max(1, int(settings["Monster Speed"]))
        self.difficulty = settings.get("Difficulty", "Medium")
        self.grace_ms = GRACE_PERIOD_MS.get(self.difficulty, 1500)
        self.gfx = build_graphics_cache(self.tile_size)

    def reset(self):
        self.maze = [[1 for _ in range(self.cols)] for _ in range(self.rows)]
        self.explored = [[False for _ in range(self.cols)] for _ in range(self.rows)]
        self._generate_maze_dfs()
        self._add_loops(0.07)

        # Random texture variant per tile (purely visual)
        n_wall, n_floor = len(self.gfx["walls"]), len(self.gfx["floors"])
        self.tile_variant = [[random.randrange(max(n_wall, n_floor)) for _ in range(self.cols)] for _ in range(self.rows)]

        self.start_pos = (0, 0)
        self.exit_pos = self._find_farthest_exit_bfs()

        self.runner = [0, 0]
        self.runner_vx, self.runner_vy = 0.0, 0.0
        self.runner_facing = 1  # 1 = right, -1 = left

        self.hunter = [self.exit_pos[0], self.exit_pos[1]]
        self.hunter_vx, self.hunter_vy = float(self.hunter[0]), float(self.hunter[1])

        self.orbs = {}
        self._populate_orbs()
        self.total_orbs = len(self.orbs)
        self.collected_orbs = 0

        self.score = 0
        self.stamina = 1.0
        self.is_sprinting = False
        self.hunter_slow_until = 0

        now = pygame.time.get_ticks()
        self.start_ticks = now
        self.end_ticks = None
        self.last_runner_move = now
        self.last_hunter_move = now

        self.won = False
        self.lost = False

        self.camera_x = 0.0
        self.camera_y = 0.0
        self.mark_explored(0, 0)

        _, self.current_path, self.nodes_explored = monster_ai.compute_hunter_step(
            self.hunter, self.runner, self.maze
        )

    def _generate_maze_dfs(self):
        """Generates a random maze using Depth-First Search with anti-straight weighting."""
        visited = [[False] * self.cols for _ in range(self.rows)]
        stack = [(0, 0)]
        visited[0][0] = True
        self.maze[0][0] = 0

        last_dir = None
        straight_len = 0

        while stack:
            x, y = stack[-1]
            neighbors = []
            for dx, dy in self.DIRS:
                nx, ny = x + dx * 2, y + dy * 2
                if 0 <= nx < self.cols and 0 <= ny < self.rows and not visited[ny][nx]:
                    neighbors.append((nx, ny, dx, dy))

            if neighbors:
                choices = []
                for nx, ny, dx, dy in neighbors:
                    weight = 1 if (dx, dy) == last_dir and straight_len > 1 else 4
                    for _ in range(weight):
                        choices.append((nx, ny, dx, dy))
                nx, ny, dx, dy = random.choice(choices)

                self.maze[y + dy][x + dx] = 0
                self.maze[ny][nx] = 0
                visited[ny][nx] = True
                stack.append((nx, ny))

                if (dx, dy) == last_dir:
                    straight_len += 1
                else:
                    last_dir = (dx, dy)
                    straight_len = 1
            else:
                stack.pop()
                straight_len = 0
                last_dir = None

    def _add_loops(self, loop_chance=0.07):
        for y in range(2, self.rows - 2):
            for x in range(2, self.cols - 2):
                if self.maze[y][x] == 1 and random.random() < loop_chance:
                    open_neighbors = sum(self.maze[y + dy][x + dx] == 0 for dx, dy in self.DIRS)
                    if open_neighbors >= 2:
                        self.maze[y][x] = 0

    def _find_farthest_exit_bfs(self):
        """Uses Breadth-First Search (BFS) to find the farthest reachable tile for the exit stairs."""
        visited = [[False] * self.cols for _ in range(self.rows)]
        q = deque([(0, 0, 0)])
        visited[0][0] = True
        farthest = (0, 0, 0)

        while q:
            x, y, dist = q.popleft()
            if dist >= farthest[2]:
                farthest = (x, y, dist)
            for dx, dy in self.DIRS:
                nx, ny = x + dx, y + dy
                if 0 <= nx < self.cols and 0 <= ny < self.rows and self.maze[ny][nx] == 0 and not visited[ny][nx]:
                    visited[ny][nx] = True
                    q.append((nx, ny, dist + 1))

        return (farthest[0], farthest[1])

    def _populate_orbs(self):
        open_cells = []
        for y in range(self.rows):
            for x in range(self.cols):
                if self.maze[y][x] == 0 and (x, y) not in (self.start_pos, self.exit_pos):
                    open_cells.append((x, y))

        for idx, cell in enumerate(open_cells):
            if idx % 4 == 0:
                self.orbs[cell] = "potion" if idx % 36 == 0 else "coin"

    def mark_explored(self, cx, cy):
        r = self.player_vision + 1
        r_sq = r * r
        for y in range(max(0, cy - r), min(self.rows - 1, cy + r) + 1):
            for x in range(max(0, cx - r), min(self.cols - 1, cx + r) + 1):
                if (x - cx) ** 2 + (y - cy) ** 2 <= r_sq:
                    self.explored[y][x] = True

    def elapsed_seconds(self):
        end = self.end_ticks if self.end_ticks is not None else pygame.time.get_ticks()
        return max(0.0, (end - self.start_ticks) / 1000.0)

    def update(self, dt, now, keys):
        play_h = SCREEN_HEIGHT - HUD_HEIGHT

        if not self.won and not self.lost:
            # Sprint stamina handling
            want_sprint = keys[pygame.K_LSHIFT] or keys[pygame.K_RSHIFT]
            moving_key = (
                keys[pygame.K_w] or keys[pygame.K_UP] or
                keys[pygame.K_s] or keys[pygame.K_DOWN] or
                keys[pygame.K_a] or keys[pygame.K_LEFT] or
                keys[pygame.K_d] or keys[pygame.K_RIGHT]
            )
            if want_sprint and moving_key and self.stamina > 0.04:
                self.is_sprinting = True
                self.stamina = max(0.0, self.stamina - dt * 0.34)
            else:
                self.is_sprinting = False
                self.stamina = min(1.0, self.stamina + dt * 0.16)

            move_delay = int(self.base_move_delay * (0.62 if self.is_sprinting else 1.0))

            # Knight grid step
            if now - self.last_runner_move >= max(22, move_delay):
                dx = dy = 0
                if keys[pygame.K_w] or keys[pygame.K_UP]:
                    dy = -1
                elif keys[pygame.K_s] or keys[pygame.K_DOWN]:
                    dy = 1
                elif keys[pygame.K_a] or keys[pygame.K_LEFT]:
                    dx = -1
                elif keys[pygame.K_d] or keys[pygame.K_RIGHT]:
                    dx = 1

                if dx != 0 or dy != 0:
                    nx, ny = self.runner[0] + dx, self.runner[1] + dy
                    if 0 <= nx < self.cols and 0 <= ny < self.rows and self.maze[ny][nx] == 0:
                        self.runner[0], self.runner[1] = nx, ny
                        if dx != 0:
                            self.runner_facing = dx
                        self.last_runner_move = now
                        self.mark_explored(nx, ny)

                        item = self.orbs.pop((nx, ny), None)
                        if item == "coin":
                            self.score += 10
                            self.collected_orbs += 1
                            self.stamina = min(1.0, self.stamina + 0.12)
                        elif item == "potion":
                            self.score += 50
                            self.collected_orbs += 1
                            self.stamina = 1.0
                            self.hunter_slow_until = now + 2600

            # Slime A* step
            hunter_delay = int(self.base_hunter_delay * (1.85 if now < self.hunter_slow_until else 1.0))
            hunter_released = now - self.start_ticks >= self.grace_ms
            if hunter_released and now - self.last_hunter_move >= max(28, hunter_delay):
                (mdx, mdy), self.current_path, self.nodes_explored = monster_ai.compute_hunter_step(
                    self.hunter, self.runner, self.maze
                )
                self.hunter[0] += mdx
                self.hunter[1] += mdy
                self.last_hunter_move = now

            # Win / Loss check
            if tuple(self.runner) == self.exit_pos:
                self.won = True
                self.score += 250
                self.end_ticks = now
            elif self.hunter == self.runner:
                self.lost = True
                self.end_ticks = now

        # Smooth sub-tile interpolation
        blend = min(1.0, dt * 16.0)
        self.runner_vx += (self.runner[0] - self.runner_vx) * blend
        self.runner_vy += (self.runner[1] - self.runner_vy) * blend
        self.hunter_vx += (self.hunter[0] - self.hunter_vx) * blend
        self.hunter_vy += (self.hunter[1] - self.hunter_vy) * blend

        # Camera: center small dungeons, follow the Knight in big ones
        maze_px_w = self.cols * self.tile_size
        maze_px_h = self.rows * self.tile_size
        if maze_px_w <= SCREEN_WIDTH:
            self.camera_x = -(SCREEN_WIDTH - maze_px_w) / 2.0
        else:
            target_x = self.runner_vx * self.tile_size + self.tile_size / 2 - SCREEN_WIDTH / 2
            self.camera_x += (target_x - self.camera_x) * min(1.0, dt * 8.0)
            self.camera_x = max(0.0, min(self.camera_x, maze_px_w - SCREEN_WIDTH))

        if maze_px_h <= play_h:
            self.camera_y = -(play_h - maze_px_h) / 2.0
        else:
            target_y = self.runner_vy * self.tile_size + self.tile_size / 2 - play_h / 2
            self.camera_y += (target_y - self.camera_y) * min(1.0, dt * 8.0)
            self.camera_y = max(0.0, min(self.camera_y, maze_px_h - play_h))

    def _visible_bounds(self):
        play_h = SCREEN_HEIGHT - HUD_HEIGHT
        ts = self.tile_size
        c0 = max(0, int(self.camera_x // ts))
        c1 = min(self.cols, int((self.camera_x + SCREEN_WIDTH) // ts) + 2)
        r0 = max(0, int(self.camera_y // ts))
        r1 = min(self.rows, int((self.camera_y + play_h) // ts) + 2)
        return c0, c1, r0, r1

    def draw(self, surface, now):
        surface.fill(BG_DARK)
        ts = self.tile_size
        cam_x, cam_y = self.camera_x, self.camera_y
        y_off = HUD_HEIGHT
        c0, c1, r0, r1 = self._visible_bounds()
        gfx = self.gfx
        walls, floors = gfx["walls"], gfx["floors"]

        # 1. Brick walls & stone floor
        for y in range(r0, r1):
            sy = int(y * ts - cam_y + y_off)
            row = self.maze[y]
            var_row = self.tile_variant[y]
            for x in range(c0, c1):
                sx = int(x * ts - cam_x)
                if row[x] == 1:
                    surface.blit(walls[var_row[x] % len(walls)], (sx, sy))
                    # darker bottom edge where a wall meets the floor below (fake depth)
                    if y + 1 < self.rows and self.maze[y + 1][x] == 0:
                        pygame.draw.rect(surface, BRICK_DARK, (sx, sy + ts - max(2, ts // 10), ts, max(2, ts // 10)))
                else:
                    surface.blit(floors[var_row[x] % len(floors)], (sx, sy))

        # Start tile: wooden trapdoor outline
        if c0 <= 0 < c1 and r0 <= 0 < r1:
            sx, sy = int(-cam_x), int(-cam_y + y_off)
            pygame.draw.rect(surface, (120, 82, 44), (sx + ts // 6, sy + ts // 6, ts - ts // 3, ts - ts // 3), max(2, ts // 14))

        # 2. Optional A* path overlay (red pixel breadcrumbs)
        if self.show_astar_path and len(self.current_path) > 1:
            dot = max(3, ts // 7)
            for px, py in self.current_path[1:-1]:
                cx = int(px * ts + ts // 2 - cam_x)
                cy = int(py * ts + ts // 2 - cam_y + y_off)
                pygame.draw.rect(surface, (0, 0, 0), (cx - dot // 2 - 1, cy - dot // 2 - 1, dot + 2, dot + 2))
                pygame.draw.rect(surface, BLOOD_RED, (cx - dot // 2, cy - dot // 2, dot, dot))

        # 3. Coins & potions
        coin_frames = gfx["coin"]
        coin_seq = (0, 1, 2, 1)
        potion = gfx["potion"]
        for (ox, oy), kind in self.orbs.items():
            if not (c0 <= ox < c1 and r0 <= oy < r1):
                continue
            cx = int(ox * ts + ts // 2 - cam_x)
            cy = int(oy * ts + ts // 2 - cam_y + y_off)
            if kind == "potion":
                bob = int(math.sin(now * 0.006 + ox) * ts * 0.05)
                surface.blit(potion, (cx - potion.get_width() // 2, cy - potion.get_height() // 2 + bob))
            else:
                frame = coin_frames[coin_seq[(now // 140 + ox + oy) % 4]]
                surface.blit(frame, (cx - frame.get_width() // 2, cy - frame.get_height() // 2))

        # 4. Exit stairs with a warm flickering glow
        ex, ey = self.exit_pos
        if c0 - 1 <= ex <= c1 and r0 - 1 <= ey <= r1:
            sx = int(ex * ts - cam_x)
            sy = int(ey * ts - cam_y + y_off)
            surface.blit(gfx["stairs"], (sx, sy))
            glow = pygame.Surface((ts, ts), pygame.SRCALPHA)
            glow.fill((255, 200, 90, int(40 + 30 * math.sin(now * 0.008))))
            surface.blit(glow, (sx, sy))

        # 5. Knight (player) with 2-frame walk cycle
        sp = gfx["sprite_size"]
        walking = now - self.last_runner_move < 220
        frame_idx = (now // 140) % 2 if walking else 0
        knight = (gfx["knight_r"] if self.runner_facing >= 0 else gfx["knight_l"])[frame_idx]
        kx = int(self.runner_vx * ts + ts // 2 - cam_x) - sp // 2
        ky = int(self.runner_vy * ts + ts // 2 - cam_y + y_off) - sp // 2
        pygame.draw.ellipse(surface, (0, 0, 0), (kx + sp // 6, ky + sp - sp // 8, sp - sp // 3, sp // 6))
        surface.blit(knight, (kx, ky))

        # 6. A* Slime (monster) - turns icy blue while slowed by a potion
        if not self.won:
            frozen = now < self.hunter_slow_until
            frames = gfx["slime_frozen"] if frozen else gfx["slime"]
            slime = frames[(now // 220) % 2]
            hx = int(self.hunter_vx * ts + ts // 2 - cam_x) - sp // 2
            hy = int(self.hunter_vy * ts + ts // 2 - cam_y + y_off) - sp // 2
            surface.blit(slime, (hx, hy))

        # 7. Torch-light darkness (stepped bands for a retro look) with explored memory
        if self.fog_enabled:
            play_h = SCREEN_HEIGHT - HUD_HEIGHT
            overlay = pygame.Surface((SCREEN_WIDTH, play_h), pygame.SRCALPHA)
            overlay.fill((*FOG_COLOR, 245))

            flicker = 1.0 + 0.04 * math.sin(now * 0.012) + 0.02 * math.sin(now * 0.031)
            px = self.runner_vx * ts + ts / 2 - cam_x
            py = self.runner_vy * ts + ts / 2 - cam_y
            rad_p = self.player_vision * ts * flicker
            fade_w = 2.6 * ts

            hx = self.hunter_vx * ts + ts / 2 - cam_x
            hy = self.hunter_vy * ts + ts / 2 - cam_y
            rad_h = self.monster_vision * ts

            for y in range(r0, r1):
                tile_cy = y * ts + ts / 2 - cam_y
                exp_row = self.explored[y]
                for x in range(c0, c1):
                    tile_cx = x * ts + ts / 2 - cam_x
                    max_dark = 175 if exp_row[x] else 245

                    dist_p = math.hypot(tile_cx - px, tile_cy - py)
                    t = 0.0 if dist_p <= rad_p else min(1.0, (dist_p - rad_p) / fade_w)

                    if not self.won and rad_h > 0:
                        dist_h = math.hypot(tile_cx - hx, tile_cy - hy)
                        t_h = 0.0 if dist_h <= rad_h else min(1.0, (dist_h - rad_h) / fade_w)
                        t = min(t, t_h)

                    t = math.ceil(t * 4) / 4.0  # quantize into 4 light bands
                    alpha = int(max_dark * t)
                    if alpha < 245:
                        overlay.fill((*FOG_COLOR, alpha), (int(x * ts - cam_x), int(y * ts - cam_y), ts, ts))

            surface.blit(overlay, (0, y_off))


# ---------------- UI SCREENS ----------------
_menu_bg_cache = {}


def get_menu_background():
    bg = _menu_bg_cache.get("bg")
    if bg is None:
        bg = pygame.Surface((SCREEN_WIDTH, SCREEN_HEIGHT))
        rng = random.Random(7)
        tile = 64
        textures = [pygame.transform.scale(paint_brick_wall(rng, v), (tile, tile)) for v in (0, 0, 1, 2)]
        for y in range(0, SCREEN_HEIGHT, tile):
            for x in range(0, SCREEN_WIDTH, tile):
                bg.blit(rng.choice(textures), (x, y))
        dark = pygame.Surface((SCREEN_WIDTH, SCREEN_HEIGHT), pygame.SRCALPHA)
        dark.fill((10, 6, 16, 175))
        bg.blit(dark, (0, 0))
        _menu_bg_cache["bg"] = bg
        _menu_bg_cache["flames"] = [make_sprite(f, FLAME_PALETTE, (48, 64)) for f in FLAME_FRAMES]
        _menu_bg_cache["knight"] = [make_sprite(f, KNIGHT_PALETTE, 64) for f in KNIGHT_FRAMES]
        _menu_bg_cache["slime"] = [make_sprite(f, SLIME_PALETTE, 64) for f in SLIME_FRAMES]
    return _menu_bg_cache


def draw_dungeon_backdrop(surface, now, title_y):
    cache = get_menu_background()
    surface.blit(cache["bg"], (0, 0))

    # Wall torches either side of the title
    flame = cache["flames"][(now // 160) % 2]
    for tx in (SCREEN_WIDTH // 2 - 420, SCREEN_WIDTH // 2 + 372):
        glow = pygame.Surface((160, 160), pygame.SRCALPHA)
        a = int(50 + 15 * math.sin(now * 0.01 + tx))
        pygame.draw.circle(glow, (255, 150, 60, a), (80, 80), 80)
        pygame.draw.circle(glow, (255, 190, 90, a), (80, 80), 50)
        surface.blit(glow, (tx + 24 - 80, title_y + 10 - 80 + 32))
        surface.blit(flame, (tx, title_y + 10))

    # Little chase animation along the floor
    floor_y = SCREEN_HEIGHT - 120
    pygame.draw.rect(surface, (30, 22, 34), (0, floor_y + 64, SCREEN_WIDTH, 4))
    span = SCREEN_WIDTH + 400
    kx = int((now * 0.18) % span) - 200
    frame = (now // 140) % 2
    surface.blit(cache["knight"][frame], (kx, floor_y))
    surface.blit(cache["slime"][(now // 220) % 2], (kx - 150, floor_y))


def draw_menu_button(surface, rect, label, active):
    core = draw_pixel_panel(surface, rect, border=GOLD if active else PANEL_BORDER)
    color = GOLD if active else TEXT_MAIN
    s = pixel_text(label, 3, color)
    surface.blit(pixel_text(label, 3, (0, 0, 0)), (core.centerx - s.get_width() // 2 + 3, core.centery - s.get_height() // 2 + 3))
    surface.blit(s, (core.centerx - s.get_width() // 2, core.centery - s.get_height() // 2))
    if active:
        ax = core.x + 18
        ay = core.centery
        pygame.draw.polygon(surface, GOLD, [(ax, ay - 9), (ax + 12, ay), (ax, ay + 9)])


def draw_hud(surface, session, coin_icon):
    pygame.draw.rect(surface, PANEL_BG, (0, 0, SCREEN_WIDTH, HUD_HEIGHT))
    pygame.draw.rect(surface, PANEL_BORDER, (0, HUD_HEIGHT - 4, SCREEN_WIDTH, 4))
    pygame.draw.rect(surface, (0, 0, 0), (0, HUD_HEIGHT - 1, SCREEN_WIDTH, 1))

    x = 16
    surface.blit(coin_icon, (x, (HUD_HEIGHT - coin_icon.get_height()) // 2 - 2))
    x += coin_icon.get_width() + 8
    w, _ = blit_text(surface, f"{session.collected_orbs}/{session.total_orbs}", (x, 14), 2, GOLD)
    x += w + 28

    w, _ = blit_text(surface, f"SCORE {session.score:05d}", (x, 14), 2, TEXT_MAIN)
    x += w + 28

    w, _ = blit_text(surface, "STAMINA", (x, 14), 2, TEXT_MUTED)
    x += w + 10
    segments = 10
    filled = int(round(session.stamina * segments))
    seg_color = HEALTH_GREEN if session.stamina > 0.3 else BLOOD_RED
    for i in range(segments):
        r = pygame.Rect(x + i * 15, 15, 12, 20)
        pygame.draw.rect(surface, (0, 0, 0), r.inflate(2, 2))
        pygame.draw.rect(surface, seg_color if i < filled else (60, 48, 60), r)
    x += segments * 15 + 24

    # Right-side toggle buttons
    buttons = {}
    specs = [
        ("menu", "ESC MENU", False),
        ("mute", "M MUTED" if is_muted else "M SOUND", is_muted),
        ("fog", "F FOG", session.fog_enabled),
        ("path", "P PATH", session.show_astar_path),
    ]
    rx = SCREEN_WIDTH - 12
    for key, label, active in specs:
        txt = pixel_text(label, 2, GOLD if active else TEXT_MAIN)
        bw = txt.get_width() + 22
        rect = pygame.Rect(rx - bw, 8, bw, 38)
        core = draw_pixel_panel(surface, rect, fill=(52, 40, 56), border=GOLD if active else PANEL_BORDER, px=2)
        surface.blit(txt, (core.centerx - txt.get_width() // 2, core.centery - txt.get_height() // 2))
        buttons[key] = rect
        rx -= bw + 8
    return buttons


def draw_ai_panel(surface, session):
    rect = pygame.Rect(12, SCREEN_HEIGHT - 136, 260, 124)
    core = draw_pixel_panel(surface, rect)
    path_len = max(0, len(session.current_path) - 1)
    blit_text(surface, "A-STAR SEARCH", (core.x + 10, core.y + 8), 2, GOLD)
    blit_text(surface, f"PATH  : {path_len}", (core.x + 10, core.y + 34), 2, TEXT_MAIN)
    blit_text(surface, f"NODES : {session.nodes_explored}", (core.x + 10, core.y + 58), 2, TEXT_MAIN)
    blit_text(surface, "LEVEL : ", (core.x + 10, core.y + 82), 2, TEXT_MAIN)
    blit_text(surface, session.difficulty.upper(), (core.x + 10 + pixel_text("LEVEL : ", 2).get_width(), core.y + 82),
              2, DIFF_COLORS.get(session.difficulty, TEXT_MUTED))


def draw_end_overlay(surface, session):
    dim = pygame.Surface((SCREEN_WIDTH, SCREEN_HEIGHT), pygame.SRCALPHA)
    dim.fill((6, 4, 10, 190))
    surface.blit(dim, (0, 0))

    card_w, card_h = min(700, SCREEN_WIDTH - 60), 300
    card = pygame.Rect((SCREEN_WIDTH - card_w) // 2, (SCREEN_HEIGHT - card_h) // 2, card_w, card_h)
    accent = GOLD if session.won else BLOOD_RED
    core = draw_pixel_panel(surface, card, border=accent, px=4)

    headline = "YOU ESCAPED THE DUNGEON!" if session.won else "THE SLIME CAUGHT YOU!"
    blit_text(surface, headline, (core.centerx, core.y + 30), 4, accent, center=True)

    stats = f"SCORE {session.score}   COINS {session.collected_orbs}/{session.total_orbs}   TIME {session.elapsed_seconds():.1f}s"
    blit_text(surface, stats, (core.centerx, core.y + 112), 2, TEXT_MAIN, center=True)

    btn_restart = pygame.Rect(core.centerx - 280, core.y + 180, 260, 64)
    btn_menu = pygame.Rect(core.centerx + 20, core.y + 180, 260, 64)
    for rect, label in ((btn_restart, "R  RETRY"), (btn_menu, "ESC  MENU")):
        inner = draw_pixel_panel(surface, rect, fill=(52, 40, 56), border=PANEL_BORDER)
        blit_text(surface, label, (inner.centerx, inner.centery - 12), 2, TEXT_MAIN, center=True)
    return btn_restart, btn_menu


# ---------------- MAIN APPLICATION LOOP ----------------
def main():
    state = "menu"  # "menu" | "settings" | "play"
    menu_options = ["START", "SETTINGS", "EXIT"]
    menu_idx = 0

    settings = load_settings_dict()
    settings_keys = ["Difficulty"] + [item[0] for item in SETTINGS_SCHEMA] + ["Back"]
    settings_idx = 0

    session = None
    hud_buttons = {}
    end_buttons = (None, None)
    hud_coin = make_sprite(COIN_FRAMES[0], COIN_PALETTE, 28)

    def start_game():
        return GameSession(settings)

    running = True
    while running:
        dt = min(0.05, clock.tick(FPS) / 1000.0)
        now = pygame.time.get_ticks()

        # ---------------- STATE: MAIN MENU ----------------
        if state == "menu":
            title_y = max(50, SCREEN_HEIGHT // 6 - 30)
            draw_dungeon_backdrop(screen, now, title_y)

            title = pixel_text("MAZE RUNNER", 6, GOLD, 20)
            tx = SCREEN_WIDTH // 2 - title.get_width() // 2
            screen.blit(pixel_text("MAZE RUNNER", 6, (60, 30, 20), 20), (tx + 6, title_y + 6))
            screen.blit(title, (tx, title_y))
            blit_text(screen, "ESCAPE THE DUNGEON BEFORE THE SLIME CATCHES YOU",
                      (SCREEN_WIDTH // 2, title_y + title.get_height() + 18), 2, TEXT_MUTED, center=True)

            btn_w, btn_h = min(380, SCREEN_WIDTH - 80), 72
            start_y = title_y + title.get_height() + 90
            menu_rects = []
            for i, label in enumerate(menu_options):
                rect = pygame.Rect((SCREEN_WIDTH - btn_w) // 2, start_y + i * 92, btn_w, btn_h)
                menu_rects.append(rect)
                draw_menu_button(screen, rect, label, i == menu_idx)

            choice = None
            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    running = False
                elif event.type == pygame.MOUSEMOTION:
                    for i, rect in enumerate(menu_rects):
                        if rect.collidepoint(event.pos):
                            menu_idx = i
                elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                    for i, rect in enumerate(menu_rects):
                        if rect.collidepoint(event.pos):
                            menu_idx = i
                            choice = menu_options[i]
                elif event.type == pygame.KEYDOWN:
                    if event.key in (pygame.K_UP, pygame.K_w):
                        menu_idx = (menu_idx - 1) % len(menu_options)
                    elif event.key in (pygame.K_DOWN, pygame.K_s):
                        menu_idx = (menu_idx + 1) % len(menu_options)
                    elif event.key == pygame.K_ESCAPE:
                        running = False
                    elif event.key in (pygame.K_RETURN, pygame.K_SPACE):
                        choice = menu_options[menu_idx]

            if choice == "START":
                session = start_game()
                state = "play"
            elif choice == "SETTINGS":
                settings_idx = 0
                state = "settings"
            elif choice == "EXIT":
                running = False

        # ---------------- STATE: SETTINGS ----------------
        elif state == "settings":
            get_menu_background()
            screen.blit(_menu_bg_cache["bg"], (0, 0))
            blit_text(screen, "SETTINGS", (SCREEN_WIDTH // 2, 30), 5, GOLD, center=True, base=16)

            panel_w = min(720, SCREEN_WIDTH - 60)
            row_h = min(58, max(44, (SCREEN_HEIGHT - 220) // len(settings_keys) - 8))
            start_y = 118
            row_rects, minus_rects, plus_rects = [], {}, {}

            for i, key in enumerate(settings_keys):
                rect = pygame.Rect((SCREEN_WIDTH - panel_w) // 2, start_y + i * (row_h + 8), panel_w, row_h)
                row_rects.append(rect)
                active = (i == settings_idx)
                core = draw_pixel_panel(screen, rect, border=GOLD if active else PANEL_BORDER)

                if key == "Back":
                    blit_text(screen, "SAVE & RETURN", (core.centerx, core.centery - 12), 2,
                              GOLD if active else TEXT_MAIN, center=True)
                    continue

                blit_text(screen, key.upper(), (core.x + 18, core.centery - 12), 2, GOLD if active else TEXT_MAIN)

                minus_r = pygame.Rect(core.right - 200, core.centery - 16, 36, 32)
                plus_r = pygame.Rect(core.right - 50, core.centery - 16, 36, 32)
                minus_rects[key], plus_rects[key] = minus_r, plus_r
                for r, sym in ((minus_r, "<"), (plus_r, ">")):
                    inner = draw_pixel_panel(screen, r, fill=(60, 46, 64), px=2)
                    blit_text(screen, sym, (inner.centerx, inner.centery - 11), 2, GOLD, center=True, shadow=False)

                val_color = DIFF_COLORS.get(settings[key], TEXT_MAIN) if key == "Difficulty" else TEXT_MAIN
                blit_text(screen, str(settings[key]).upper(),
                          ((minus_r.right + plus_r.left) // 2, core.centery - 12), 2, val_color, center=True)

            sel_key = settings_keys[settings_idx]
            tip = "Save configuration to config.py and return to Main Menu"
            if sel_key == "Difficulty":
                tip = DIFFICULTY_TIPS.get(settings["Difficulty"], tip)
            for label, _, _, _, desc in SETTINGS_SCHEMA:
                if label == sel_key:
                    tip = desc
            blit_text(screen, tip, (SCREEN_WIDTH // 2, SCREEN_HEIGHT - 50), 2, TEXT_MUTED, center=True)

            def adjust_setting(k, delta):
                if k == "Difficulty":
                    cur = settings["Difficulty"]
                    idx = DIFFICULTY_LEVELS.index(cur) if cur in DIFFICULTY_LEVELS else 1
                    if cur in DIFFICULTY_LEVELS:
                        idx = (idx + delta) % len(DIFFICULTY_LEVELS)
                    apply_difficulty_preset(settings, DIFFICULTY_LEVELS[idx])
                    return
                for label, _, min_v, max_v, _ in SETTINGS_SCHEMA:
                    if label == k:
                        settings[k] = max(min_v, min(max_v, settings[k] + delta))
                        settings["Difficulty"] = "Custom"
                        break

            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    save_settings_dict(settings)
                    running = False
                elif event.type == pygame.MOUSEMOTION:
                    for i, rect in enumerate(row_rects):
                        if rect.collidepoint(event.pos):
                            settings_idx = i
                elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                    handled = False
                    for k, mr in minus_rects.items():
                        if mr.collidepoint(event.pos):
                            adjust_setting(k, -1)
                            handled = True
                    for k, pr in plus_rects.items():
                        if pr.collidepoint(event.pos):
                            adjust_setting(k, 1)
                            handled = True
                    if not handled and row_rects[-1].collidepoint(event.pos):
                        save_settings_dict(settings)
                        state = "menu"
                elif event.type == pygame.KEYDOWN:
                    if event.key == pygame.K_ESCAPE:
                        save_settings_dict(settings)
                        state = "menu"
                    elif event.key in (pygame.K_UP, pygame.K_w):
                        settings_idx = (settings_idx - 1) % len(settings_keys)
                    elif event.key in (pygame.K_DOWN, pygame.K_s):
                        settings_idx = (settings_idx + 1) % len(settings_keys)
                    elif event.key in (pygame.K_LEFT, pygame.K_a) and sel_key != "Back":
                        adjust_setting(sel_key, -1)
                    elif event.key in (pygame.K_RIGHT, pygame.K_d) and sel_key != "Back":
                        adjust_setting(sel_key, 1)
                    elif event.key in (pygame.K_RETURN, pygame.K_SPACE) and sel_key == "Back":
                        save_settings_dict(settings)
                        state = "menu"

        # ---------------- STATE: GAMEPLAY ----------------
        elif state == "play":
            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    running = False
                elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                    if (session.won or session.lost) and end_buttons[0] is not None:
                        if end_buttons[0].collidepoint(event.pos):
                            session.reset()
                            continue
                        if end_buttons[1].collidepoint(event.pos):
                            state = "menu"
                            continue
                    if hud_buttons.get("menu") and hud_buttons["menu"].collidepoint(event.pos):
                        state = "menu"
                    elif hud_buttons.get("mute") and hud_buttons["mute"].collidepoint(event.pos):
                        toggle_mute()
                    elif hud_buttons.get("fog") and hud_buttons["fog"].collidepoint(event.pos):
                        session.fog_enabled = not session.fog_enabled
                    elif hud_buttons.get("path") and hud_buttons["path"].collidepoint(event.pos):
                        session.show_astar_path = not session.show_astar_path
                elif event.type == pygame.KEYDOWN:
                    if event.key == pygame.K_ESCAPE:
                        state = "menu"
                    elif event.key == pygame.K_m:
                        toggle_mute()
                    elif event.key == pygame.K_f:
                        session.fog_enabled = not session.fog_enabled
                    elif event.key == pygame.K_p:
                        session.show_astar_path = not session.show_astar_path
                    elif event.key == pygame.K_r and (session.won or session.lost):
                        session.reset()
                    elif event.key == pygame.K_RETURN and (session.won or session.lost):
                        state = "menu"

            if state == "play" and session is not None:
                keys = pygame.key.get_pressed()
                session.update(dt, now, keys)
                session.draw(screen, now)
                hud_buttons = draw_hud(screen, session, hud_coin)
                draw_ai_panel(screen, session)
                if session.won or session.lost:
                    end_buttons = draw_end_overlay(screen, session)
                else:
                    end_buttons = (None, None)

        pygame.display.flip()

    pygame.quit()
    sys.exit(0)


if __name__ == "__main__":
    main()
