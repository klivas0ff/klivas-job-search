import json
import os
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def run(role: str, code: str) -> str:
    env = dict(os.environ, SCOUT_ROLE=role, PYTHONPATH=str(ROOT))
    r = subprocess.run([sys.executable, "-c", code], env=env, capture_output=True, text=True, cwd=ROOT)
    if r.returncode:
        raise AssertionError(r.stderr)
    return r.stdout.strip()


FAMILY = ("from claude_scout.runner.run_ats import qa_family as f;import json,sys;"
          "print(json.dumps([bool(f(t)) for t in json.loads(sys.argv[1])]))")


class RoleSwitch(unittest.TestCase):
    TITLES = ["Senior Product Manager", "Project Manager (IT)", "Head of Product", "Продакт-менеджер", "Менеджер проекту",
              "Technical Program Manager", "Product Marketing Manager", "Construction Project Manager", "QA Engineer",
              "Account Manager", "Software Engineer", "Scrum Master", "Produktmanager (m/w/d)", "Delivery Manager"]

    def family(self, role):
        code = FAMILY.replace("sys.argv[1]", repr(json.dumps(self.TITLES)))
        return json.loads(run(role, code))

    def test_pm_role_keeps_managers_and_drops_neighbours(self):
        got = dict(zip(self.TITLES, self.family("pm")))
        for t in ("Senior Product Manager", "Project Manager (IT)", "Head of Product", "Продакт-менеджер", "Менеджер проекту",
                  "Technical Program Manager", "Scrum Master", "Produktmanager (m/w/d)", "Delivery Manager"):
            self.assertTrue(got[t], t)
        for t in ("Product Marketing Manager", "Construction Project Manager", "QA Engineer", "Account Manager", "Software Engineer"):
            self.assertFalse(got[t], t)

    def test_product_and_project_packs_split(self):
        prod = dict(zip(self.TITLES, self.family("pm_product")))
        proj = dict(zip(self.TITLES, self.family("pm_project")))
        self.assertTrue(prod["Senior Product Manager"] and not prod["Project Manager (IT)"])
        self.assertTrue(proj["Project Manager (IT)"] and not proj["Senior Product Manager"])

    def test_default_is_still_qa(self):
        got = dict(zip(self.TITLES, self.family("qa")))
        self.assertTrue(got["QA Engineer"])
        self.assertFalse(got["Senior Product Manager"])

    def test_pm_decision_has_no_qa_only_rules(self):
        code = ("from claude_scout.core.contracts import Document;from claude_scout.policy.decide import decide;"
                "d=decide(Document('https://x.example/1','Senior Product Manager','Acme','Warsaw, Poland',"
                "'Remote in Poland. You will own the roadmap, run discovery and work with stakeholders. Experience with test automation is a plus.',"
                "'job','greenhouse:acme',{'workplace':'remote'}));print(d.code)")
        self.assertTrue(run("pm", code).startswith("accepted"))

    def test_level_words_work_for_managers(self):
        code = ("from claude_scout.core.contracts import Document;from claude_scout.policy.decide import decide;import json,sys;"
                "T=json.loads(sys.argv[1]);print(json.dumps([decide(Document('https://x.example/'+str(i),t,'Acme','Warsaw, Poland',"
                "'Remote in Poland. Own the roadmap and work with stakeholders.','job','greenhouse:acme',{'workplace':'remote'})).code for i,t in enumerate(T)]))")
        titles = ["Junior Project Manager", "Associate Product Manager", "Mid-level Product Manager", "Senior Product Manager",
                  "Associate Director of Product", "Product Manager"]
        got = json.loads(run("pm", code.replace("sys.argv[1]", repr(json.dumps(titles)))))
        self.assertEqual(got[0], "rejected:level_junior")
        self.assertEqual(got[1], "rejected:level_junior")
        self.assertTrue(got[2].startswith("accepted"))   # pm packs allow mid level, set reject_middle=true to drop it
        self.assertTrue(got[3].startswith("accepted"))
        self.assertTrue(got[4].startswith("accepted"))
        self.assertTrue(got[5].startswith("accepted"))

    def test_unknown_role_fails_loudly(self):
        env = dict(os.environ, SCOUT_ROLE="nope", PYTHONPATH=str(ROOT))
        r = subprocess.run([sys.executable, "-c", "import claude_scout.policy.role"], env=env, capture_output=True, text=True, cwd=ROOT)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("unknown SCOUT_ROLE", r.stderr)

    def test_every_pack_loads(self):
        for p in sorted((ROOT / "roles").glob("pm*.json")):
            self.assertEqual(run(p.stem, "from claude_scout.policy.role import ACTIVE as R;print(R.id)"), p.stem)


if __name__ == "__main__":
    unittest.main()
