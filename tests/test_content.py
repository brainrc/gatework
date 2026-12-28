"""What Gatework ships: the namespaced skills and agents (the unprefixed aliases went in 0.8.0), the
plugin manifests and the trigger evals."""
import json
import re
import shutil
import tempfile
import tomllib
import unittest
from pathlib import Path

from helpers import ROOT, brainrc
import importlib.util

_spec = importlib.util.spec_from_file_location("gatework_validator", ROOT / "validator.py")
VALIDATOR = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(VALIDATOR)

REMOVED_SKILLS = ("work", "review", "plan")  # aliases removed in 0.6.1
USER_INVOKED = ("work", "review", "plan")  # slash commands: take $ARGUMENTS
MOVED_TO_PACKS = ("go-service", "db-migrations", "terraform", "aws", "kubernetes", "gitops", "containers")
KNOWLEDGE = ("observability", "scripting")  # auto-triggered domain skills
ARGUMENT_HINTS = {
    "work": "<gh:42 | jira:PROJ-7 | issue URL | local:path.md | free text | --campaign <epic|query> "
            "| --next [github|jira|local:<dir>]> "
            "[--local] [--batch-size N] [--dry-run] [--shape playbook|ordered] [--auto] "
            "[--budget tokens=N,usd=X,minutes=N]",
    "review": "[extra focus]",
    "plan": "<topic> [--web] [--dry-run] [--oneshot] [--local]",
}
TRIGGER_STARTS = {
    "observability": "Monitoring and alerting as code",
    "scripting": "Python and Bash operational tooling",
}
SKILLS, AGENTS = ROOT / "skills", ROOT / "agents"


def meta(name: str) -> dict:
    path = SKILLS / name / "SKILL.md"
    return brainrc.frontmatter(path) if path.is_file() else {}


def body(name: str) -> str:
    path = SKILLS / name / "SKILL.md"
    return path.read_text().split("\n---\n", 1)[-1] if path.is_file() else ""


def agent(name: str) -> dict:
    return brainrc.frontmatter(AGENTS / f"{name}.md")


class PackTest(unittest.TestCase):
    def test_the_pack_is_self_contained(self):
        for p in ROOT.rglob("*"):
            if p.is_symlink():
                with self.subTest(link=str(p.relative_to(ROOT))):
                    self.assertTrue(p.resolve().is_relative_to(ROOT), "a link that leaves the pack breaks a clone")
        meta_ = brainrc.load_pack(ROOT, "gatework").meta
        self.assertEqual((meta_["id"], meta_["validator"]), ("brainrc/gatework", "validator.py"))


