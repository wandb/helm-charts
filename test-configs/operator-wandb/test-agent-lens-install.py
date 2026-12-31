#!/usr/bin/env python3
"""Exercise real Helm dependency selection, including removal of all Lens resources."""

from pathlib import Path
import re
import runpy
import subprocess
import tempfile


ROOT = Path(__file__).resolve().parents[2]
runpy.run_path(str(Path(__file__).with_name("test-agent-lens-telemetry.py")), run_name="__main__")
CHART = ROOT / "charts/operator-wandb"
SOURCES = [f"# Source: operator-wandb/charts/{service}/" for service in ("agent-pulse", "agent-pulse-tag-scoring-worker")]


def render(*settings: str, values_file: Path | None = None, exclude_cluster: bool = True) -> subprocess.CompletedProcess[str]:
    command = ["helm", "template", "customer-a", str(CHART), "--namespace", "default",
               "--set", "weave-insights-worker.install=false",
               "--set", "weave-insights-cluster-worker.install=false"]
    if exclude_cluster:
        command.extend(["--set", "weave-insights-cluster.install=false"])
    if values_file is not None:
        command.extend(["--values", str(values_file)])
    for setting in settings:
        command.extend(["--set", setting])
    return subprocess.run(command, text=True, capture_output=True)


# Keep all four documented opt-outs authoritative, without helper overrides.
readme = (CHART / "README.md").read_text()
_, marker, external_trace_section = readme.partition("For an external Trace service,")
assert marker, "README must document the external Trace service example"
external_trace_example = re.search(r"```yaml\n(.*?)```", external_trace_section, re.DOTALL)
assert external_trace_example is not None
with tempfile.TemporaryDirectory() as directory:
    values = Path(directory) / "external-trace.yaml"
    values.write_text(external_trace_example.group(1))
    result = subprocess.run(
        ["helm", "template", "customer-a", str(CHART), "--values", str(values),
         "--set", "agent-lens.install=true", "--set", "weave-trace.install=false",
         "--set", "agent-pulse.image.tag=test-release",
         "--set", "global.mysql.agentLens.connectionSecret=lens-connections"],
        text=True, capture_output=True,
    )
assert result.returncode == 0, result.stderr
assert SOURCES[0] + "templates/deployment.yaml" in result.stdout
for service in (
    "agent-pulse-tag-scoring-worker",
    "weave-insights-worker",
    "weave-insights-cluster",
    "weave-insights-cluster-worker",
    "weave-trace",
):
    assert f"# Source: operator-wandb/charts/{service}/" not in result.stdout, service
assert re.search(
    r"name: WEAVE_CLIENT_BASE_URL\s+value: https://trace.customer.example/traces",
    result.stdout,
)
print("README external Trace example renders Pulse without bundled Trace or any of the four workers")


for settings in (
    (),
    ("agent-lens.install=false",),
    ("agent-lens.install=true", "agent-pulse.install=false", "agent-pulse-tag-scoring-worker.install=false"),
    ("agent-lens.install=false", "agent-pulse.install=false"),
):
    result = render(*settings)
    assert result.returncode == 0, result.stderr
    assert all(source not in result.stdout for source in SOURCES), settings

result = render(
    "agent-lens.install=true",
    "agent-pulse.image.tag=test-release",
    "global.mysql.agentLens.connectionSecret=lens-connections",
    "weave-trace.install=true",
    "global.kafka.brokerHost=kafka.example",
    "agent-pulse-tag-scoring-worker.image.tag=test-release",
    "agent-pulse-tag-scoring-worker.env.SERVERLESS_INFERENCE_BASE_URL=https://inference.example/v1",
)
assert result.returncode == 0, result.stderr
for source in SOURCES:
    for template in ("deployment.yaml", "serviceaccount.yaml", "pdb.yaml"):
        assert f"{source}templates/{template}" in result.stdout, (source, template)
assert f"{SOURCES[1]}templates/service.yaml" not in result.stdout
assert f"{SOURCES[1]}templates/hpa.yaml" in result.stdout

