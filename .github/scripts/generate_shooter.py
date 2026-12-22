#!/usr/bin/env python3
"""
Generates animated SVGs (light and dark themes) of 2D characters moving and
shooting the green GitHub contribution squares.
"""

import json
import os
import random
import sys
import urllib.request
import urllib.error

GITHUB_GRAPHQL_URL = "https://api.github.com/graphql"

QUERY = """
query($login: String!) {
  user(login: $login) {
    contributionsCollection {
      contributionCalendar {
        weeks {
          contributionDays {
            contributionCount
            contributionLevel
          }
        }
      }
    }
  }
}
"""

LEVEL_MAP = {
    "NONE": 0,
    "FIRST_QUARTILE": 1,
    "SECOND_QUARTILE": 2,
    "THIRD_QUARTILE": 3,
    "FOURTH_QUARTILE": 4,
}

THEMES = {
    "light": {
        "bg": "#ffffff",
        "border": "#e1e4e8",
        "ground": "#f6f8fa",
        "ground_line": "#d0d7de",
        "levels": ["#ebedf0", "#9be9a8", "#40c463", "#30a14e", "#216e39"],
        "p1_body": "#0969da",
        "p1_visor": "#54aeff",
        "p1_laser": "#0969da",
        "p2_body": "#bf3989",
        "p2_visor": "#ff80c8",
        "p2_laser": "#cf222e",
        "spark": "#fb8500",
        "text": "#57606a",
    },
    "dark": {
        "bg": "#0d1117",
        "border": "#30363d",
        "ground": "#161b22",
        "ground_line": "#30363d",
        "levels": ["#161b22", "#0e4429", "#006d32", "#26a641", "#39d353"],
        "p1_body": "#58a6ff",
        "p1_visor": "#a5d6ff",
        "p1_laser": "#58a6ff",
        "p2_body": "#f778ba",
        "p2_visor": "#ffbedd",
        "p2_laser": "#ff7b72",
        "spark": "#ffa657",
        "text": "#8b949e",
    },
}


def fetch_contributions(username: str, token: str | None) -> list[list[int]]:
    """Fetch 52x7 contribution levels (0-4) for username, or return a fallback grid."""
    if token:
        payload = json.dumps({"query": QUERY, "variables": {"login": username}}).encode("utf-8")
        req = urllib.request.Request(
            GITHUB_GRAPHQL_URL,
            data=payload,
            headers={
                "Authorization": f"bearer {token}",
                "Content-Type": "application/json",
                "User-Agent": "knk254-shooter-svg",
            },
        )
        try:
            with urllib.request.urlopen(req, timeout=15) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                weeks = (
                    data.get("data", {})
                    .get("user", {})
                    .get("contributionsCollection", {})
                    .get("contributionCalendar", {})
                    .get("weeks", [])
                )
                if weeks:
                    grid = []
                    for w in weeks[-52:]:
                        col = [LEVEL_MAP.get(d["contributionLevel"], 0) for d in w["contributionDays"]]
                        while len(col) < 7:
                            col.append(0)
                        grid.append(col[:7])
                    return grid
        except (urllib.error.URLError, KeyError, json.JSONDecodeError) as exc:
            print(f"Warning: GitHub API fetch failed ({exc}); using sample grid.", file=sys.stderr)

    # Deterministic sample grid if no token or API failure
    grid = []
    for c in range(52):
        col = []
        for r in range(7):
            val = (c * 7 + r * 3 + (c % 5)) % 9
            if val < 4:
                col.append(0)
            elif val < 6:
                col.append(1)
            elif val < 7:
                col.append(2)
            elif val < 8:
                col.append(3)
            else:
                col.append(4)
        grid.append(col)
    return grid


