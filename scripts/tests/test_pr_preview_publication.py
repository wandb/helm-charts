import unittest
from pathlib import Path

import yaml


WORKFLOWS = Path(__file__).resolve().parents[2] / ".github/workflows"


def read_workflow(filename: str) -> dict:
    # BaseLoader preserves the literal "on" key in GitHub Actions YAML.
    text = (WORKFLOWS / filename).read_text(encoding="utf-8")
    return yaml.load(text, Loader=yaml.BaseLoader)


class PrPreviewPublicationTest(unittest.TestCase):
    def test_preview_targets_only_main_and_the_mcp_stack_base(self) -> None:
        self.assertEqual(
            read_workflow("pr-release.yaml")["on"],
            {"pull_request": {"branches": ["main", "codex/mcp-chart-env-isolation"]}},
        )

    def test_both_publishers_queue_every_index_write(self) -> None:
        for filename in ("pr-release.yaml", "release.yaml"):
            with self.subTest(workflow=filename):
                self.assertEqual(
                    read_workflow(filename)["concurrency"],
                    {"group": "helm-chart-index", "queue": "max"},
                )


if __name__ == "__main__":
    unittest.main()