# Opting out removes all resources for that service, without opting out the other.
for excluded, retained in ((0, 1), (1, 0)):
    opted_out = render(
        "agent-lens.install=true",
        f"{('agent-pulse', 'agent-pulse-tag-scoring-worker')[excluded]}.install=false",
        "agent-pulse.image.tag=test-release",
        "global.mysql.agentLens.connectionSecret=lens-connections",
        "weave-trace.install=true",
        "global.kafka.brokerHost=kafka.example",
        "agent-pulse-tag-scoring-worker.image.tag=test-release",
        "agent-pulse-tag-scoring-worker.env.SERVERLESS_INFERENCE_BASE_URL=https://inference.example/v1",
    )
    assert opted_out.returncode == 0, opted_out.stderr
    assert SOURCES[excluded] not in opted_out.stdout
    assert SOURCES[retained] in opted_out.stdout

# Helm uses the first matching condition, rather than AND-ing conditions.
# Reject per-service opt-ins so they cannot override the Lens master switch.
for service in ("agent-pulse", "agent-pulse-tag-scoring-worker"):
    for enabled in ("true", "false"):
        result = render(f"agent-lens.install={enabled}", f"{service}.install=true")
        assert result.returncode != 0, "per-service opt-in must be rejected"
        assert "must be false" in result.stderr, result.stderr

print("Agent Lens master switch, service opt-outs and opt-in rejection passed")


# Exercise endpoint validation through Helm's real dependency/rendering path.
worker_settings = (
    "agent-lens.install=true",
    "agent-pulse.install=false",
    "agent-pulse-tag-scoring-worker.image.tag=test-release",
    "global.mysql.agentLens.connectionSecret=lens-connections",
    "weave-trace.install=true",
    "global.kafka.brokerHost=kafka.example",
)
endpoint = "agent-pulse-tag-scoring-worker.env.SERVERLESS_INFERENCE_BASE_URL"
credentials = "agent-pulse-tag-scoring-worker.env.SERVERLESS_INFERENCE_WANDB_API_KEY=test-only-key"
for endpoint_settings in (
    (),  # Entirely absent.
    (credentials,),  # Credentials must not activate the QA endpoint default.
    (credentials, "agent-pulse-tag-scoring-worker.envFrom.lens-inference=secretRef"),
    (f"{endpoint}=",),
    (f"{endpoint}=   ",),
    (f"{endpoint}=true",),
    (f"{endpoint}.value=",),
    (f"{endpoint}.valueFrom.secretKeyRef.name=lens-inference",),
    (f"{endpoint}.valueFrom.secretKeyRef.key=endpoint",),
    (
        f"{endpoint}.valueFrom.secretKeyRef.name=lens-inference",
        f"{endpoint}.valueFrom.secretKeyRef.key=endpoint",
        f"{endpoint}.valueFrom.secretKeyRef.optional=true",
    ),
):
    result = render(*worker_settings, *endpoint_settings)
    assert result.returncode != 0, f"unsafe endpoint configuration rendered: {endpoint_settings}"
    assert "inference" in result.stderr, result.stderr


print("Missing, partial, blank and optional inference endpoint configurations are rejected")


# Container env wins over service env in wandb-base. Keep the endpoint at the
# validated service level so a missing optional Secret cannot activate QA.
container_endpoint = (
    "agent-pulse-tag-scoring-worker.containers.tag-scoring-worker.env."
    "SERVERLESS_INFERENCE_BASE_URL"
)
for service_endpoint in (
    (f"{endpoint}=https://inference.example/v1",),
    (
        f"{endpoint}.valueFrom.secretKeyRef.name=lens-inference",
        f"{endpoint}.valueFrom.secretKeyRef.key=endpoint",
        f"{endpoint}.valueFrom.secretKeyRef.optional=false",
    ),
):
    result = render(*worker_settings, *service_endpoint)
    assert result.returncode == 0, result.stderr
    result = render(
        *worker_settings,
        *service_endpoint,
        f"{container_endpoint}.valueFrom.secretKeyRef.name=lens-inference",
        f"{container_endpoint}.valueFrom.secretKeyRef.key=endpoint",
        f"{container_endpoint}.valueFrom.secretKeyRef.optional=true",
    )
    assert result.returncode != 0, "container override made the inference URL optional"
    assert "container override" in result.stderr, result.stderr

