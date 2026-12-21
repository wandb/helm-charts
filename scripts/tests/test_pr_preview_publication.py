import hashlib
import os
import subprocess
import tempfile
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


class PackagePreviewsTest(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.output = self.root / "output"
        self.env = dict(
            os.environ,
            PATH=f"{self.root}:{os.environ['PATH']}",
            GITHUB_OUTPUT=str(self.output),
            PR_NUMBER="12",
            GITHUB_SERVER_URL="https://github.com",
            GITHUB_REPOSITORY="org/charts",
        )
        for name in ("first", "second"):
            chart = self.root / name
            chart.mkdir()
            (chart / "Chart.yaml").write_text(
                f"apiVersion: v2\nname: {name}\nversion: 1.0.0\n"
            )
        for name, command in {
            "ct": 'echo "$CHANGED"',
            "curl": 'printf %s "$ARCHIVE"',
        }.items():
            stub = self.root / name
            stub.write_text(f"#!/bin/sh\n{command}\n")
            stub.chmod(0o755)

        self.git("init", "-q")
        self.git("commit", "-qm", "source", "--allow-empty")
        self.env["GITHUB_SHA"] = self.git("rev-parse", "HEAD")
        self.version = "1.0.0-PR12-" + self.git("rev-parse", "--short", "HEAD")
        self.tag = f"first-{self.version}"
        entry = {
            "version": self.version,
            "digest": hashlib.sha256(b"published").hexdigest(),
            "urls": [
                f"https://github.com/org/charts/releases/download/{self.tag}/{self.tag}.tgz"
            ],
        }
        (self.root / "index.yaml").write_text(
            yaml.safe_dump({"entries": {"first": [entry]}})
        )
        self.git("add", "index.yaml")
        self.git("commit", "-qm", "index")
        self.git("update-ref", "refs/remotes/origin/gh-pages", "HEAD")
        self.git("tag", self.tag, self.env["GITHUB_SHA"])

    def git(self, *args: str) -> str:
        return subprocess.check_output(
            [
                "git",
                "-c",
                "user.name=Test",
                "-c",
                "user.email=test@example.com",
                "-c",
                "commit.gpgSign=false",
                "-c",
                "tag.gpgSign=false",
                *args,
            ],
            cwd=self.root,
            text=True,
        ).strip()

    def package(self, changed="first", archive="published", *, fails=False) -> None:
        result = subprocess.run(
            [WORKFLOWS.parent / "scripts/package-pr-charts.sh"],
            cwd=self.root,
            env=dict(self.env, CHANGED=changed, ARCHIVE=archive),
            capture_output=True,
            text=True,
        )
        self.assertEqual(result.returncode != 0, fails, result.stderr)
        self.assertEqual(self.output.exists(), not fails)

    def test_no_chart_changes(self) -> None:
        self.package("")
        self.assertEqual(self.output.read_text(), "publish=false\n")

    def test_reuse_verified_preview(self) -> None:
        self.package()
        self.assertEqual(self.output.read_text(), "publish=false\n")

    def test_package_only_new_charts(self) -> None:
        self.package("first\nsecond")
        self.assertEqual(self.output.read_text(), "publish=true\n")
        packages = self.root / ".cr-release-packages"
        self.assertEqual(
            list(packages.iterdir()), [packages / f"second-{self.version}.tgz"]
        )

    def test_reject_failed_download_even_if_bytes_match(self) -> None:
        (self.root / "curl").write_text("#!/bin/sh\nprintf published\nexit 22\n")
        self.package(fails=True)

    def test_reject_mismatched_archive(self) -> None:
        self.package(archive="unexpected", fails=True)

    def test_reject_unindexed_tag(self) -> None:
        self.git("update-ref", "refs/remotes/origin/gh-pages", self.env["GITHUB_SHA"])
        self.package(fails=True)

    def test_reject_tag_for_different_commit(self) -> None:
        self.git("tag", "-f", self.tag, "HEAD")
        self.package(fails=True)


if __name__ == "__main__":
    unittest.main()
