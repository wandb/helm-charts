#!/usr/bin/env python3
"""Exercise real Helm dependency selection, including removal of all Pulse resources."""

from pathlib import Path
import subprocess


ROOT = Path(__file__).resolve().parents[2]
CHART = ROOT / "charts/operator-wandb"
SOURCE = "# Source: operator-wandb/charts/agent-pulse/"


def render(*settings: str) -> subprocess.CompletedProcess[str]:
    command = ["helm", "template", "customer-a", str(CHART), "--namespace", "default"]
    for setting in settings:
        command.extend(["--set", setting])
    return subprocess.run(command, text=True, capture_output=True)


for settings in (
    (),
    ("agent-lens.install=false",),
    ("agent-lens.install=true", "agent-pulse.install=false"),
    ("agent-lens.install=false", "agent-pulse.install=false"),
):
    result = render(*settings)
    assert result.returncode == 0, result.stderr
    assert SOURCE not in result.stdout, settings

result = render(
    "agent-lens.install=true",
    "agent-pulse.image.tag=test-release",
    "agent-pulse.connectionSecret=lens-connections",
    "weave-trace.install=true",
)
assert result.returncode == 0, result.stderr
for template in ("deployment.yaml", "service.yaml", "serviceaccount.yaml", "pdb.yaml"):
    assert f"{SOURCE}templates/{template}" in result.stdout, template

# Helm uses the first matching condition, rather than AND-ing conditions.
# Reject per-service opt-ins so they cannot override the Lens master switch.
for enabled in ("true", "false"):
    result = render(f"agent-lens.install={enabled}", "agent-pulse.install=true")
    assert result.returncode != 0, "per-service opt-in must be rejected"
    assert "must be false" in result.stderr, result.stderr

print("Agent Lens master switch, Pulse opt-out and opt-in rejection passed")

connection = (
    "agent-lens.install=true",
    "agent-pulse.image.tag=test-release",
    "agent-pulse.connectionSecret=lens-connections",
    "weave-trace.install=true",
    "global.kafka.brokerHost=private-broker",
)
worker_source = "# Source: operator-wandb/charts/agent-pulse-search-worker/"
disabled = render(*connection)
assert disabled.returncode == 0, disabled.stderr
assert worker_source not in disabled.stdout
assert "WEAVE_TURN_SEARCH_PROJECTION_SECRET" not in disabled.stdout

enabled = render(
    *connection,
    "global.turnSearch.enabled=true",
    "global.turnSearch.projectionSecret.name=projection-key",
    "agent-pulse-search-worker.image.tag=test-release",
    "global.turnSearch.kafkaSasl=true",
    "global.kafka.user=search",
    "global.kafka.passwordSecret.name=broker-auth",
)
assert enabled.returncode == 0, enabled.stderr
docs = enabled.stdout.split("\n---")
worker, = (doc for doc in docs if worker_source + "templates/deployment.yaml" in doc)
trace, = (doc for doc in docs if "/charts/weave-trace/templates/deployment.yaml" in doc)
assert worker_source + "templates/service.yaml" not in enabled.stdout
assert "/app/bin/turn-search-worker" in worker
assert 'WEAVE_ENABLE_TURN_SEARCH: "true"' in enabled.stdout
assert "customer-a-weave-trace:8722/traces" in enabled.stdout
for doc in (worker, trace):
    assert "WEAVE_TURN_SEARCH_PROJECTION_SECRET" in doc
    assert "projection-key" in doc
    assert "broker-auth" in doc
    assert "KAFKA_CLIENT_USER" in doc
print("Turn search worker and private Trace projection configuration passed")

route = "/api/agents/turns/search"
assert route not in render().stdout
routed = render(
    *connection,
    "global.traefikIngress=true",
    "global.ipAllowList.enabled=true",
    "global.ipAllowList.userCIDRs[0]=192.0.2.0/24",
    "agent-pulse.service.name=custom-pulse",
    "agent-pulse.service.ports[0].name=http",
    "agent-pulse.service.ports[0].port=4010",
    "agent-pulse.service.ports[0].targetPort=4000",
)
assert routed.returncode == 0, routed.stderr
for doc in routed.stdout.split("\n---"):
    if "kind: Ingress\n" in doc and route in doc:
        assert "pathType: Exact" in doc
        target = doc.split(route, 1)[1].split("pathType:", 1)[0]
        assert "name: custom-pulse" in target and "number: 4010" in target
assert routed.stdout.count("path: " + route + "\n") >= 2
assert "location = " + route + " {" in routed.stdout
assert "proxy_pass http://custom-pulse:4010;" in routed.stdout
print("Customer turn search route uses the Pulse HTTP Service in Ingress and nginx")

search_only = render(
    "agent-lens.install=true",
    "agent-pulse.image.tag=test-release",
    "agent-pulse.searchOnly=true",
    "weave-trace.install=true",
    "global.clickhouse.database=trace_custom",
)
assert search_only.returncode == 0, search_only.stderr
pulse, = (doc for doc in search_only.stdout.split("\n---") if SOURCE + "templates/deployment.yaml" in doc)
assert "AGENT_LENS_SEARCH_ONLY" in pulse and "WF_CLICKHOUSE_DATABASE" in pulse
assert "trace_custom" in pulse and "DATABASE_URL" not in pulse
print("Search-only Pulse uses the Trace database without a Lens connection Secret")