# Even a nonoptional container literal must use the validated service setting.
result = render(
    *worker_settings,
    f"{endpoint}=https://inference.example/v1",
    f"{container_endpoint}=https://alternate.example/v1",
)
assert result.returncode != 0, "container endpoint overrides must use service-level env"
assert "agent-pulse-tag-scoring-worker.env only" in result.stderr, result.stderr

print("Container overrides cannot bypass service-level inference URL validation")

# A whole-map null retains the inherited profile, including its HPA requests.
result = render(
    *worker_settings,
    f"{endpoint}=https://inference.example/v1",
    "global.size=large",
    values_file=ROOT / "charts/operator-wandb/tests/fixtures/agent-lens-null-resources.yaml",
)
assert result.returncode == 0, result.stderr
assert "HPA requires admitted" not in result.stdout
result = render(
    *worker_settings,
    f"{endpoint}=https://inference.example/v1",
    "global.size=large",
    "agent-pulse-tag-scoring-worker.autoscaling.horizontal.enabled=false",
    values_file=ROOT / "charts/operator-wandb/tests/fixtures/agent-lens-null-resources.yaml",
)
assert result.returncode == 0, result.stderr
assert "HPA requires admitted" not in result.stdout
worker_deployment = next(
    document for document in result.stdout.split("\n---\n")
    if f"{SOURCES[1]}templates/deployment.yaml" in document
)
assert re.search(r"^\s+resources:", worker_deployment, re.MULTILINE), worker_deployment
print("Whole-map null retains inherited worker resources")


# Model missing requests by supplying no profile resources, rather than using
# a null override that inherits the existing defaults.
for metric, other, other_request in (("cpu", "memory", "256Mi"), ("memory", "cpu", "100m")):
    result = render(
        *worker_settings,
        f"{endpoint}=https://inference.example/v1",
        "global.size=large",
        f"agent-pulse-tag-scoring-worker.containers.tag-scoring-worker.resources.requests.{other}={other_request}",
        values_file=ROOT / "charts/operator-wandb/tests/fixtures/agent-lens-no-default-resources.yaml",
    )
    assert result.returncode == 0, result.stderr
    assert f"HPA requires admitted {metric} requests with a positive Pod total" in result.stdout
    assert f"HPA requires admitted {other} requests" not in result.stdout

# Preserve the legacy merge behavior for an empty numeric zero: it inherits the
# profile. A quantity string such as 0m remains an effective zero and is rejected.
result = render(
    *worker_settings,
    f"{endpoint}=https://inference.example/v1",
    "global.size=large",
    "agent-pulse-tag-scoring-worker.resources.requests.cpu=0",
)
assert result.returncode == 0, result.stderr
assert "HPA requires admitted" not in result.stdout

# Explicit zero totals remain invalid for utilization-based HPA.
for quantity in ("0m", "0e0"):
    result = render(
        *worker_settings,
        f"{endpoint}=https://inference.example/v1",
        "global.size=large",
        f"agent-pulse-tag-scoring-worker.resources.requests.cpu={quantity}",
    )
    assert result.returncode != 0, quantity
    assert "HPA requires a positive total cpu request" in result.stderr, result.stderr

# Explicit container requests work even when the profile supplies no resources.
result = render(
    *worker_settings,
    f"{endpoint}=https://inference.example/v1",
    "global.size=large",
    "agent-pulse-tag-scoring-worker.containers.tag-scoring-worker.resources.requests.cpu=100m",
    "agent-pulse-tag-scoring-worker.containers.tag-scoring-worker.resources.requests.memory=256Mi",
    values_file=ROOT / "charts/operator-wandb/tests/fixtures/agent-lens-no-default-resources.yaml",
)
assert result.returncode == 0, result.stderr
assert f"{SOURCES[1]}templates/hpa.yaml" in result.stdout
assert "HPA requires admitted" not in result.stdout