class SkillsTest(unittest.TestCase):
    def test_namespaced_skills_exist_with_matching_name(self):
        for n in REMOVED_SKILLS:
            with self.subTest(skill=n):
                self.assertEqual(meta(f"brainrc-{n}").get("name"), f"brainrc-{n}")
                self.assertFalse((SKILLS / n).exists(), f"skills/{n} was removed in 0.6.1")

    def test_user_invoked_skills_keep_hint_and_flag(self):
        for n in USER_INVOKED:
            with self.subTest(skill=n):
                m = meta(f"brainrc-{n}")
                self.assertEqual(m.get("argument-hint"), ARGUMENT_HINTS[n])
                self.assertEqual(m.get("disable-model-invocation"), "true")
                self.assertIn("$ARGUMENTS", body(f"brainrc-{n}"))

    def test_knowledge_skills_keep_trigger_description_and_stay_auto_triggerable(self):
        for n in KNOWLEDGE:
            with self.subTest(skill=n):
                m = meta(f"brainrc-{n}")
                self.assertTrue(m.get("description", "").startswith(TRIGGER_STARTS[n]), m.get("description"))
                self.assertNotIn("disable-model-invocation", m)

    def test_the_stack_skills_moved_to_brainrc_packs_are_gone(self):
        """#318: brainrc/go, brainrc/terraform-aws and brainrc/kubernetes ship these now."""
        for n in MOVED_TO_PACKS:
            with self.subTest(skill=n):
                self.assertFalse((SKILLS / f"brainrc-{n}").exists())
                self.assertFalse((SKILLS / n).exists())

    def test_skills_taking_arguments_are_user_invoked(self):
        """Codex skips commands that use $ARGUMENTS, so they ship as user-invoked skills."""
        found = 0
        for skill in sorted(SKILLS.glob("*/SKILL.md")):
            if "$ARGUMENTS" not in skill.read_text():
                continue
            found += 1
            with self.subTest(skill=skill.parent.name):
                m = brainrc.frontmatter(skill)
                self.assertEqual(m.get("disable-model-invocation"), "true")
                self.assertTrue(m.get("argument-hint"))
        self.assertGreaterEqual(found, len(USER_INVOKED))

    def test_the_old_names_are_gone_and_each_new_one_ships(self):
        """Gatework 0.8.0 dropped the unprefixed aliases; validator.py names their replacements."""
        self.assertEqual([d.name for d in SKILLS.iterdir() if d.is_dir() and not d.name.startswith("brainrc-")], [])
        for old, new in VALIDATOR.RENAMED_SKILLS.items():
            with self.subTest(skill=old):
                self.assertFalse((SKILLS / old).exists())
                if new.removeprefix("brainrc-") not in MOVED_TO_PACKS:  # those ship in brainrc/packs
                    self.assertEqual(meta(new)["name"], new)
        for name in ("brainrc-work", "brainrc-plan", "brainrc-gatework-approve", "brainrc-gatework-resume"):
            with self.subTest(skill=name):
                text = (SKILLS / name / "SKILL.md").read_text()
                self.assertIn("`brainrc-gatework` skill", text)
                self.assertNotIn("`spec-agent` skill", text)

    def test_no_skill_or_agent_points_at_a_removed_name(self):
        """A model told to read `the spec-agent skill` or run `/spec-status` would look for something
        0.8.0 removed. The engine may say it was formerly named spec-agent, and the worktree folder
        under $TMPDIR keeps that name."""
        old = "|".join(re.escape(n) for n in [*VALIDATOR.RENAMED_SKILLS, *VALIDATOR.RENAMED_AGENTS])
        allowed = ("# Gatework (spec-agent)", "the skill formerly named `spec-agent`", "/tmp}/spec-agent/")
        for f in sorted([*SKILLS.rglob("*.md"), *AGENTS.glob("*.md")]):
            text = f.read_text()
            for a in allowed:
                text = text.replace(a, "")
            with self.subTest(file=str(f.relative_to(ROOT))):
                self.assertNotRegex(text, rf"(?<![\w-])(spec-agent|/spec-(status|approve|resume)|`({old})`)(?![\w-])")

    def test_connectors_document_create(self):
        for name in ("brainrc-ticket-local", "brainrc-ticket-github"):
            text = (SKILLS / name / "SKILL.md").read_text()
            self.assertRegex(text, r"(?m)^## create\b", name)
            self.assertRegex(text, r"Implements the ticket connector interface:.*`create`", name)
        contract = (SKILLS / "brainrc-gatework/references/connectors.md").read_text()
        self.assertRegex(contract, r"\| `create` \| no \| outward \| after an approved Ticket gate \|")


class UnslopSplitTest(unittest.TestCase):
    SKILL = SKILLS / "brainrc-unslop"

    def test_no_rule_line_was_lost(self):
        text = "\n".join(p.read_text() for p in sorted(self.SKILL.rglob("*.md")))
        for line in (ROOT / "tests/fixtures/unslop-rules.txt").read_text().splitlines():
            with self.subTest(line=line[:60]):
                self.assertIn(line, text)

    def test_skill_md_is_short_and_links_its_references(self):
        text = (self.SKILL / "SKILL.md").read_text()
        self.assertLess(len(text), 6000)
        for ref in ("structure.md", "clarity.md", "change-prose.md"):
            self.assertIn(f"references/{ref}", text)
        self.assertLessEqual(brainrc.estimate_tokens(meta("brainrc-unslop")["description"]), 60)


OLD_AGENTS = tuple(VALIDATOR.RENAMED_AGENTS)


class AgentsTest(unittest.TestCase):
    def test_every_agent_is_prefixed(self):
        for f in AGENTS.glob("*.md"):
            with self.subTest(agent=f.stem):
                self.assertTrue(f.stem.startswith("brainrc-"))
                self.assertEqual(agent(f.stem).get("name"), f.stem)
        for n in OLD_AGENTS:
            with self.subTest(agent=n):
                self.assertFalse((AGENTS / f"{n}.md").exists())
                self.assertEqual(agent(f"brainrc-{n}").get("name"), f"brainrc-{n}")

    def test_the_engine_dispatches_the_new_names(self):
        text = (SKILLS / "brainrc-gatework/SKILL.md").read_text()
        for n in OLD_AGENTS:
            with self.subTest(agent=n):
                self.assertIn(f"[roles/brainrc-{n}.md](roles/brainrc-{n}.md)", text)
                self.assertNotIn(f"(roles/{n}.md)", text)

    def test_role_lookup_order(self):
        text = (SKILLS / "brainrc-gatework/SKILL.md").read_text()
        self.assertLess(text.index("gatework:<role>"), text.index("brainrc:<role>"))
        self.assertLess(text.index("brainrc:<role>"), text.index("ai-config:<role>"))


