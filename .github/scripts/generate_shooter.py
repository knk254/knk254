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
    duration = 20.0  # seconds per loop

    # Collect green squares (level > 0)
    green_cells = []
    empty_cells = []
    for c, col in enumerate(grid):
        for r, lvl in enumerate(col):
            if lvl > 0:
                green_cells.append((c, r, lvl))
            else:
                empty_cells.append((c, r))

    # Ensure there are many green boxes on the grid
    rng = random.Random(42)
    if len(green_cells) < 180 and empty_cells:
        needed = min(180 - len(green_cells), len(empty_cells))
        for c, r in rng.sample(empty_cells, needed):
            lvl = rng.randint(1, 4)
            grid[c][r] = lvl
            green_cells.append((c, r, lvl))

    # Pick up to 140 targets and shuffle so characters move randomly
    max_targets = 140
    if len(green_cells) > max_targets:
        targets = rng.sample(green_cells, max_targets)
    else:
        targets = list(green_cells)
        rng.shuffle(targets)

    target_set = {(c, r): idx for idx, (c, r, _) in enumerate(targets)}

    # Split targets between Player 1 (even) and Player 2 (odd)
    p1_shots = [(idx, c, r) for idx, (c, r, _) in enumerate(targets) if idx % 2 == 0]
    p2_shots = [(idx, c, r) for idx, (c, r, _) in enumerate(targets) if idx % 2 == 1]

    css_lines = []

    def build_player_keyframes(name: str, shots: list[tuple[int, int, int]], start_x: float) -> str:
        if not shots:
            return f"@keyframes {name}-move {{ 0%, 100% {{ transform: translateX({start_x}px); }} }}"
        frames = [f"0% {{ transform: translateX({start_x:.1f}px); }}"]
        n_total = max(len(targets), 1)
        for idx, c, _ in shots:
            tx = offset_x + c * pitch + cell_size / 2 - 12
            arrive_pct = (idx / n_total) * 88.0
            hold_pct = arrive_pct + (0.35 / duration) * 100.0
            frames.append(f"{arrive_pct:.2f}% {{ transform: translateX({tx:.1f}px); }}")
            frames.append(f"{hold_pct:.2f}% {{ transform: translateX({tx:.1f}px); }}")
        frames.append(f"95%, 100% {{ transform: translateX({start_x:.1f}px); }}")
        return f"@keyframes {name}-move {{\n  " + "\n  ".join(frames) + "\n}"

    css_lines.append(build_player_keyframes("p1", p1_shots, 80.0))
    css_lines.append(build_player_keyframes("p2", p2_shots, 720.0))

    # Shot, spark, and target-cell animations
    shot_elements = []
    n_total = max(len(targets), 1)

    for idx, (c, r, _) in enumerate(targets):
        tx = offset_x + c * pitch + cell_size / 2
        ty = offset_y + r * pitch + cell_size / 2
        fire_pct = (idx / n_total) * 88.0 + 0.5
        hit_pct = fire_pct + 2.0
        end_pct = hit_pct + 1.5
        is_p1 = idx % 2 == 0
        laser_color = t["p1_laser"] if is_p1 else t["p2_laser"]

        # Laser bolt
        css_lines.append(f"""@keyframes shot-{idx} {{
  0%, {fire_pct - 0.1:.2f}% {{ opacity: 0; transform: translateY(144px); }}
  {fire_pct:.2f}% {{ opacity: 1; transform: translateY(144px); }}
  {hit_pct:.2f}% {{ opacity: 1; transform: translateY({ty:.1f}px); }}
  {end_pct:.2f}%, 100% {{ opacity: 0; transform: translateY({ty:.1f}px); }}
}}""")
        shot_elements.append(
            f'<rect x="{tx - 1.5:.1f}" y="0" width="3" height="10" rx="1.5" fill="{laser_color}" '
            f'style="animation: shot-{idx} {duration}s linear infinite;" />'
        )

        # Impact spark
        css_lines.append(f"""@keyframes spark-{idx} {{
  0%, {hit_pct - 0.1:.2f}% {{ opacity: 0; transform: scale(0.3); }}
  {hit_pct:.2f}% {{ opacity: 1; transform: scale(1.4); }}
  {end_pct + 1.0:.2f}%, 100% {{ opacity: 0; transform: scale(0.2); }}
}}""")
        shot_elements.append(
            f'<circle cx="{tx:.1f}" cy="{ty:.1f}" r="6" fill="{t["spark"]}" '
            f'style="transform-origin: {tx:.1f}px {ty:.1f}px; animation: spark-{idx} {duration}s linear infinite;" />'
        )

        # Target cell pop
        css_lines.append(f"""@keyframes cell-{idx} {{
  0%, {hit_pct:.2f}% {{ opacity: 1; transform: scale(1); }}
  {hit_pct + 0.8:.2f}% {{ opacity: 0.9; transform: scale(1.25); }}
  {end_pct:.2f}%, 94% {{ opacity: 0.12; transform: scale(0.6); }}
  98%, 100% {{ opacity: 1; transform: scale(1); }}
}}""")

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