# An unused metric does not require requests when only CPU is targeted.
result = render(
    *worker_settings,
    f"{endpoint}=https://inference.example/v1",
    "global.size=large",
    "agent-pulse-tag-scoring-worker.autoscaling.horizontal.targetMemoryUtilizationPercentage=0",
    "agent-pulse-tag-scoring-worker.containers.tag-scoring-worker.resources.requests.cpu=100m",
    values_file=ROOT / "charts/operator-wandb/tests/fixtures/agent-lens-no-default-resources.yaml",
)
assert result.returncode == 0, result.stderr
assert "HPA requires admitted" not in result.stdout

# Kubernetes defaults omitted requests from positive container limits.
result = render(
    *worker_settings,
    f"{endpoint}=https://inference.example/v1",
    "global.size=large",
    "agent-pulse-tag-scoring-worker.containers.tag-scoring-worker.resources.limits.cpu=1",
    "agent-pulse-tag-scoring-worker.containers.tag-scoring-worker.resources.limits.memory=1Gi",
    values_file=ROOT / "charts/operator-wandb/tests/fixtures/agent-lens-no-default-resources.yaml",
)
assert result.returncode == 0, result.stderr
assert "HPA requires admitted" not in result.stdout
print("Lens HPA distinguishes admission-managed requests from known zero totals")


# Every enabled regular container contributes to utilization denominators.
for enabled in ("true", "false"):
    result = render(
        *worker_settings,
        f"{endpoint}=https://inference.example/v1",
        "global.size=large",
        "agent-pulse-tag-scoring-worker.containers.sidecar.resources=null",
        f"agent-pulse-tag-scoring-worker.containers.sidecar.enabled={enabled}",
        "agent-pulse-tag-scoring-worker.containers.tag-scoring-worker.resources.requests.cpu=100m",
        "agent-pulse-tag-scoring-worker.containers.tag-scoring-worker.resources.requests.memory=256Mi",
        values_file=ROOT / "charts/operator-wandb/tests/fixtures/agent-lens-no-default-resources.yaml",
    )
    if enabled == "true":
        assert result.returncode == 0, result.stderr
        assert "HPA requires admitted cpu requests" in result.stdout
    else:
        assert result.returncode == 0, result.stderr
        assert "HPA requires admitted" not in result.stdout
print("Lens HPA validation follows container enablement")


for enabled in ("true", "false"):
    result = render(
        *worker_settings,
        f"{endpoint}=https://inference.example/v1",
        "global.size=large",
        f"global.enableTestSidecar={enabled}",
        "agent-pulse-tag-scoring-worker.sizing.default.resources=null",
        "agent-pulse-tag-scoring-worker.containers.tag-scoring-worker.resources.requests.cpu=100m",
        "agent-pulse-tag-scoring-worker.containers.tag-scoring-worker.resources.requests.memory=256Mi",
        values_file=ROOT / "charts/operator-wandb/tests/fixtures/agent-lens-templated-sidecar.yaml",
    )
    if enabled == "true":
        assert result.returncode == 0, result.stderr
        assert "HPA requires admitted cpu requests" in result.stdout
    else:
        assert result.returncode == 0, result.stderr
        assert "HPA requires admitted" not in result.stdout
print("Lens HPA validation honors templated container enablement")


# KEDA suppresses the utilization-based HPA, so it does not require these requests.
result = render(
    *worker_settings,
    f"{endpoint}=https://inference.example/v1",
    "global.size=large",
    "agent-pulse-tag-scoring-worker.autoscaling.keda.enabled=true",
    values_file=ROOT / "charts/operator-wandb/tests/fixtures/agent-lens-no-default-resources.yaml",
)
assert result.returncode == 0, result.stderr
assert f"{SOURCES[1]}templates/hpa.yaml" not in result.stdout
assert "HPA requires admitted" not in result.stdout
print("Lens HPA request checks are skipped when KEDA replaces the HPA")