class PluginInstallTest(unittest.TestCase):
    """Codex (through .claude-plugin/) and Antigravity (root plugin.json) find the skills."""

    def setUp(self):
        # Codex's install copy drops symlinks; copy the repo the same way.
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp)
        self.copy = tmp / "plugin"
        shutil.copytree(ROOT, self.copy, symlinks=True, ignore=shutil.ignore_patterns(".git", "__pycache__"))
        for link in [p for p in self.copy.rglob("*") if p.is_symlink()]:
            link.unlink()
        self.expected = {p.parent.name for p in SKILLS.glob("*/SKILL.md")}

    def found(self, paths) -> set[str]:
        paths = [paths] if isinstance(paths, str) else paths
        return {s.parent.name for d in paths for s in (self.copy / d).glob("*/SKILL.md")}

    def test_codex_reads_one_skills_dir_from_the_claude_manifest(self):
        manifest = json.loads((self.copy / ".claude-plugin/plugin.json").read_text())
        self.assertEqual(manifest["name"], "gatework")
        self.assertIsInstance(manifest["skills"], str)  # the form Codex documents
        self.assertTrue(manifest["skills"].startswith("./"))
        self.assertEqual(self.found(manifest["skills"]), self.expected)

    def test_antigravity_reads_skills_at_the_root(self):
        manifest = json.loads((self.copy / "plugin.json").read_text())
        self.assertEqual(manifest, {"name": "gatework"})  # its schema rejects other keys
        self.assertEqual(self.found("skills"), self.expected)

    def test_the_engine_finds_its_roles_without_the_roles_link(self):
        engine = self.copy / "skills/brainrc-gatework"
        self.assertFalse((engine / "roles").exists())
        self.assertIn("../../agents/<role>.md", (engine / "SKILL.md").read_text())
        for role in AGENTS.glob("brainrc-*.md"):
            self.assertTrue((engine / "../../agents" / role.name).is_file(), role.name)


def domain_skills() -> set[str]:
    text = (SKILLS / "brainrc-gatework/SKILL.md").read_text()
    table = text.split("## Domains", 1)[1].split("\n## ", 1)[0]
    return set(re.findall(r"\[([a-z0-9-]+)\]\(\.\./\1/SKILL\.md\)", table))


