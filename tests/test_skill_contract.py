import re
import shlex
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILL_DIR = ROOT / "skills" / "always-learning"
SKILL = SKILL_DIR / "SKILL.md"


def repository_text():
    files = [ROOT / "README.md", *SKILL_DIR.rglob("*")]
    return "\n".join(path.read_text(encoding="utf-8") for path in files
                     if path.suffix in {".md", ".py", ".yaml", ".yml"} and path.is_file())


class SkillContractTests(unittest.TestCase):
    def test_public_package_is_complete(self):
        expected = {
            ROOT / "README.md",
            SKILL,
            SKILL_DIR / "agents" / "openai.yaml",
            SKILL_DIR / "references" / "subject-management.md",
            SKILL_DIR / "references" / "teaching-loop.md",
            SKILL_DIR / "references" / "english.md",
            SKILL_DIR / "scripts" / "state.py",
        }
        missing = [
            str(path.relative_to(ROOT)) for path in expected if not path.is_file()
        ]
        self.assertEqual(missing, [])

    def test_frontmatter_matches_the_skill_directory(self):
        text = SKILL.read_text()
        self.assertTrue(text.startswith("---\n"))
        frontmatter = text.split("---", 2)[1]
        self.assertRegex(frontmatter, r"(?m)^name: always-learning$")
        description = re.search(r"(?m)^description: (.+)$", frontmatter)
        self.assertIsNotNone(description)
        self.assertIn("start of every user turn", description.group(1))

    def test_always_loaded_entrypoint_stays_short(self):
        body = SKILL.read_text().split("---", 2)[2]
        words = re.findall(r"\b[\w'-]+\b", body)
        self.assertLessEqual(len(words), 220)

    def test_references_are_linked_and_exist(self):
        text = SKILL.read_text()
        links = re.findall(r"\((references/[^)]+\.md)\)", text)
        self.assertEqual(
            set(links),
            {
                "references/subject-management.md",
                "references/teaching-loop.md",
                "references/english.md",
            },
        )
        self.assertTrue(all((SKILL_DIR / link).is_file() for link in links))

    def test_openai_metadata_allows_implicit_invocation(self):
        metadata = (SKILL_DIR / "agents" / "openai.yaml").read_text()
        self.assertIn("allow_implicit_invocation: true", metadata)
        self.assertIn("$always-learning", metadata)

    def test_repository_copy_is_english(self):
        self.assertIsNone(re.search(r"[\u0400-\u04FF]", repository_text()))

    def test_repository_has_no_scaffold_placeholders(self):
        self.assertIsNone(re.search(r"\b(TODO|TBD|FIXME)\b", repository_text()))

    def test_readme_installs_complete_collection_globally_for_codex(self):
        readme = (ROOT / "README.md").read_text()
        commands = [shlex.split(line) for line in readme.splitlines() if line.startswith("npx ")]
        installations = [args for args in commands if args[2:4] == ["add", "drveles/teach-me"]]
        self.assertEqual(len(installations), 1)
        args = installations[0]
        self.assertEqual(args[args.index("--skill") + 1], "*")
        self.assertIn("-g", args)
        self.assertEqual(args[args.index("-a") + 1], "codex")

    def test_readme_describes_the_project_and_its_current_foundation(self):
        readme = (ROOT / "README.md").read_text()
        self.assertTrue(readme.startswith("# Teach Me\n"))
        self.assertIn("Make It Stick", readme)
        self.assertIn("## Skills", readme)
        self.assertIn("always-learning", readme)


if __name__ == "__main__":
    unittest.main()