# Kubernetes sums request entries; a zero sidecar is valid beside a positive worker.
result = render(
    *worker_settings,
    f"{endpoint}=https://inference.example/v1",
    "global.size=large",
    "agent-pulse-tag-scoring-worker.containers.sidecar.resources.requests.cpu=0m",
)
assert result.returncode == 0, result.stderr
assert "HPA requires admitted cpu requests" not in result.stdout
result = render(
    *worker_settings,
    f"{endpoint}=https://inference.example/v1",
    "global.size=large",
    "agent-pulse-tag-scoring-worker.resources.requests.cpu=0m",
    "agent-pulse-tag-scoring-worker.containers.sidecar.resources.requests.cpu=0m",
)
assert result.returncode != 0
assert "HPA requires a positive total cpu request" in result.stderr, result.stderr
print("Lens HPA accepts zero sidecars with a positive Pod total and rejects all-zero totals")


# Null quantities with no inherited value must be absent, allowing the positive
# limit to supply Kubernetes' request default. Exercise service and container
# overrides, both HPA states, and CPU/memory separately through real rendering.
for metric in ("cpu", "memory"):
    for layer in ("resources", "containers.tag-scoring-worker.resources"):
        for hpa in ("true", "false"):
            result = render(
                *worker_settings,
                f"{endpoint}=https://inference.example/v1",
                "global.size=large",
                "agent-pulse-tag-scoring-worker.sizing.default.resources.requests=null",
                f"agent-pulse-tag-scoring-worker.{layer}.requests.{metric}=null",
                f"agent-pulse-tag-scoring-worker.autoscaling.horizontal.enabled={hpa}",
            )
            assert result.returncode == 0, result.stderr
            assert "HPA requires admitted" not in result.stdout
            worker_deployment = next(
                document for document in result.stdout.split("\n---\n")
                if f"{SOURCES[1]}templates/deployment.yaml" in document
            )
            assert not re.search(r"^\s+(?:cpu|memory): null$", worker_deployment, re.MULTILINE), worker_deployment
            assert (f"{SOURCES[1]}templates/hpa.yaml" in result.stdout) == (hpa == "true")
print("Lens omits unresolved null CPU/memory quantities with and without HPA")


# Null limits without inherited values are also omitted; explicit requests remain.
result = render(
    *worker_settings,
    f"{endpoint}=https://inference.example/v1",
    "global.size=large",
    "agent-pulse-tag-scoring-worker.sizing.default.resources.limits=null",
    "agent-pulse-tag-scoring-worker.resources.limits.cpu=null",
    "agent-pulse-tag-scoring-worker.containers.tag-scoring-worker.resources.limits.memory=null",
)
assert result.returncode == 0, result.stderr
assert "HPA requires admitted" not in result.stdout
worker_deployment = next(
    document for document in result.stdout.split("\n---\n")
    if f"{SOURCES[1]}templates/deployment.yaml" in document
)
assert not re.search(r"^\s+(?:cpu|memory): null$", worker_deployment, re.MULTILINE), worker_deployment
assert "cpu: 100m" in worker_deployment, worker_deployment
assert "memory: 256Mi" in worker_deployment, worker_deployment
print("Lens omits unresolved null limits while preserving inherited requests")


# Exercise the new Insights alias with real Helm condition resolution. Legacy
# Pulse/tag tests above explicitly isolate their service contract.
insights_source = "# Source: operator-wandb/charts/weave-insights-worker/"
insights_env = "weave-insights-worker.env."
insights_settings = (
    "weave-insights-cluster-worker.install=false",
    "weave-insights-cluster.install=false",
    "agent-lens.install=true",
    "agent-pulse.install=false",
    "agent-pulse-tag-scoring-worker.install=false",
    "weave-trace.install=true",
    "weave-insights-worker.image.tag=test-release",
)
insights_connection = (
    insights_env + "SERVERLESS_INFERENCE_BASE_URL=https://inference.example/v1",
    insights_env + "EMBEDDING_BASE_URL=http://embedding.example/v1",
    insights_env + "EMBEDDING_MODEL=Qwen/Qwen3-Embedding-0.6B",
)