class TriggerCasesTest(unittest.TestCase):
    def test_deliver_and_state_agree_on_gate_approvals(self):
        skill = body("brainrc-gatework")
        deliver = skill[skill.index("## Deliver stage"):skill.index("## Auto mode")]
        step2 = deliver[deliver.index("\n2. "):deliver.index("\n3. ")]
        self.assertIn("brainrc gate approve", step2)
        self.assertLess(step2.index("brainrc gate approve"), step2.index("Push the branch"))
        state = (SKILLS / "brainrc-gatework/references/state.md").read_text()
        self.assertRegex(state, r"\| `approvals` \| Written only by `brainrc gate approve`")

    def test_a_low_risk_fix_pushes_only_while_the_diff_stays_low(self):
        # brainrc #421: a low-risk fix push re-grades the diff behind its Push gate and logs each push.
        watch = (SKILLS / "brainrc-gatework/references/watch.md").read_text()
        fixes = watch[watch.index("## Low-risk fixes"):watch.index("## Merged or closed")]
        # Gatework #35 review: the Push gate stays; check-fix checks the fix, and the engine pushes.
        self.assertIn("still waits for an approved Push\ngate", fixes)
        self.assertIn("run_gates.py check-fix <branch> --base <base> --state <state.json>", fixes)
        self.assertIn("It pushes nothing", fixes)
        self.assertIn("run it\nyourself, so the guard sees the push", fixes)
        self.assertIn("never the worktree's copy", fixes)
        self.assertIn("brainrc #490", fixes)
        skill = body("brainrc-gatework")
        self.assertIn("§ Low-risk fixes", skill)
        self.assertIn("still waits for its Push gate", skill)
        sizing = (SKILLS / "brainrc-gatework/references/sizing.md").read_text()
        self.assertIn("an empty change is never\nlow", sizing)
        self.assertIn("`--floor`", sizing)
        self.assertIn("from `unknown` to\n`high` counts as rising", sizing)

    def test_a_review_sees_proof_only_and_high_risk_gets_two(self):
        # brainrc #434: no implementer narrative in a reviewer's dispatch; two reviews on high risk.
        handoff = (SKILLS / "brainrc-gatework/references/handoff.md").read_text()
        proof = handoff[handoff.index("**A reviewer's dispatch is proof only.**"):]
        proof = proof[:proof.index("\n\n")]
        self.assertIn("no `log.md`, no other handoff", proof)
        reviewer = (AGENTS / "brainrc-code-reviewer.md").read_text()
        self.assertIn("don't\nread `log.md`", reviewer)
        skill = body("brainrc-gatework")
        self.assertIn("add a second, independent `brainrc-code-reviewer`", skill)
        # Gatework #35 review: graded on the diff, and never in the engine's own context.
        self.assertIn("First grade the diff", skill)
        self.assertIn("never in the engine's own context", skill)
        self.assertIn("a Deliver gate whose risk is high or rose", skill)

    def test_a_high_risk_deliver_lists_its_blast_radius(self):
        # brainrc #435
        skill = body("brainrc-gatework")
        deliver = skill[skill.index("## Deliver stage"):skill.index("## Auto mode")]
        self.assertLess(deliver.index("brainrc-blast-radius"), deliver.index("Present the Deliver gate"))
        self.assertIn("not checked", body("brainrc-blast-radius"))

    def test_the_optional_pstack_bridge_stays_conditional(self):
        bridge = (SKILLS / "brainrc-gatework/references/pstack.md").read_text()
        self.assertIn("never invokes `brainrc-pstack-poteto-mode`", bridge)
        self.assertIn("brainrc-pstack-blast-radius", bridge)
        self.assertIn("brainrc-blast-radius", bridge)
        skill = body("brainrc-gatework")
        self.assertIn("references/pstack.md", skill)
        self.assertIn("brainrc-pstack-interrogate", skill)
        self.assertIn("never replaces `brainrc-code-reviewer`", skill)
        self.assertIn("Never invoke `brainrc-pstack-poteto-mode`", skill)
        self.assertIn("Do not also run `brainrc-pstack-blast-radius`", skill)
        lifecycle = (SKILLS / "brainrc-gatework/references/lifecycle.md").read_text()
        plan = lifecycle[lifecycle.index("**2 · plan**"):lifecycle.index("**3 · implement**")]
        self.assertIn("brainrc-pstack-architect", plan)
        self.assertIn("brainrc-pstack-arena", plan)
        self.assertIn("Output stays `plan.md`", plan)
        verify = lifecycle[lifecycle.index("**4 · verify**"):lifecycle.index("**5 · document**")]
        self.assertIn("brainrc-pstack-principle-prove-it-works", verify)
        self.assertIn("Write only `verify.md`", verify)
        architect = (AGENTS / "brainrc-architect.md").read_text()
        self.assertIn("brainrc-pstack-architect", architect)
        self.assertIn("brainrc-pstack-arena", architect)
        verifier = (AGENTS / "brainrc-verifier.md").read_text()
        self.assertIn("brainrc-pstack-principle-prove-it-works", verifier)
        self.assertIn("Write only `verify.md`", verifier)
        retro = skill[skill.index("## Deliver stage"):skill.index("## Auto mode")]
        self.assertIn("brainrc-pstack-create-verification-skill", retro)

    def test_every_domain_skill_has_a_positive_and_a_negative_trigger(self):
        cases = tomllib.loads((ROOT / "evals/triggers.toml").read_text())["case"]
        skills = domain_skills()
        self.assertGreaterEqual(len(skills), 3)
        for skill in sorted(skills):
            with self.subTest(skill=skill):
                self.assertTrue(any(skill in c.get("expect", []) for c in cases), "no positive case")
                self.assertTrue(any(skill in c.get("forbid", []) for c in cases), "no negative case")

    def test_cases_name_skills_that_exist(self):
        names = {p.parent.name for p in SKILLS.glob("*/SKILL.md")}
        for case in tomllib.loads((ROOT / "evals/triggers.toml").read_text())["case"]:
            for name in case.get("expect", []) + case.get("forbid", []):
                with self.subTest(skill=name):
                    self.assertIn(name, names)


if __name__ == "__main__":
    unittest.main()
