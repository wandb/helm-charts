import subprocess
import unittest
from pathlib import Path

import yaml


REPO_ROOT = Path(__file__).resolve().parents[2]
SECURITY_CONFIG_MAP = "wandb-security-configmap"


class SecurityGlobalEnvFromTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        command = [
            "helm",
            "template",
            "wandb",
            "./charts/operator-wandb",
            "-f",
            "test-configs/operator-wandb/mcp-server.yaml",
            "--set",
            "executor.install=true,metric-observer.install=true,"
            "frontend.install=true,weave.install=true",
        ]
        result = subprocess.run(
            command,
            check=True,
            capture_output=True,
            cwd=REPO_ROOT,
            text=True,
            timeout=120,
        )
        cls.resources = [
            resource
            for resource in yaml.safe_load_all(result.stdout)
            if isinstance(resource, dict)
        ]

    def get_container(self, kind: str, workload: str, container_name: str) -> dict:
        for resource in self.resources:
            if resource.get("kind") != kind:
                continue
            if resource.get("metadata", {}).get("name") != workload:
                continue
            pod_spec = resource["spec"]["template"]["spec"]
            for container in pod_spec.get("containers", []):
                if container.get("name") == container_name:
                    return container
        self.fail(f"missing {kind} {workload} container {container_name}")

    def get_security_config_map_refs(self, container: dict) -> list[str]:
        return [
            source.get("configMapRef", {}).get("name")
            for source in container.get("envFrom") or []
            if "configMapRef" in source
        ]

    def test_only_selected_gorilla_services_import_security_config_map(self) -> None:
        executor = self.get_container(
            "Deployment", "wandb-executor-bc", "executor"
        )
        self.assertEqual(
            self.get_security_config_map_refs(executor).count(SECURITY_CONFIG_MAP),
            1,
        )

        metric_observer = self.get_container(
            "Deployment", "wandb-metric-observer", "metric-observer"
        )
        self.assertEqual(
            self.get_security_config_map_refs(metric_observer).count(
                SECURITY_CONFIG_MAP
            ),
            1,
        )

        frontend = self.get_container(
            "Deployment", "wandb-frontend", "frontend"
        )
        self.assertNotIn(
            SECURITY_CONFIG_MAP, self.get_security_config_map_refs(frontend)
        )
        weave = self.get_container(
            "Deployment", "wandb-weave-bc", "weave"
        )
        self.assertNotIn(SECURITY_CONFIG_MAP, self.get_security_config_map_refs(weave))


if __name__ == "__main__":
    unittest.main()
