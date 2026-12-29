import datetime
import json
import sys
import tempfile
import unittest
import xml.dom.minidom
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import build

PROJECT = {
    "slug": "demo", "name": "Demo", "section": "dev",
    "description": "Turns user stories into test cases you review",
    "tools": "Python", "link": "https://example.com/",
}
README = (
    "My own words\n<!-- projects:qa:start -->\nold\n<!-- projects:qa:end -->\n"
    "More words\n<!-- projects:dev:start -->\nold\n<!-- projects:dev:end -->\nThe end\n"
)


def github_user(**changes):
    def repo(name, stars=0, forks=0, fork=False, languages=None):
        edges = [{"size": s, "node": {"name": n}} for n, s in (languages or {}).items()]
        return {"name": name, "isFork": fork, "stargazerCount": stars, "forkCount": forks,
                "languages": {"edges": edges}}

    weeks = [{"contributionDays": [{"contributionCount": n}]} for n in [9] + [0] * 50 + [1, 60]]
    user = {
        "createdAt": "2020-12-27T19:41:21Z",
        "followers": {"totalCount": 7},
        "contributionsCollection": {
            "totalCommitContributions": 114,
            "restrictedContributionsCount": 157,
            "contributionCalendar": {"totalContributions": 287, "weeks": weeks},
        },
        "repositories": {"nodes": [
            repo("one", stars=1, forks=1, languages={"TypeScript": 50, "Svelte": 30}),
            repo("two", languages={"Python": 15, "CSS": 5}),
            repo("copied", stars=99, fork=True, languages={"Go": 900}),
        ]},
    }
    user.update(changes)
    return user


class Folder(unittest.TestCase):
    """Runs each test in an empty copy of the project layout."""

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        (self.root / "art").mkdir()
        (self.root / "images").mkdir()
        (self.root / "art/demo.txt").write_text(" @@ \n<&>\n")
        (self.root / "art/wave.txt").write_text("  ::\n@@@@\n")
        (self.root / "README.md").write_text(README)
        self.save([PROJECT])
        patch = mock.patch.object(build, "ROOT", self.root)
        patch.start()
        self.addCleanup(patch.stop)

    def save(self, projects):
        (self.root / "projects.json").write_text(json.dumps(projects))


class Projects(Folder):
    def assert_rejected(self, message, **changes):
        self.save([{**PROJECT, **changes}])
        with self.assertRaisesRegex(build.ProfileError, message):
            build.load_projects()

    def test_valid_project_loads(self):
        self.assertEqual(build.load_projects(), [PROJECT])

    def test_missing_drawing(self):
        self.assert_rejected("art/nope.txt", slug="nope")

    def test_unknown_section(self):
        self.assert_rejected("section", section="other")

    def test_missing_field(self):
        self.assert_rejected("link", link="")

    def test_text_too_long(self):
        self.assert_rejected("name", name="A name that is far too long")
        self.assert_rejected("description", description="word " * 20)
        self.assert_rejected("tools", tools="Python, " * 6)

    def test_drawing_too_big(self):
        (self.root / "art/demo.txt").write_text("@" * 65)
        self.assert_rejected("64")

    def test_same_slug_twice(self):
        self.save([PROJECT, PROJECT])
        with self.assertRaisesRegex(build.ProfileError, "twice"):
            build.load_projects()