def build_svg(grid: list[list[int]], theme_name: str) -> str:
    t = THEMES[theme_name]
    width, height = 840, 210
    cell_size = 11
    pitch = 14
    offset_x = 56
    offset_y = 20
    rng = random.Random(int(os.environ.get("SHOOTER_SEED", "1337")))

    # ------------------------------------------------------------------
    # 1. Make the grid MANY green boxes (~85% of all cells)
    # ------------------------------------------------------------------
    green_cells = []
    empty_cells = []
    for c, col in enumerate(grid):
        for r, lvl in enumerate(col):
            if lvl > 0:
                green_cells.append((c, r, lvl))
            else:
                empty_cells.append((c, r))

    min_green = int(len(grid) * 7 * 0.85)
    if len(green_cells) < min_green and empty_cells:
        needed = min(min_green - len(green_cells), len(empty_cells))
        for c, r in rng.sample(empty_cells, needed):
            lvl = rng.choices([1, 2, 3, 4], weights=[3, 3, 2, 2])[0]
            grid[c][r] = lvl
            green_cells.append((c, r, lvl))

    max_targets = 260
    targets = rng.sample(green_cells, min(max_targets, len(green_cells)))
    target_set = {(c, r): idx for idx, (c, r, _) in enumerate(targets)}

    # ------------------------------------------------------------------
    # 2. "Random-looking" behaviour simulation for the two characters
    #    Each character is an independent agent that:
    #      - picks the next target with a weighted-random choice among its
    #        k nearest unclaimed boxes (so it looks purposeful but random)
    #      - sometimes dashes to a far random box
    #      - sometimes feints (runs somewhere and shoots nothing)
    #      - sometimes pauses / idles
    #      - sometimes hops while moving
    #      - sometimes fires a rapid burst up the same column
    #      - uses a random run speed and random aim delay every time
    # ------------------------------------------------------------------
    ground_y = 0.0
    laser_origin_y = 146.0
    laser_speed = 900.0  # px/s
    min_x, max_x = offset_x - 12, offset_x + (len(grid) - 1) * pitch + cell_size / 2 - 12

    def x_for_col(c: int) -> float:
        return offset_x + c * pitch + cell_size / 2 - 12

    remaining = set(range(len(targets)))
    players = [
        {"name": "p1", "x": 60.0, "t": 0.0, "frames": [(0.0, 60.0, 0.0)], "laser": t["p1_laser"]},
        {"name": "p2", "x": 760.0, "t": rng.uniform(0.1, 0.5), "frames": [(0.0, 760.0, 0.0)], "laser": t["p2_laser"]},
    ]
    players[1]["frames"].append((players[1]["t"], 760.0, 0.0))
    hits = {}  # target idx -> (fire_time, hit_time, laser_color)

    def move(p: dict, new_x: float, hop: bool) -> None:
        new_x = max(min_x, min(max_x, new_x))
        dist = abs(new_x - p["x"])
        speed = rng.uniform(220.0, 560.0)
        travel = dist / speed + rng.uniform(0.03, 0.08)
        if hop and dist > 20:
            mid_t = p["t"] + travel / 2
            p["frames"].append((mid_t, (p["x"] + new_x) / 2, -rng.uniform(8.0, 16.0)))
        p["t"] += travel
        p["x"] = new_x
        p["frames"].append((p["t"], new_x, ground_y))

    def wait(p: dict, dur: float) -> None:
        p["t"] += dur
        p["frames"].append((p["t"], p["x"], ground_y))

    def fire(p: dict, idx: int) -> None:
        c, r, _ = targets[idx]
        ty = offset_y + r * pitch + cell_size / 2
        fire_t = p["t"]
        hit_t = fire_t + (laser_origin_y - ty) / laser_speed
        hits[idx] = (fire_t, hit_t, p["laser"])
        remaining.discard(idx)

    while remaining:
        p = min(players, key=lambda q: q["t"])
        roll = rng.random()

        if roll < 0.08:
            # Feint: run to a random spot, shoot nothing
            move(p, rng.uniform(min_x, max_x), hop=rng.random() < 0.4)
            continue
        if roll < 0.13:
            # Idle / look around
            wait(p, rng.uniform(0.15, 0.5))
            continue

        rem = list(remaining)
        if roll < 0.25:
            # Dash to a completely random box
            choice = rng.choice(rem)
        else:
            # Weighted random among k nearest
            rem.sort(key=lambda i: abs(x_for_col(targets[i][0]) - p["x"]) + rng.uniform(0, 30))
            k = min(len(rem), rng.randint(3, 8))
            weights = [1.0 / (n + 1) ** rng.uniform(0.5, 1.5) for n in range(k)]
            choice = rng.choices(rem[:k], weights=weights)[0]

        col = targets[choice][0]
        move(p, x_for_col(col) + rng.uniform(-0.5, 0.5), hop=rng.random() < 0.25)
        wait(p, rng.uniform(0.04, 0.22))  # aim delay
        fire(p, choice)

        # Occasionally fire a rapid burst at other boxes in the same column
        if rng.random() < 0.4:
            same_col = [i for i in remaining if targets[i][0] == col]
            rng.shuffle(same_col)
            for i in same_col[: rng.randint(1, 3)]:
                wait(p, rng.uniform(0.08, 0.16))
                fire(p, i)
        wait(p, rng.uniform(0.02, 0.12))

    # Return home and reset
    end_t = max(p["t"] for p in players) + 0.3
    for p, home in zip(players, (60.0, 760.0)):
        p["frames"].append((end_t, p["x"], ground_y))
        p["t"] = end_t
        move(p, home, hop=True)
    reset_t = max(p["t"] for p in players) + 0.4
    duration = round(reset_t + 1.2, 2)

    def pct(time_s: float) -> float:
        return min(100.0, max(0.0, time_s / duration * 100.0))

    css_lines = []
    for p in players:
        frames = sorted(p["frames"], key=lambda f: f[0])
        lines = []
        last = -1.0
        for ft, fx, fy in frames:
            pc = round(pct(ft), 3)
            if pc <= last:
                pc = round(last + 0.001, 3)
            last = pc
            lines.append(f"{pc}% {{ transform: translate({fx:.1f}px, {fy:.1f}px); }}")
        home = 60.0 if p["name"] == "p1" else 760.0
        lines.append(f"100% {{ transform: translate({home:.1f}px, 0px); }}")
        css_lines.append(f"@keyframes {p['name']}-move {{\n  " + "\n  ".join(lines) + "\n}")

    # ------------------------------------------------------------------
    # 3. Lasers, sparks and box destruction keyed to simulated hit times
    # ------------------------------------------------------------------
    shot_elements = []
    restore_start = pct(reset_t)
    for idx, (c, r, _) in enumerate(targets):
        tx = offset_x + c * pitch + cell_size / 2
        ty = offset_y + r * pitch + cell_size / 2
        fire_t, hit_t, laser_color = hits[idx]
        f0, f1, h = pct(fire_t), pct(fire_t) + 0.001, pct(hit_t)
        h1 = h + 0.25
        s_end = h + 1.2

        css_lines.append(
            f"@keyframes shot-{idx} {{ 0%, {f0:.3f}% {{ opacity: 0; transform: translateY({laser_origin_y}px); }} "
            f"{f1:.3f}% {{ opacity: 1; transform: translateY({laser_origin_y}px); }} "
            f"{h:.3f}% {{ opacity: 1; transform: translateY({ty - 5:.1f}px); }} "
            f"{h1:.3f}%, 100% {{ opacity: 0; transform: translateY({ty - 5:.1f}px); }} }}"
        )
        shot_elements.append(
            f'<rect x="{tx - 1.5:.1f}" y="0" width="3" height="10" fill="{laser_color}" '
            f'style="opacity:0; animation: shot-{idx} {duration}s linear infinite;" />'
        )

        css_lines.append(
            f"@keyframes spark-{idx} {{ 0%, {h - 0.001:.3f}% {{ opacity: 0; transform: scale(0.3); }} "
            f"{h:.3f}% {{ opacity: 1; transform: scale(1.5); }} "
            f"{s_end:.3f}%, 100% {{ opacity: 0; transform: scale(0.2); }} }}"
        )
        shot_elements.append(
            f'<rect x="{tx - 5:.1f}" y="{ty - 5:.1f}" width="10" height="10" fill="{t["spark"]}" '
            f'style="opacity:0; transform-origin: {tx:.1f}px {ty:.1f}px; animation: spark-{idx} {duration}s linear infinite;" />'
        )

        css_lines.append(
            f"@keyframes cell-{idx} {{ 0%, {h:.3f}% {{ opacity: 1; transform: scale(1); }} "
            f"{h + 0.4:.3f}% {{ opacity: 0.9; transform: scale(1.3); }} "
            f"{s_end:.3f}%, {restore_start:.3f}% {{ opacity: 0.1; transform: scale(0.5); }} "
            f"{min(100.0, restore_start + 4):.3f}%, 100% {{ opacity: 1; transform: scale(1); }} }}"
        )

    # Build grid squares
    grid_elements = []
    for c, col in enumerate(grid):
        for r, lvl in enumerate(col):
            x = offset_x + c * pitch
            y = offset_y + r * pitch
            color = t["levels"][lvl]
            if (c, r) in target_set:
                idx = target_set[(c, r)]
                cx = x + cell_size / 2
                cy = y + cell_size / 2
                grid_elements.append(
                    f'<rect x="{x}" y="{y}" width="{cell_size}" height="{cell_size}" rx="2.5" fill="{color}" '
                    f'style="transform-origin: {cx:.1f}px {cy:.1f}px; animation: cell-{idx} {duration}s linear infinite;" />'
                )
            else:
                grid_elements.append(
                    f'<rect x="{x}" y="{y}" width="{cell_size}" height="{cell_size}" rx="2.5" fill="{color}" />'
                )

    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}" height="{height}">
  <style>
    {chr(10).join(css_lines)}
  </style>

  <!-- Background -->
  <rect x="0.5" y="0.5" width="{width - 1}" height="{height - 1}" rx="10" fill="{t['bg']}" stroke="{t['border']}" />

  <!-- Ground arena -->
  <rect x="1" y="138" width="{width - 2}" height="{height - 139}" rx="9" fill="{t['ground']}" />
  <line x1="1" y1="138" x2="{width - 1}" y2="138" stroke="{t['ground_line']}" stroke-width="1" />

  <!-- Contribution Grid -->
  <g id="grid">
    {chr(10).join("    " + el for el in grid_elements)}
  </g>

  <!-- Lasers & Sparks -->
  <g id="effects">
    {chr(10).join("    " + el for el in shot_elements)}
  </g>

  <!-- 2D Pixelated Character 1 (Blue Pixel Ranger) -->
  <g id="player-1" style="animation: p1-move {duration}s ease-in-out infinite;" shape-rendering="crispEdges">
    <g transform="translate(0, 146)">
      <!-- Pixel Blaster -->
      <rect x="10" y="0" width="4" height="6" fill="{t['p1_visor']}" />
      <!-- Pixel Helmet & Body (3px pixel grid) -->
      <rect x="6" y="6" width="12" height="3" fill="{t['p1_body']}" />
      <rect x="3" y="9" width="18" height="3" fill="{t['p1_body']}" />
      <rect x="6" y="9" width="12" height="3" fill="{t['p1_visor']}" />
      <rect x="3" y="12" width="18" height="6" fill="{t['p1_body']}" />
      <rect x="0" y="15" width="3" height="3" fill="{t['p1_body']}" />
      <rect x="21" y="15" width="3" height="3" fill="{t['p1_body']}" />
      <!-- Pixel Boots -->
      <rect x="6" y="18" width="4" height="6" fill="{t['p1_body']}" />
      <rect x="14" y="18" width="4" height="6" fill="{t['p1_body']}" />
      <rect x="4" y="21" width="6" height="3" fill="{t['p1_visor']}" />
      <rect x="14" y="21" width="6" height="3" fill="{t['p1_visor']}" />
    </g>
  </g>

  <!-- 2D Pixelated Character 2 (Magenta Pixel Mecha) -->
  <g id="player-2" style="animation: p2-move {duration}s ease-in-out infinite;" shape-rendering="crispEdges">
    <g transform="translate(0, 146)">
      <!-- Pixel Blaster & Antenna -->
      <rect x="10" y="0" width="4" height="6" fill="{t['p2_visor']}" />
      <rect x="6" y="3" width="3" height="3" fill="{t['p2_body']}" />
      <rect x="15" y="3" width="3" height="3" fill="{t['p2_body']}" />
      <!-- Pixel Head & Visor -->
      <rect x="3" y="6" width="18" height="12" fill="{t['p2_body']}" />
      <rect x="6" y="9" width="4" height="4" fill="{t['p2_visor']}" />
      <rect x="14" y="9" width="4" height="4" fill="{t['p2_visor']}" />
      <rect x="0" y="12" width="3" height="6" fill="{t['p2_body']}" />
      <rect x="21" y="12" width="3" height="6" fill="{t['p2_body']}" />
      <!-- Pixel Boots -->
      <rect x="5" y="18" width="5" height="6" fill="{t['p2_body']}" />
      <rect x="14" y="18" width="5" height="6" fill="{t['p2_body']}" />
      <rect x="3" y="21" width="7" height="3" fill="{t['p2_visor']}" />
      <rect x="14" y="21" width="7" height="3" fill="{t['p2_visor']}" />
    </g>
  </g>
</svg>
"""
    return svg


def main() -> None:
    username = os.environ.get("GITHUB_REPOSITORY_OWNER", "knk254")
    token = os.environ.get("GITHUB_TOKEN")
    out_dir = sys.argv[1] if len(sys.argv) > 1 else "dist"
    os.makedirs(out_dir, exist_ok=True)

    grid = fetch_contributions(username, token)

    for theme_name, filename in [("light", "github-shooter.svg"), ("dark", "github-shooter-dark.svg")]:
        svg_content = build_svg(grid, theme_name)
        out_path = os.path.join(out_dir, filename)
        with open(out_path, "w", encoding="utf-8") as f:
            f.write(svg_content)
        print(f"Generated {out_path}")


if __name__ == "__main__":
    main()
