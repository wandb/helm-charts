#!/usr/bin/env python3
"""Exercise Helm's upgrade/reuse-values path using its memory release driver.

Client dry-runs render real chart packages. The selected test cluster is used
only for API discovery; this test creates no application resources there.
"""

import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile


ROOT = Path(__file__).resolve().parents[2]
BASELINE_URL = (
    "https://github.com/wandb/helm-charts/releases/download/"
    "operator-wandb-0.45.4/operator-wandb-0.45.4.tgz"
)
BASELINE_SHA256 = "f3a3a9d599895a17e5da7070e80bf21e9e06ea17914125966f96cf6416cd766e"
SOURCE = "# Source: operator-wandb/charts/agent-pulse/"


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--kube-context", required=True)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as directory:
        work = Path(directory)
        package = work / "old.tgz"
        subprocess.run(
            ["curl", "--fail", "--location", "--silent", "--show-error",
             "--max-time", "60", "--output", str(package), BASELINE_URL], check=True,
        )
        assert hashlib.sha256(package.read_bytes()).hexdigest() == BASELINE_SHA256
        releases = work / "releases.json"
        releases.write_text("[]")
        environment = {
            **os.environ,
            "HELM_DRIVER": "memory",
            "HELM_MEMORY_DRIVER_DATA": str(releases),
            "HELM_NAMESPACE": "default",
        }

        def helm(*arguments: str, success: bool = True) -> dict:
            result = subprocess.run(
                ["helm", *arguments, "--kube-context", args.kube_context,
                 "--namespace", "default", "--dry-run=client", "--output", "json"],
                env=environment, capture_output=True, text=True,
            )
            if not success:
                assert result.returncode != 0, "Invalid upgrade unexpectedly rendered"
                assert "current chart defaults" in result.stderr, result.stderr
                assert "--reset-then-reuse-values" in result.stderr, result.stderr
                assert "--reset-values" not in result.stderr, result.stderr
                return {}
            assert result.returncode == 0, result.stderr
            return json.loads(result.stdout)

        old = helm("install", "lens-upgrade", str(package),
                   "--set", "global.host=https://customer.example")
        assert old["chart"]["metadata"]["version"] == "0.45.4"
        assert "agent-lens" not in old["chart"]["values"]
        old["info"]["status"] = "deployed"
        releases.write_text(json.dumps([old]))
        chart = str(ROOT / "charts/operator-wandb")
        for settings in ((), ("--set", "agent-lens.install=false")):
            upgraded = helm("upgrade", "lens-upgrade", chart, "--reuse-values", *settings)
            assert SOURCE not in upgraded["manifest"], "Upgrade unexpectedly installed Pulse"
            assert upgraded["config"]["global"]["host"] == "https://customer.example"

        enabled = (
            "--set", "agent-lens.install=true",
            "--set", "agent-pulse.image.tag=test-release",
            "--set", "agent-pulse.connectionSecret=lens-connections",
            "--set", "weave-trace.install=true",
        )
        helm("upgrade", "lens-upgrade", chart, "--reuse-values", *enabled, success=False)
        upgraded = helm("upgrade", "lens-upgrade", chart,
                        "--reset-then-reuse-values", *enabled)
        assert SOURCE in upgraded["manifest"], "Explicit enablement did not install Pulse"
        assert "name: agent-pulse" in upgraded["manifest"]
        assert upgraded["config"]["global"]["host"] == "https://customer.example"
        print("PASS: 0.45.4 reuse-values upgrade stays disabled; explicit enablement requires current defaults")


if __name__ == "__main__":
    main()
