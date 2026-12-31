#!/usr/bin/env python3
"""Render all sibling charts: isolated Lens suites cannot detect shared-map mutation."""

import json
from pathlib import Path
import re
import subprocess
import tempfile


CHART = Path(__file__).resolve().parents[2] / "charts/operator-wandb"
LENS_SERVICES = (
    "agent-pulse", "agent-pulse-tag-scoring-worker", "weave-insights-worker",
    "weave-insights-cluster", "weave-insights-cluster-worker",
)


def render(settings: dict) -> str:
    with tempfile.TemporaryDirectory() as directory:
        values = Path(directory) / "values.json"
        values.write_text(json.dumps(settings))
        result = subprocess.run(
            ["helm", "template", "customer-a", str(CHART), "--values", str(values)],
            text=True, capture_output=True,
        )
    assert result.returncode == 0, result.stderr
    return result.stdout


def env_entries(document: str, name: str) -> list[str]:
    return [entry for _, entry in re.findall(
        rf"(?m)^( +)- name: {re.escape(name)}\n((?:\1 +[^\n]*\n)*)", document,
    )]


def env_entry(document: str, name: str) -> str:
    entries = env_entries(document, name)
    assert len(entries) == 1, (name, entries)
    return entries[0]


def check_lens(settings: dict, expected: dict[str, tuple[str, ...]], absent: tuple[str, ...] = ()):
    documents = render(settings).split("\n---\n")
    for service in services:
        source = f"# Source: operator-wandb/charts/{service}/templates/"
        workload = "cronjob.yaml" if service == "weave-insights-cluster" else "deployment.yaml"
        matches = [document for document in documents if source + workload in document]
        assert len(matches) == 1, service
        for name, fragments in expected.items():
            entry = env_entry(matches[0], name)
            assert all(fragment in entry for fragment in fragments), (service, name, entry)
            assert not ("secretKeyRef:" in entry and "fieldRef:" in entry), (service, entry)
        for name in absent:
            assert f"- name: {name}\n" not in matches[0], (service, name)


# Match the aliases present at each level of the rollout stack, including the CronJob.
aliases = re.findall(r"^    alias: (.+)$", (CHART / "Chart.yaml").read_text(), re.MULTILINE)
services = [service for service in LENS_SERVICES if service in aliases]
assert "weave-insights-worker" in services
settings = {
    "agent-lens": {"install": True},
    "weave-trace": {"install": True},
    "global": {"mysql": {"agentLens": {"connectionSecret": "lens-connections"}},
               "kafka": {"brokerHost": "kafka.example"}},
}
for service in services:
    settings[service] = {"image": {"tag": "test-release"}, "env": {}}
for service in ("agent-pulse-tag-scoring-worker", "weave-insights-worker", "weave-insights-cluster-worker"):
    if service in services:
        settings[service]["env"]["SERVERLESS_INFERENCE_BASE_URL"] = "https://inference.example/v1"
settings["weave-insights-worker"]["env"].update(
    EMBEDDING_BASE_URL="http://embedding:8080/v1", EMBEDDING_MODEL="test-model",
)

check_lens(settings, {}, ("DD_AGENT_HOST", "PRIVATE_GLOBAL_CREDENTIAL"))

# Rendering non-opt-out siblings must not combine these references in the shared input.
settings["global"]["env"] = {
    "DD_AGENT_HOST": {"valueFrom": {"secretKeyRef": {"name": "telemetry", "key": "host"}}},
    "DD_ENV": "selected-env", "PRIVATE_GLOBAL_CREDENTIAL": "must-not-inherit",
}
settings["global"]["extraEnv"] = {
    "DD_AGENT_HOST": {"valueFrom": {"fieldRef": {"fieldPath": "status.hostIP"}}},
    "DD_ENV": "ignored-env",
}
check_lens(settings, {
    "DD_AGENT_HOST": ("secretKeyRef:", "name: telemetry", "key: host"),
    "DD_ENV": ("value: selected-env",),
}, ("PRIVATE_GLOBAL_CREDENTIAL",))

settings["global"]["env"]["DD_ENV"] = False
settings["global"]["env"]["OTEL_TRACES_SAMPLER_ARG"] = 0
settings["global"]["extraEnv"]["OTEL_TRACES_SAMPLER_ARG"] = 1
check_lens(settings, {"DD_ENV": ('value: "false"',), "OTEL_TRACES_SAMPLER_ARG": ('value: "0"',)})

for service in services:
    settings[service]["env"]["DD_ENV"] = "local-env"
check_lens(settings, {"DD_ENV": ('value: "local-env"',)})

# Ordinary services retain container > service > extraEnv > global precedence.
ordinary = {
    "global": {"env": {"ENV_PRECEDENCE_TEST": "global"},
               "extraEnv": {"ENV_PRECEDENCE_TEST": "global-extra"}},
    "app": {"env": {"ENV_PRECEDENCE_TEST": "service"},
            "containers": {"app": {"env": {"ENV_PRECEDENCE_TEST": "container"}}}},
    "console": {"env": {"ENV_PRECEDENCE_TEST": "service"}},
    "parquet": {"extraEnv": {"ENV_PRECEDENCE_TEST": "service-extra"}},
}
documents = render(ordinary).split("\n---\n")
for service, value in (("app", "container"), ("console", "service"),
                       ("parquet", "service-extra"), ("weave", "global")):
    document = next(document for document in documents
                    if f"# Source: operator-wandb/charts/{service}/templates/deployment.yaml" in document)
    # Gorilla's init-db container inherits service env; its main container overrides it.
    if service == "app":
        assert 'value: "service"' in env_entry(document.split("initContainers:", 1)[1], "ENV_PRECEDENCE_TEST")
        document = document.split("initContainers:", 1)[0]
    entries = env_entries(document, "ENV_PRECEDENCE_TEST")
    assert entries and all(f'value: "{value}"' in entry for entry in entries), (service, entries)

print(f"Full-chart telemetry isolation passed for {len(services)} Lens workloads; ordinary env precedence preserved")
