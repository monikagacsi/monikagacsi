"""Builds the images and project tiles for the profile README.

    python3 build.py           rebuild the tiles, the wave and the project parts of README.md
    python3 build.py --stats   also refresh the numbers on the portrait card (needs the gh tool)

To add or swap a project: edit projects.json and put its drawing in art/<slug>.txt.
"""
import datetime
import json
import math
import re
import subprocess
import sys
import textwrap
from html import escape
from pathlib import Path

ROOT = Path(__file__).resolve().parent
LOGIN = "monikagacsi"
EMAIL = "gacsi.mnk@gmail.com"
LOCATION = "Göteborg"
HIDDEN_LANGUAGES = {"Svelte"}

SECTIONS = ("qa", "dev")
FIELDS = ("slug", "name", "section", "description", "tools", "link")
FONT = "Consolas,Menlo,'DejaVu Sans Mono',monospace"
THEMES = {
    "dark": dict(bg="#0d1117", border="#30363d", text="#f0f6fc", art="#c9d1d9", muted="#9198a1", sea="#4493f8",
                 rule="#3d444d", heading="#58a6ff", key="#ffa657", dots="#484f58", value="#c9d1d9",
                 number="#79c0ff", chart="#39d353"),
    "light": dict(bg="#ffffff", border="#d1d9e0", text="#1f2328", art="#24292f", muted="#59636e", sea="#0969da",
                  rule="#d0d7de", heading="#0969da", key="#953800", dots="#8c959f", value="#24292f",
                  number="#0550ae", chart="#2da44e"),
}

# What fits on a 400 x 146 tile.
NAME_WIDTH, LINE_WIDTH, TOOLS_WIDTH = 21, 24, 28
ART_WIDTH, ART_HEIGHT = 64, 32

# Characters per line on the card.
CARD_WIDTH = 57

QUERY = """
query($login: String!) {
  user(login: $login) {
    createdAt
    followers { totalCount }
    contributionsCollection {
      totalCommitContributions
      restrictedContributionsCount
      contributionCalendar {
        totalContributions
        weeks { contributionDays { contributionCount } }
      }
    }
    repositories(first: 100, ownerAffiliations: OWNER, privacy: PUBLIC) {
      nodes {
        name isFork stargazerCount forkCount
        languages(first: 20) { edges { size node { name } } }
      }
    }
  }
}
"""


class ProfileError(Exception):
    """Something the person editing the profile can fix."""


# Projects

def read_art(name):
    return (ROOT / "art" / f"{name}.txt").read_text(encoding="utf-8").splitlines()


def load_projects():
    try:
        projects = json.loads((ROOT / "projects.json").read_text(encoding="utf-8"))
    except json.JSONDecodeError as error:
        raise ProfileError(f"projects.json has a typing mistake: {error}") from error
    seen = set()
    for project in projects:
        label = project.get("name") or project.get("slug") or "A project"
        for field in FIELDS:
            if not project.get(field):
                raise ProfileError(f"{label}: {field} is missing in projects.json")
        slug = project["slug"]
        if not re.fullmatch(r"[a-z0-9-]+", slug):
            raise ProfileError(f"{label}: slug can only use small letters, numbers and dashes")
        if slug in seen:
            raise ProfileError(f"{label}: slug {slug} is used twice")
        seen.add(slug)
        if project["section"] not in SECTIONS:
            raise ProfileError(f"{label}: section must be one of {', '.join(SECTIONS)}")
        if len(project["name"]) > NAME_WIDTH:
            raise ProfileError(f"{label}: name can have at most {NAME_WIDTH} characters")
        if len(project["tools"]) > TOOLS_WIDTH:
            raise ProfileError(f"{label}: tools can have at most {TOOLS_WIDTH} characters")
        lines = textwrap.wrap(project["description"], LINE_WIDTH)
        if len(lines) > 2:
            raise ProfileError(f"{label}: description must fit on two lines of {LINE_WIDTH} characters")
        if not (ROOT / "art" / f"{slug}.txt").exists():
            raise ProfileError(f"{label}: the drawing art/{slug}.txt is missing")
        art = read_art(slug)
        if len(art) > ART_HEIGHT or any(len(line) > ART_WIDTH for line in art):
            raise ProfileError(f"{label}: the drawing can be at most {ART_WIDTH} wide and {ART_HEIGHT} lines high")
    return projects