class Pages(Folder):
    def test_only_text_between_markers_changes(self):
        page = build.fill(README, [PROJECT])
        self.assertTrue(page.startswith("My own words\n"))
        self.assertIn("\nMore words\n", page)
        self.assertTrue(page.endswith("\nThe end\n"))
        self.assertNotIn("old", page)
        self.assertEqual(build.fill(page, [PROJECT]), page)

    def test_projects_keep_list_order(self):
        page = build.fill(README, [{**PROJECT, "slug": "b"}, {**PROJECT, "slug": "a"}])
        self.assertLess(page.index("tile-b-"), page.index("tile-a-"))

    def test_missing_markers(self):
        with self.assertRaisesRegex(build.ProfileError, "projects:qa"):
            build.fill("no markers", [PROJECT])

    def test_special_characters_are_safe(self):
        project = {**PROJECT, "name": 'A "B" <C> & D', "link": "https://example.com/?a=1&b=2"}
        for mode in build.THEMES:
            xml.dom.minidom.parseString(build.tile(project, mode))
        page = build.fill(README, [project])
        self.assertIn("a=1&amp;b=2", page)
        self.assertNotIn("<C>", page)

    def test_removed_project_leaves_no_images(self):
        (self.root / "images/tile-gone-dark.svg").write_text("x")
        (self.root / "images/mine.png").write_text("x")
        build.build_page()
        names = {p.name for p in (self.root / "images").iterdir()}
        self.assertEqual(names, {"mine.png", "tile-demo-dark.svg", "tile-demo-light.svg",
                                 "wave-dark.svg", "wave-light.svg"})

    def test_wave_stops_for_reduced_motion(self):
        self.assertIn("prefers-reduced-motion", build.wave("dark"))


class Card(Folder):
    TODAY = datetime.date(2026, 12, 29)

    def test_numbers(self):
        stats = build.summarise(github_user(), self.TODAY)
        self.assertEqual(stats["repos"], 2)
        self.assertEqual((stats["stars"], stats["forks"]), (1, 1))
        self.assertEqual(stats["top_repo"], "one (1 ★)")
        self.assertEqual((stats["contributions"], stats["private"]), (287, 157))

    def test_languages_leave_out_svelte_and_forks(self):
        stats = build.summarise(github_user(), self.TODAY)
        self.assertEqual(stats["languages"], "TypeScript 50%, Python 15%, CSS 5%")

    def test_uptime(self):
        for today, expected in [((2026, 12, 26), "5 years, 11 months"), ((2026, 12, 27), "6 years"),
                                ((2027, 1, 27), "6 years, 1 month"), ((2021, 12, 27), "1 year")]:
            self.assertEqual(build.uptime("2020-12-27T19:41:21Z", datetime.date(*today)), expected)

    def test_chart_has_a_year_of_weeks(self):
        chart = build.summarise(github_user(), self.TODAY)["chart"]
        self.assertEqual(len(chart), 52)
        self.assertEqual(chart[-1], "█")
        self.assertEqual(chart[0], " ")

    def test_empty_account(self):
        empty = github_user(repositories={"nodes": []})
        empty["contributionsCollection"]["contributionCalendar"] = {"totalContributions": 0, "weeks": []}
        self.write_portraits()
        stats = build.summarise(empty, self.TODAY)
        xml.dom.minidom.parseString(build.card(stats, "dark"))

    def write_portraits(self):
        for mode in build.THEMES:
            (self.root / f"art/portrait-{mode}.txt").write_text("<@&>\n")

    def test_card_rows(self):
        self.write_portraits()
        stats = build.summarise(github_user(), self.TODAY)
        for mode in build.THEMES:
            image = build.card(stats, mode)
            xml.dom.minidom.parseString(image)
            for gone in ("PRs", "Issues", "Contributed", "Reviews"):
                self.assertNotIn(gone, image)

    def test_rows_line_up(self):
        for row in build.card_rows(build.summarise(github_user(), self.TODAY)):
            if row and row[0][0] != "chart":
                self.assertIn(len("".join(text for _, text in row)), (57, 58))

    def test_old_card_stays_when_github_fails(self):
        self.write_portraits()
        (self.root / "dark_mode.svg").write_text("old card")
        for output in ("", "not json", '{"data": {"user": null}}', '{"message": "Bad credentials"}'):
            answer = mock.Mock(returncode=0, stdout=output, stderr="")
            with mock.patch.object(build.subprocess, "run", return_value=answer):
                with self.assertRaises(build.ProfileError):
                    build.build_card()
        self.assertEqual((self.root / "dark_mode.svg").read_text(), "old card")


if __name__ == "__main__":
    unittest.main()
