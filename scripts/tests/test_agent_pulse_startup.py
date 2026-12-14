import subprocess
import unittest
from pathlib import Path

import yaml


ROOT = Path(__file__).resolve().parents[2]
SNAPSHOT = ROOT / "test-configs/operator-wandb/__snapshots__/agent-lens.snap"


class AgentPulseStartupTest(unittest.TestCase):
    def test_rollback_url_cannot_override_the_new_database(self) -> None:
        deployment = next(
            doc
            for doc in yaml.safe_load_all(SNAPSHOT.read_text())
            if doc and doc["kind"] == "Deployment"
            and doc["metadata"]["name"] == "chartsnap-agent-pulse"
        )
        containers = deployment["spec"]["template"]["spec"]["containers"]
        args = next(c["args"] for c in containers if c["name"] == "agent-pulse")
        self.assertEqual(args[-1], "/app/bin/agent-pulse-server")

        # Use printenv to tell whether the startup check lets the server run.
        command = [*args[:-1], "/usr/bin/printenv", "MYSQL_DATABASE"]
        env = {"MYSQL_DATABASE": "new"}
        started = subprocess.run(command, env=env, capture_output=True, text=True, check=True)
        self.assertEqual(started.stdout, "new\n")

        # Kubernetes includes the old URL when envFrom imports the rollback Secret.
        for url in ("mysql://user:test-password@mysql.invalid/old", ""):
            with self.subTest(url=url):
                env["DATABASE_URL"] = url
                blocked = subprocess.run(command, env=env, capture_output=True, text=True)
                self.assertNotEqual(blocked.returncode, 0)
                self.assertEqual(blocked.stdout, "")
                self.assertIn("DATABASE_URL", blocked.stderr)
                self.assertNotIn("test-password", blocked.stderr)
