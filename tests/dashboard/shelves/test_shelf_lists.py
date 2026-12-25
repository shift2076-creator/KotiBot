"""The extra categories of the media cards: which are asked for, how long an answer is kept, and that the page and
the server name the same ones."""
import json
import subprocess
import unittest
from pathlib import Path

from subsystems.media.shelf_lists import ShelfLists, wanted_lists
from subsystems.security.dashboard_home import CATEGORIES

ROOT = Path(__file__).resolve().parents[3]


class Broken(Exception):
    reason = "network"


class ShelfListsTests(unittest.TestCase):
    def test_only_known_names_are_asked_for(self):
        self.assertEqual(wanted_lists("most,fav,../x,most", ("fav", "most", "top")), ("fav", "most"))
        self.assertEqual(wanted_lists(None, ("fav",)), ())

    def test_an_answer_and_a_failure_are_both_kept_for_a_while(self):
        now, calls, noted = [0.0], [], []
        lists = ShelfLists(lambda: now[0], 30, (Broken,), noted.append)
        answers = [["a"], Broken(), ["b"]]

        def fetch():
            calls.append(now[0])
            answer = answers.pop(0)
            if isinstance(answer, Exception):
                raise answer
            return answer

        self.assertEqual(lists.get("ann", "fav", fetch), ["a"])
        now[0] = 10
        self.assertEqual(lists.get("ann", "fav", fetch), ["a"])
        now[0] = 40
        self.assertEqual(lists.get("ann", "fav", fetch), ["a"])
        now[0] = 50
        self.assertEqual(lists.get("ann", "fav", fetch), ["a"])
        now[0] = 80
        self.assertEqual(lists.get("ann", "fav", fetch), ["b"])
        self.assertEqual((calls, noted), ([0.0, 40, 80], ["network"]))

    def test_the_page_and_the_server_name_the_same_categories(self):
        source = (ROOT / "static/js/dashboard-home-prefs.js").read_text(encoding="utf-8")
        script = ("const vm=require('vm');const window={};const document={querySelectorAll:()=>[]};"
                  f"vm.runInContext({json.dumps(source)},vm.createContext({{window,document}}));"
                  "console.log(JSON.stringify(Object.fromEntries(Object.keys("
                  + json.dumps({card: 0 for card in CATEGORIES})
                  + ").map(c=>[c,window.dashboardHomePrefs.categories(c).map(e=>e[0])]))))")
        found = subprocess.run(["node", "-e", script], capture_output=True, text=True, check=True).stdout

        self.assertEqual(json.loads(found), {card: list(names) for card, names in CATEGORIES.items()})


if __name__ == "__main__":
    unittest.main()
