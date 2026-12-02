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
            "executor.install=true,global.extraEnv.GORILLA_TEST_GLOBAL_ENV=sentinel",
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

    def test_executor_otel_and_global_opt_out_env_from(self) -> None:
        executor = self.get_container(
            "Deployment", "wandb-executor-bc", "executor"
        )
        self.assertEqual(
            self.get_security_config_map_refs(executor).count(SECURITY_CONFIG_MAP),
            1,
        )

        otel_agent = self.get_container(
            "DaemonSet", "wandb-otel-daemonset", "daemonset"
        )
        otel_refs = self.get_security_config_map_refs(otel_agent)
        self.assertEqual(otel_refs.count(SECURITY_CONFIG_MAP), 1)
        self.assertFalse(any("{{" in name for name in otel_refs))

        mcp_server = self.get_container(
            "Deployment", "wandb-mcp-server", "mcp-server"
        )
        self.assertNotIn(
            SECURITY_CONFIG_MAP, self.get_security_config_map_refs(mcp_server)
        )
        self.assertNotIn(
            "GORILLA_TEST_GLOBAL_ENV",
            {entry["name"] for entry in mcp_server.get("env", [])},
        )


if __name__ == "__main__":
    unittest.main()