# Images

def keep_spaces(text):
    """Browsers collapse ordinary spaces in SVG text."""
    return escape(text).replace(" ", "\u00a0")


def svg(width, height, label, body):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
            f'viewBox="0 0 {width} {height}" role="img" aria-label="{escape(label)}">\n{body}\n</svg>\n')


def frame(width, height, theme):
    return (f'<rect x="0.5" y="0.5" width="{width - 1}" height="{height - 1}" rx="7" '
            f'fill="{theme["bg"]}" stroke="{theme["border"]}"/>')


def tile(project, mode):
    theme = THEMES[mode]
    lines = [frame(400, 146, theme), f'<g font-family="{FONT}">', f'<g fill="{theme["art"]}" font-size="4.1">']
    for number, line in enumerate(read_art(project["slug"])):
        if line.strip():
            lines.append(f'<text x="14" y="{11 + number * 4.2:.1f}" textLength="{len(line) * 2.13:.1f}">'
                         f'{keep_spaces(line)}</text>')
    lines.append("</g>")
    lines.append(f'<text x="166" y="42" font-size="17" font-weight="700" fill="{theme["text"]}">'
                 f'{escape(project["name"])}</text>')
    for number, line in enumerate(textwrap.wrap(project["description"], LINE_WIDTH)):
        lines.append(f'<text x="166" y="{68 + number * 19}" font-size="14" fill="{theme["text"]}">'
                     f'{escape(line)}</text>')
    lines.append(f'<text x="166" y="118" font-size="13" fill="{theme["muted"]}">{escape(project["tools"])}</text>')
    lines.append("</g>")
    return svg(400, 146, f'{project["name"]}. {project["description"]}. {project["tools"]}', "\n".join(lines))


WAVE_CSS = """<style>
.sea { animation: roll 5s linear infinite }
.gull { animation: fly 14s linear -3s infinite }
.wings-up, .wings-down { animation: flap .9s steps(1) infinite }
.wings-down { animation-delay: -.45s }
@keyframes roll { to { transform: translateX(-62.4px) } }
@keyframes flap { 50% { opacity: 0 } }
@keyframes fly {
  0% { transform: translate(-40px, 6px) }
  35% { transform: translate(70px, -3px) }
  65% { transform: translate(150px, 5px) }
  100% { transform: translate(270px, -4px) }
}
@media (prefers-reduced-motion: reduce) {
  .sea, .gull, .wings-up, .wings-down { animation: none }
  .gull { transform: translate(100px, 0) }
  .wings-down { opacity: 0 }
}
</style>"""


def wave(mode):
    theme = THEMES[mode]
    lines = [WAVE_CSS, f'<g font-family="{FONT}">', f'<g class="sea" fill="{theme["sea"]}" font-size="6.5">']
    for number, line in enumerate(read_art("wave")):
        lines.append(f'<text y="{22 + number * 3.9:.1f}" textLength="374.4">{keep_spaces(line.ljust(16) * 6)}</text>')
    lines += ["</g>", f'<g class="gull" fill="{theme["text"]}" font-size="15" font-weight="700">',
              '<text class="wings-up" x="6" y="16">\\v/</text>',
              '<text class="wings-down" x="6" y="16">-v-</text>', "</g>", "</g>"]
    return svg(240, 56, "A wave with a seagull flying over it", "\n".join(lines))


# The portrait card

