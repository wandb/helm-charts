import json
import unittest
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[2]
SCHEMA_PATH = REPO_ROOT / "charts" / "operator-wandb" / "values.schema.json"


class OperatorMcpSchemaTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
        cls.mcp = cls.schema["properties"]["mcp-server"]["properties"]

    def test_dedicated_tool_profiles_are_exact(self) -> None:
        self.assertEqual(
            self.mcp["tools"]["properties"]["profile"]["enum"],
            ["auto", "models-only", "models-weave", "models-weave-agents"],
        )

    def test_tool_extensions_are_a_typed_unique_set(self) -> None:
        extensions = self.mcp["tools"]["properties"]["extensions"]
        self.assertEqual(extensions["type"], "array")
        self.assertTrue(extensions["uniqueItems"])
        self.assertEqual(
            extensions["items"]["enum"],
            ["agent-lens", "aria", "raw-graphql"],
        )
        for extension in ("aria", "agentLens"):
            self.assertEqual(
                self.mcp["tools"]["properties"][extension]["properties"]["baseUrl"],
                {"type": "string"},
            )

    def test_access_and_observability_are_typed(self) -> None:
        self.assertEqual(
            self.mcp["accessMode"]["enum"],
            ["read-write", "read-only"],
        )
        self.assertEqual(
            self.mcp["observability"]["properties"]["provider"]["enum"],
            ["none", "datadog-agent", "otel"],
        )
        self.assertEqual(
            self.mcp["observability"]["properties"]["privacy"]["enum"],
            ["off", "standard", "strict"],
        )

    def test_datadog_labels_are_bounded(self) -> None:
        datadog = self.mcp["observability"]["properties"]["datadog"]["properties"]
        for field in ("service", "env", "deploymentType"):
            self.assertEqual(
                datadog[field]["pattern"], "^(|[A-Za-z0-9][A-Za-z0-9._-]{0,62})$"
            )

    def test_trace_backend_mode_is_typed(self) -> None:
        self.assertEqual(
            self.mcp["traceBackend"]["properties"]["mode"]["enum"],
            ["auto", "disabled"],
        )

    def test_only_the_http_threshold_is_configurable(self) -> None:
        uvicorn = self.mcp["uvicorn"]
        self.assertFalse(uvicorn["additionalProperties"])
        self.assertEqual(set(uvicorn["properties"]), {"limitConcurrency"})
        limit = uvicorn["properties"]["limitConcurrency"]
        self.assertEqual(limit["type"], "integer")
        self.assertEqual((limit["minimum"], limit["maximum"]), (2, 1000))
        self.assertNotIn("default", limit)

    def test_replica_count_is_the_integer_one(self) -> None:
        self.assertEqual(self.mcp["replicaCount"], {"type": "integer", "const": 1})

    def test_image_digest_is_immutable_sha256_or_unset(self) -> None:
        self.assertEqual(
            self.mcp["image"]["properties"]["digest"]["pattern"],
            "^(|sha256:[a-f0-9]{64})$",
        )


if __name__ == "__main__":
    unittest.main()