def render_insights(*settings):
    command = ["helm", "template", "customer-a", str(CHART)]
    for setting in (*insights_settings, *settings):
        command.extend(["--set", setting])
    return subprocess.run(command, text=True, capture_output=True)


result = render_insights(*insights_connection)
assert result.returncode == 0, result.stderr
assert insights_source + "templates/deployment.yaml" in result.stdout
assert insights_source + "templates/hpa.yaml" in result.stdout
assert insights_source + "templates/service.yaml" not in result.stdout
assert insights_source + "templates/serviceaccount.yaml" not in result.stdout  # Trace identity
assert 'WEAVE_ENABLE_AGENT_INSIGHTS: "true"' in result.stdout
for off in ("agent-lens.install=false", "weave-insights-worker.install=false"):
    result = render_insights(*insights_connection, off)
    assert result.returncode == 0, result.stderr
    assert insights_source not in result.stdout
    assert 'WEAVE_ENABLE_AGENT_INSIGHTS:' not in result.stdout
for master in ("true", "false"):
    result = render_insights(*insights_connection, "agent-lens.install=" + master,
                             "weave-insights-worker.install=true")
    assert result.returncode != 0 and "must be false" in result.stderr, result.stderr

# Omit each required input separately, including the model-only and URL-only
# embedding states. No envFrom secret can substitute for an explicit endpoint.
for index, key in enumerate(("SERVERLESS_INFERENCE_BASE_URL", "EMBEDDING_BASE_URL", "EMBEDDING_MODEL")):
    remaining = tuple(value for i, value in enumerate(insights_connection) if i != index)
    for replacements in ((), (insights_env + key + "=",), (insights_env + key + "=   ",),
                         (insights_env + key + "=true",),
                         (insights_env + key + ".valueFrom.secretKeyRef.name=endpoint",),
                         (insights_env + key + ".valueFrom.secretKeyRef.name=endpoint",
                          insights_env + key + ".valueFrom.secretKeyRef.key=url",
                          insights_env + key + ".valueFrom.secretKeyRef.optional=true")):
        result = render_insights(*remaining, *replacements)
        assert result.returncode != 0 and key in result.stderr, (key, result.stderr)
    result = render_insights(*remaining,
        insights_env + key + ".valueFrom.secretKeyRef.name=endpoint",
        insights_env + key + ".valueFrom.secretKeyRef.key=value")
    assert result.returncode == 0, result.stderr
    result = render_insights(*insights_connection,
        "weave-insights-worker.containers.weave-insights-worker.env." + key + "=https://override.example")
    assert result.returncode != 0 and "env only" in result.stderr, result.stderr

result = render_insights(*insights_connection, "weave-trace.install=false")
assert result.returncode != 0 and "requires weave-trace.install" in result.stderr, result.stderr
result = render_insights(*insights_connection, "weave-insights-worker.image.tag=")
assert result.returncode != 0 and "image.tag" in result.stderr, result.stderr
print("Insights installation, opt-out, producer gate and partial connection validation passed")


# Exercise the scheduler through real Helm dependency selection, not only unit templates.
cluster_settings = (
    "agent-pulse.install=false",
    "agent-pulse-tag-scoring-worker.install=false",
    "weave-trace.install=true",
    "weave-insights-cluster.image.tag=test-release",
)
cluster_source = "# Source: operator-wandb/charts/weave-insights-cluster/"
for settings, installed in (
    ((), False),
    (("agent-lens.install=false",), False),
    (("agent-lens.install=true",), True),
    (("agent-lens.install=true", "weave-insights-cluster.install=false"), False),
):
    result = render(*cluster_settings, *settings, exclude_cluster=False)
    assert result.returncode == 0, result.stderr
    assert (cluster_source in result.stdout) == installed, settings
    if installed:
        assert cluster_source + "templates/cronjob.yaml" in result.stdout
        for template in ("deployment.yaml", "service.yaml", "hpa.yaml", "pdb.yaml", "serviceaccount.yaml"):
            assert cluster_source + "templates/" + template not in result.stdout, template