def ask_github():
    try:
        answer = subprocess.run(["gh", "api", "graphql", "-f", f"query={QUERY}", "-f", f"login={LOGIN}"],
                                capture_output=True, text=True, timeout=60)
    except (OSError, subprocess.TimeoutExpired) as error:
        raise ProfileError(f"Could not reach GitHub, so the card was not changed: {error}") from error
    try:
        user = json.loads(answer.stdout)["data"]["user"]
    except (ValueError, KeyError, TypeError):
        user = None
    if answer.returncode or not user:
        reason = answer.stderr.strip() or "no usable answer"
        raise ProfileError(f"GitHub did not send the numbers, so the card was not changed: {reason}")
    return user


def uptime(created, today):
    start = datetime.date.fromisoformat(created[:10])
    months = (today.year - start.year) * 12 + today.month - start.month - (today.day < start.day)
    parts = [(months // 12, "year"), (months % 12, "month")]
    return ", ".join(f"{n} {word}{'' if n == 1 else 's'}" for n, word in parts if n) or "Less than a month"


def top_languages(repos):
    sizes = {}
    for repo in repos:
        for edge in repo["languages"]["edges"]:
            name = edge["node"]["name"]
            sizes[name] = sizes.get(name, 0) + edge["size"]
    total = sum(sizes.values())
    shown = sorted((n for n in sizes if n not in HIDDEN_LANGUAGES), key=lambda n: -sizes[n])[:3]
    parts = [f"{name} {sizes[name] * 100 / total:.0f}%" for name in shown]
    while len(", ".join(parts)) > CARD_WIDTH - len(". Languages: . "):
        parts.pop()
    return ", ".join(parts) or "None yet"


def activity_chart(weeks):
    """One bar per week. A log scale keeps one very busy week from flattening the others."""
    counts = [sum(day["contributionCount"] for day in week["contributionDays"]) for week in weeks][-52:]
    highest = math.log(max(counts, default=0) + 1)
    return "".join("▁▂▃▄▅▆▇█"[max(1, round(math.log(n + 1) / highest * 7))] if n else " " for n in counts)


def summarise(user, today):
    repos = [repo for repo in user["repositories"]["nodes"] if not repo["isFork"]]
    activity = user["contributionsCollection"]
    top = max(repos, key=lambda repo: repo["stargazerCount"], default=None)
    return {
        "uptime": uptime(user["createdAt"], today),
        "languages": top_languages(repos),
        "repos": len(repos),
        "stars": sum(repo["stargazerCount"] for repo in repos),
        "forks": sum(repo["forkCount"] for repo in repos),
        "followers": user["followers"]["totalCount"],
        "commits": activity["totalCommitContributions"],
        "top_repo": f'{top["name"]} ({top["stargazerCount"]} ★)' if top else "None yet",
        "contributions": activity["contributionCalendar"]["totalContributions"],
        "private": activity["restrictedContributionsCount"],
        "chart": activity_chart(activity["contributionCalendar"]["weeks"]),
    }


def field(key, value, width=CARD_WIDTH, colour="number"):
    start, end = f". {key}: ", f" {value}"
    return [("key", start), ("dots", "." * max(1, width - len(start) - len(end))), (colour, end)]


def pair(left, right):
    return field(*left, width=27) + [("rule", " | ")] + field(*right, width=27)


def heading(text):
    return [("rule", "─"), ("heading", f" {text} "), ("rule", "─" * (CARD_WIDTH - 2 - len(text)))]


def card_rows(stats):
    """The lines beside the portrait. An empty list is a blank line."""
    return [
        heading(f"{LOGIN}@github"),
        field("Uptime", stats["uptime"], colour="value"),
        field("Location", LOCATION, colour="value"),
        field("Languages", stats["languages"], colour="value"),
        [],
        heading("Contact"),
        field("Email", EMAIL, colour="value"),
        field("GitHub", f"github.com/{LOGIN}", colour="value"),
        [],
        heading("GitHub Stats"),
        pair(("Repos", stats["repos"]), ("Stars", stats["stars"])),
        pair(("Forks", stats["forks"]), ("Followers", stats["followers"])),
        field("Commits", stats["commits"]),
        field("Top repo", stats["top_repo"], colour="value"),
        [],
        heading("Last 12 Months"),
        pair(("Contributions", stats["contributions"]), ("Private", stats["private"])),
        [("chart", stats["chart"].rjust(CARD_WIDTH))],
    ]


def card(stats, mode):
    theme = THEMES[mode]
    portrait = read_art(f"portrait-{mode}")
    rows = card_rows(stats)
    width, height = 1139, round(len(portrait) * 9.6 + 46)
    height = max(height, len(rows) * 20 + 60)
    lines = [frame(width, height, theme), f'<g font-family="{FONT}">', f'<g fill="{theme["art"]}" font-size="8">']
    for number, line in enumerate(portrait):
        if line:
            lines.append(f'<text x="28" y="{34.6 + number * 9.6:.1f}">{keep_spaces(line)}</text>')
    lines += ["</g>", '<g font-size="16">']
    top = height / 2 - (len(rows) - 1) * 10 + 5
    for number, row in enumerate(rows):
        if row:
            spans = "".join(f'<tspan fill="{theme[colour]}">{keep_spaces(text)}</tspan>' for colour, text in row)
            lines.append(f'<text x="554" y="{top + number * 20:.1f}">{spans}</text>')
    lines += ["</g>", "</g>"]
    label = "ASCII portrait of Mónika Gácsi with contact details and GitHub statistics"
    return svg(width, height, label, "\n".join(lines))


# README

def tile_link(project):
    slug = project["slug"]
    alt = escape(f'{project["name"]}: {project["description"]}')
    return (f'<a href="{escape(project["link"])}"><picture>'
            f'<source media="(prefers-color-scheme: dark)" srcset="images/tile-{slug}-dark.svg">'
            f'<img src="images/tile-{slug}-light.svg" width="400" alt="{alt}"></picture></a>')


def fill(readme, projects):
    for section in SECTIONS:
        start, end = f"<!-- projects:{section}:start -->", f"<!-- projects:{section}:end -->"
        if readme.count(start) != 1 or readme.count(end) != 1 or readme.index(start) > readme.index(end):
            raise ProfileError(f"README.md needs the lines {start} and {end}, once each and in that order")
        before, rest = readme.split(start)
        after = rest.split(end)[1]
        tiles = "\n".join(tile_link(project) for project in projects if project["section"] == section)
        readme = f"{before}{start}\n<p>\n{tiles}\n</p>\n{end}{after}" if tiles else f"{before}{start}\n{end}{after}"
    return readme


def write(path, text):
    path.write_text(text, encoding="utf-8")


def build_page():
    projects = load_projects()
    readme = ROOT / "README.md"
    page = fill(readme.read_text(encoding="utf-8"), projects)
    images = {f"wave-{mode}.svg": wave(mode) for mode in THEMES}
    images |= {f'tile-{p["slug"]}-{mode}.svg': tile(p, mode) for p in projects for mode in THEMES}
    folder = ROOT / "images"
    folder.mkdir(exist_ok=True)
    for old in folder.glob("tile-*.svg"):
        if old.name not in images:
            old.unlink()
    for name, image in images.items():
        write(folder / name, image)
    write(readme, page)


def build_card():
    stats = summarise(ask_github(), datetime.date.today())
    cards = {mode: card(stats, mode) for mode in THEMES}
    for mode, image in cards.items():
        write(ROOT / f"{mode}_mode.svg", image)


def main():
    try:
        build_page()
        if "--stats" in sys.argv[1:]:
            build_card()
    except ProfileError as error:
        sys.exit(f"Stopped: {error}")


if __name__ == "__main__":
    main()