for enabled in ("true", "false"):
    result = render(*cluster_settings, f"agent-lens.install={enabled}",
                    "weave-insights-cluster.install=true", exclude_cluster=False)
    assert result.returncode != 0, "a local opt-in must not bypass Lens enrollment"
    assert "must be false" in result.stderr, result.stderr
print("Clustering CronJob enrollment, opt-out and non-Deployment packaging passed")


# Clustering consumer: exercise dependency selection and endpoint completeness.
cluster_worker_settings = (
    "agent-lens.install=true", "agent-pulse.install=false",
    "agent-pulse-tag-scoring-worker.install=false", "weave-insights-worker.install=false",
    "weave-insights-cluster.install=false", "weave-trace.install=true",
    "weave-insights-cluster-worker.image.tag=test-release",
)
cluster_worker_source = "# Source: operator-wandb/charts/weave-insights-cluster-worker/"
cluster_worker_env = "weave-insights-cluster-worker.env.SERVERLESS_INFERENCE_BASE_URL"


def render_cluster_worker(*settings):
    command = ["helm", "template", "customer-a", str(CHART)]
    for setting in (*cluster_worker_settings, *settings):
        command.extend(["--set", setting])
    return subprocess.run(command, text=True, capture_output=True)


endpoint = cluster_worker_env + "=https://inference.example/v1"
result = render_cluster_worker(endpoint)
assert result.returncode == 0, result.stderr
assert cluster_worker_source + "templates/deployment.yaml" in result.stdout
assert 'WEAVE_ENABLE_INSIGHTS_CLUSTER_RUNS: "true"' in result.stdout
for template in ("service.yaml", "hpa.yaml", "serviceaccount.yaml", "cronjob.yaml", "pdb.yaml"):
    assert cluster_worker_source + "templates/" + template not in result.stdout, template
for off in ("agent-lens.install=false", "weave-insights-cluster-worker.install=false"):
    result = render_cluster_worker(endpoint, off, "weave-trace.install=false")
    assert result.returncode == 0, result.stderr
    assert cluster_worker_source not in result.stdout
    assert "WEAVE_ENABLE_INSIGHTS_CLUSTER_RUNS:" not in result.stdout
for master in ("true", "false"):
    result = render_cluster_worker(endpoint, "agent-lens.install=" + master,
                                  "weave-insights-cluster-worker.install=true")
    assert result.returncode != 0 and "must be false" in result.stderr, result.stderr
for value in ((), ("=",), ("=   ",), ("=true",),
              (".valueFrom.secretKeyRef.name=endpoint",),
              (".valueFrom.secretKeyRef.key=url",),
              (".valueFrom.secretKeyRef.name=endpoint", ".valueFrom.secretKeyRef.key=url",
               ".valueFrom.secretKeyRef.optional=true"),
              (".valueFrom.secretKeyRef.name=   ", ".valueFrom.secretKeyRef.key=url")):
    result = render_cluster_worker(*(cluster_worker_env + suffix for suffix in value))
    assert result.returncode != 0 and "SERVERLESS_INFERENCE_BASE_URL" in result.stderr, result.stderr
result = render_cluster_worker(cluster_worker_env + ".valueFrom.secretKeyRef.name=endpoint",
                               cluster_worker_env + ".valueFrom.secretKeyRef.key=url")
assert result.returncode == 0, result.stderr
for setting, error in (("weave-insights-cluster-worker.image.tag=", "image.tag"),
                       ("weave-trace.install=false", "requires weave-trace.install"),
                       ("weave-insights-cluster-worker.containers.weave-insights-cluster-worker.env.SERVERLESS_INFERENCE_BASE_URL=https://override.example", "env only")):
    result = render_cluster_worker(endpoint, setting)
    assert result.returncode != 0 and error in result.stderr, result.stderr
print("Clustering worker enrollment, explicit chat endpoint and shared identity checks passed")
