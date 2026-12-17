# W&B Operator Helm Chart

This chart provides a comprehensive deployment solution for Weights & Biases (W&B) on Kubernetes. It contains all the required components to get started and can scale to large deployments.

> **IMPORTANT**: The default Helm chart configuration is not intended for production. The default chart creates a proof of concept (PoC) implementation where all Weights & Biases services are deployed in the cluster. For production deployments, all stateful components (MySQL, Redis, Kafka) should be deployed outside the Kubernetes cluster.

For a production deployment, you should have strong working knowledge of Kubernetes. This method of deployment has different management and concepts than traditional deployments.

## Chart Architecture

The W&B Operator Helm chart is made up of multiple subcharts and components, each of which can be installed separately based on your configuration:

### Core Components
- **API**: The W&B API service that handles requests from clients
- **App**: The main W&B application
- **Console**: The W&B console interface
- **Frontend**: The W&B web interface
- **Executor**: Handles execution of background tasks
- **Filestream**: Manages file streaming operations
- **Parquet**: Handles Parquet file format operations
- **Weave**: Provides weave functionality for W&B
- **Glue**: Connects various W&B components together

### Data Storage
- **MySQL**: Database for storing metadata (can be deployed in-cluster or external)
- **Redis**: Cache and message broker (can be deployed in-cluster or external)
- **ClickHouse**: Column-oriented database for analytics (can be deployed in-cluster or external)
- **Kafka**: Message queue for event streaming (can be deployed in-cluster or external)
- **etcd**: Distributed key-value store (used by bufstream)


## Agent Lens metric-threshold alert worker

`weave-trace-alert-worker.install` defaults to `false`. Enable it alongside
`weave-trace.install` to run `python -m src.workers.alert_worker.alert_worker`
in a separate deployment using the `wandb/weave-trace` image. Set the worker's
`image.tag` or `image.digest` to the compatible server release used by your
installation; the chart's `latest` default is not a compatibility guarantee.

The chart rejects enabling the alert worker without `weave-trace.install` or
a configured broker (in-chart Kafka/Bufstream or `global.kafka.brokerHost`).

The worker shares the trace ServiceAccount, ClickHouse connection selection,
CA configuration and trace ConfigMap. Enabling it also enables finished-call
event production through `WEAVE_ENABLE_ONLINE_EVAL`, even when
`weave-trace-worker.install` is `false`; it does not install the scoring worker.
The worker needs a reachable Kafka-compatible broker, ClickHouse and Gorilla,
the existing `weave-worker-auth` secret, and Redis for cross-replica alert
suppression. Provision `weave.call_ended` and, for server images that start the
span consumer in the same process, `weave.score_agent_spans`, with suitable
consumer permissions and retention. Span-based alerts additionally require
the selected server release's span-event producer configuration; enabling this
worker alone does not enable agent scoring. Confirm the broker's initial-offset and
retained-backlog behavior before first enablement.

Use `global.kafka.brokerHost` / `brokerPort` for an external broker, or the
chart's Kafka/Bufstream configuration. If broker authentication is required,
configure `KAFKA_CLIENT_USER` and `KAFKA_CLIENT_PASSWORD` for both the trace
producer and worker using the server release's supported mechanism; reference
existing Secrets for credentials. Rendering the chart does not establish
broker reachability, topic availability, or notification delivery.

Worker-specific environment overrides, such as `ALERT_WORKER_BATCH_SIZE`, go
under `weave-trace-alert-worker.env`. Resource and scaling overrides belong to
that worker's values block. The inherited sizing presets need validation
against actual call volume and rule complexity.

Validate a finished call through to the configured automation destination in a
non-production environment before customer enablement. Disabling the worker
stops consumption; retain shared topics, offsets, storage and credentials for
other workers and subsequent re-enablement. This chart configures operator-v1;
Operator v2 requires a separate application in the server manifest in
`wandb/core/onprem/server-manifest`.

## Upgrading to 0.45.0

### Legacy settings migration for on-prem installations using operator-v1

Chart `0.45.0` removes the settings migration job (SMJ), which copied legacy
`settings.json` configuration from the `wandb-env.tar.gz` bucket object into the
operator user spec. This guidance applies to on-prem customers using
operator-v1 whose legacy configuration is not yet present in the user spec.

SMJ is no longer a safe or recommended migration path. Before upgrading to
chart `0.45.0` or a server release that removes SMJ, work with your W&B Field
team to identify and port any missing configuration into the operator user
spec, then verify that the installation retains its required settings. Do not
install an intermediate server release solely to run SMJ; a version number
alone does not establish that the legacy settings have been migrated. Customers
whose configuration is already in the user spec do not need this migration
step.

The chart ignores the removed `settingsMigrationJob.*` and
`global.settingsMigrationJob.*` values. Upgrading an installation that had
`settingsMigrationJob.install: true` also removes the job and its chart-managed
Secret, ServiceAccount, Role and RoleBinding.

## Prerequisites

### Kubectl

Install kubectl by following the [Kubernetes documentation](https://kubernetes.io/docs/tasks/tools/). The version you install must be within one minor release of the version running in your cluster.

### Helm

Install Helm v3.5.2 or later by following the [Helm documentation](https://helm.sh/docs/intro/install/).

### Storage Requirements

The chart requires persistent storage for various components. By default, it uses the default storage class in your cluster, but you can specify a different storage class using the `global.storageClass` parameter.

### Database Requirements

#### MySQL

By default, the W&B Server chart includes an in-cluster MySQL deployment that is provided by bitnami/MySQL. This deployment is for trial purposes only and not recommended for use in production.

For production deployments, you should use an external MySQL database. You can configure the chart to use an external MySQL database by setting the appropriate parameters in the `global.mysql` section.

##### Aurora IAM authentication

`global.mysql.rdsIamAuth` defaults to `false`. Enable it only with a server image containing the [Aurora IAM connector](https://github.com/wandb/core/pull/49035), an IAM-enabled Aurora cluster, and a dedicated database user configured for IAM authentication.

Set `global.mysql.host` to the Aurora endpoint, `user` to the IAM database user, `awsRegion` to the cluster's region, and `caCert` to the regional RDS CA bundle. Leave `password` and `passwordSecret.name` empty. Disable `mysql.install`, `app.initContainers.init-db.enabled`, and `prometheus.mysql-exporter.install`. The chart rejects conflicting password configuration and renders a password-free DSN with certificate verification.

The CA can be an inline PEM bundle or a `valueFrom.secretKeyRef` or `valueFrom.configMapKeyRef` mapping with `name` and `key`. References mount the existing object and use its key as the certificate filename; the chart does not create a CA Secret for them.

Each database workload needs a service-account role authorized for that cluster resource ID and database user. Preserve its existing object-storage, queue, KMS, and Secrets Manager permissions when assigning the role. The [IAM render fixture](../../../test-configs/operator-wandb/mysql-aws-iam.yaml) shows the workload annotations; its CA and role ARN are test values. Weave and Weave Trace are excluded from these database-role annotations.

The ClickHouse migration hook does not mount the MySQL CA Secret, which may not exist until the same upgrade creates it. Its global custom CA ConfigMap remains mounted. To return to password authentication, disable `rdsIamAuth`, restore the password configuration, and restore the initializer and exporter settings used before cutover.

#### Redis

By default, the W&B Server chart includes an in-cluster Redis deployment that is provided by bitnami/Redis. This deployment is for trial purposes only and not recommended for use in production.

For production deployments, you should use an external Redis instance. You can configure the chart to use an external Redis instance by setting the appropriate parameters.

The `external` field should always remain `false`. It is for W&B internal use only.

#### ClickHouse

For analytics functionality, the chart can deploy ClickHouse or use an external ClickHouse instance. For production deployments, an external ClickHouse instance is recommended.

#### Kafka

For event streaming, the chart can deploy Kafka or use an external Kafka cluster. For production deployments, an external Kafka cluster is recommended.

## Configuration

Due to the scope and complexity of this chart, all possible values are not documented in this README. Extensive documentation is available in the values.yaml file.

Because properties are regularly added, updated, or relocated, it is _strongly suggested_ to not "copy and paste" the entire values.yaml file. Please provide Helm only those properties you need, and allow the defaults to be provided by the version of this chart at the time of deployment.

### Global Configuration

The chart provides global configuration options that affect multiple components:

```yaml
global:
  # This should be the fqdn of where your users will be accessing the instance
  host: "http://localhost:8080"
  
  # License information
  license: ""
  licenseSecret:
    name: ""
    key: ""
  
  # Cloud provider (aws, gcp, azure)
  cloudProvider: ""
  
  # Storage class for persistent volumes
  storageClass: ""
  
  # Deployment size (small, medium, large)
  size: "small"
  
  # Global nodeSelector and tolerations applied to all deployments/pods
  nodeSelector: {}
  tolerations: []
  
  # Global priority class applied to all deployments/pods
  priorityClassName: ""
```

### Datastore and license Secret precedence

When `global.mysql.fromSecret` or `global.redis.fromSecret` is set, the named
Secret supplies the connection settings instead of the corresponding inline
`global.mysql` or `global.redis` values. Likewise, `global.licenseSecret.name`
selects the external license Secret instead of `global.license`.

These Secret-backed env entries also render `value: ""` so Helm clears any
inline env value left by an earlier upgrade. This makes the Secret take effect
while the old Terraform CR fields are still present, including after a partial
upgrade. Render-time options such as MySQL CA certificates and IAM settings
remain Helm values.

### Azure managed storage workload identity

Before setting `global.azureStorageIdentity`, deploy a server build containing
[instance-level Azure identity support and blob-scoped SAS signing](https://github.com/wandb/core/pull/48160).
Check the images running in every storage-consuming workload, including component
image overrides. A chart upgrade or a projected Azure token does not make an older
server use workload identity; it can still sign requests with an empty account key
after the chart removes `AZURE_STORAGE_KEY`.

Provision the instance managed identity, storage permissions, and federated
credentials through Terraform before enabling the chart setting. For an initial
rollout, set `global.azureStorageIdentity.serviceAccount.mode: component` to keep
the existing Kubernetes service accounts. Consolidation with `grouped` is a separate
migration.

Set `global.defaultBucket.azureAuthMethod: workloadIdentity` to select the
deployment identity for the managed bucket. Set it to `accessKey` to use the
storage key while keeping the identity available. When omitted, the chart retains
the previous behavior: a configured global or legacy default-bucket identity
selects workload identity; otherwise it uses the key. A named `global.bucket`
overrides the complete default bucket configuration, including authentication;
its own `azureAuthMethod` selects the method independently.

Inventory optional storage consumers and workloads left over from older chart
releases. If parquet uses the metadata cache, keep
`parquet-metadata-cache.install: true` and configure its service account for Azure
identity too. It can reuse the parquet account when their permissions match.
Check that every replacement pod is ready and every old replica has terminated;
an available old pod can hide a replacement that is failing to start.

Retain the storage key securely during validation so selecting `accessKey` and
supplying the key restores key authentication. Verify actual run-file and artifact uploads
and downloads, and check that server-issued SAS URLs use the intended managed
identity with blob scope (`sr=b`). Pod readiness alone does not validate storage
authentication.

### Global Pod Scheduling

The chart supports global `nodeSelector`, `tolerations`, and `priorityClassName` configuration that applies to **ALL components** (W&B services, databases, monitoring, etc.). This provides centralized control over pod scheduling and priority across your entire W&B deployment.

#### Fallback Configuration Logic:

The scheduling configuration uses **fallback behavior** (not cumulative):

1. **First, check if component-specific config exists** → use that configuration
2. **If not, check if chart-level config exists** → use that configuration  
3. **If neither exists, check if global config exists** → use that configuration
4. **If none exist** → no scheduling constraints are applied

**Important**: Configurations are **NOT merged** - only the highest priority non-empty configuration is used.

#### Universal Scheduling (Recommended for Production Deployments)

Use `global.nodeSelector`, `global.tolerations`, and `global.priorityClassName` for scheduling constraints that should apply to **everything**:

```yaml
# Global fallback - used when components don't have their own config
global:
  nodeSelector:
    environment: production
  tolerations:
  - effect: NoSchedule
    key: dedicated
    operator: Equal
    value: production
  priorityClassName: "wandb-high-priority"
```

#### Component-Specific Overrides

For component-specific scheduling requirements:

```yaml
# Global fallback - used when components don't have their own config
global:
  nodeSelector:
    environment: production
  tolerations:
  - effect: NoSchedule
    key: dedicated
    operator: Equal
    value: production
  priorityClassName: "wandb-high-priority"

# Component-specific config - completely replaces global config for this component
console:
  nodeSelector:
    node-type: management
    # This completely replaces global.nodeSelector for console
  tolerations:
  - effect: NoSchedule
    key: management-only
    operator: Equal
    value: "true"
    # This completely replaces global.tolerations for console
  priorityClassName: "wandb-management-priority"
    # This completely replaces global.priorityClassName for console

# Redis-specific scheduling (for third-party charts)
redis:
  master:
    nodeSelector:
      node-type: database
    tolerations:
    - effect: NoSchedule
      key: database
      operator: Equal
      value: "true"
```

**Result**: 
- Console uses its own scheduling config: `node-type: management` with management-only tolerations and `wandb-management-priority` priority class
- Redis master uses its own scheduling config: `node-type: database`  
- All other W&B components use the global production scheduling fallback including the `wandb-high-priority` priority class
- No configuration merging occurs - each component uses only its most specific available config

### Component-Specific Configuration

Each component can be configured independently. For example, to configure the API component:

```yaml
api:
  enabled: true
  replicaCount: 2
  resources:
    requests:
      cpu: 100m
      memory: 256Mi
    limits:
      cpu: 1000m
      memory: 1Gi
```

### MCP Server

The MCP Server is disabled by default for direct Helm and Self-Managed installs.
Its supported configuration is intentionally small: Helm selects a named server
profile and keeps deployment concerns such as routing and resources separate.

```yaml
mcp-server:
  install: true
  image:
    repository: wandb/mcp-server
    tag: "0.4.0"
    # For an immutable release, set this to sha256: followed by 64 lowercase
    # hexadecimal characters.
    digest: ""
  tools:
    profile: auto # auto | models-only | models-weave
  accessMode: read-write # read-write | read-only
  traceBackend:
    mode: auto # auto | disabled
    url: "" # optional external HTTP(S) origin or /traces URL
  routing:
    internalBaseUrl: "" # derived from the split API or monolith Service
  observability:
    provider: none # none | datadog-agent | otel
    privacy: standard # off | standard | strict
  resources: {}
```

`tools.profile=auto` resolves during chart rendering to `models-only` when no
trace backend is available and `models-weave` otherwise. The pod always receives
the resolved profile, never `auto`. In v0.4 these correspond to exact 17/22
read-write tool manifests (15/20 in read-only mode). Agent, ARIA, and raw GraphQL
profiles cannot be enabled through this chart.

For the v0.4 transition, the existing Managed Spec
`datadog.enabled/mode/env/service/deploymentType` and `privacy.logLevel` fields
remain as a narrow, validated compatibility bridge. They cannot enable direct
forwarding, inject credentials, or override a conflicting non-default typed
provider. New configurations should use `observability` only.

The server-owned `dedicated` workload profile controls limits, admission,
deadlines, sessions, and worker policy. Low-level environment overrides and
opaque `envFrom` sources are rejected. MCP uses the internal ClusterIP for W&B
API calls while `global.host` remains the public URL for user-facing links. It
runs as one steady-state pod without HPA/VPA/KEDA, Kubernetes RBAC, or a mounted
service-account token. Rolling updates retain `maxSurge: 1` for availability,
so two independent process budgets can briefly overlap. Liveness uses
`/mcp/livez`; readiness and the Helm health hook use `/mcp/health` so saturation
does not restart a healthy process. Component-specific `nodeSelector`, `tolerations`, `affinity`, and
`topologySpreadConstraints` remain supported scheduling controls.

Capacity follows `global.size`: `default`, `testing`, and `small` select `small`;
`medium` selects `medium`; `large`, `xlarge`, and `xxlarge` select `large`.
These select server concurrency budgets, not CPU or memory requests. Resource
settings remain explicit deployment controls; changing capacity does not resize
the pod. The numeric defaults stay unchanged pending the release benchmarks.

MCP uses its own ServiceAccount and disables automatic token mounting on both
the account and Pod. Shared Weave/Azure identity selectors are rejected. Generic
environment extensions must have literal names and cannot override the typed
contract or SDK privacy flags, including through container templates. Final
rendered environment entries must be unique. The inherited CA certificate
mounts remain available for private upstream certificates.

Ingress and the health hook follow the actual MCP Service name, including
component name overrides. `mcp-server.service.ports` must contain exactly one
named `http` TCP port from 1 to 65535 with `targetPort: 8080`. For example, a
Service port of 9090 is supported while application and probe ports remain 8080.

## Console routing

The Ingress, Traefik Ingress and NGINX config route `/console` to the
`<release>-console` Service by default, regardless of `console.install`, because
the Console may be deployed separately from this chart. Set
`ingress.console.enabled: false` for installs that run no Console. Rendering
fails if `ingress.defaultBackend` is `console` while this is disabled.

## Use External Stateful Data

You can configure the W&B Server Helm chart to point to external stateful storage for items like MySQL, Redis, and Storage.

The following Terraform (IaC) options use this approach:

- [AWS](https://github.com/wandb/terraform-aws-wandb)
- [Google](https://github.com/wandb/terraform-google-wandb)
- [Azure](https://github.com/wandb/terraform-azurerm-wandb)

For production-grade implementation, the appropriate chart parameters should be used to point to prebuilt, externalized state stores.

## Customer-owned Slack configuration

Helm always creates `<release>-slack-secret` from `global.slack.clientId` and
`global.slack.secret`, with empty data when neither is configured. API and legacy
app workloads import it through `envFrom`. The fixed keys are
`GORILLA_SLACK_CLIENT_ID`, `GORILLA_SLACK_SECRET`, `SLACK_CLIENT_ID`, and
`SLACK_SECRET`; the legacy aliases contain the same values. Slack keys are no
longer rendered in the shared global Secret.

Console patches the Secret and sets `wandb.ai/console-managed: "true"`. Helm
preserves marked live data through `lookup`, including removed keys; unmarked
Secrets continue following inline values. The `helm.sh/resource-policy: keep`
annotation preserves the resource when switching to an external reference; it
is not what protects data from reconciliation. Set
`global.slack.slackSecret.name` to reference an existing Secret with the same
fixed keys instead of rendering the default Secret. Argo CD requires separate
sync ownership rules because offline templating does not resolve live `lookup`.

Roll out this chart before the Console change. Dedicated Cloud Console patches
the existing Secret and restarts the API deployment. The Secret reference is
always present, so first credentials, replacements, and removals take effect on
restart without another Helm update. Existing inline values remain supported;
legacy/self-managed Console retains its user-spec path.

## Console-owned Security and session settings

The chart creates `<release>-security-configmap` for the nine Security/GC
switches and the session lengths. It seeds only keys already present in
`global.extraEnv`, using their existing environment names; unset flags stay
absent. `global.auth.sessionLengthHours` supplies `GORILLA_SESSION_LENGTH` and
`GORILLA_GLUE_SESSION_LENGTH` as duration strings, including fractional hours.

Until the ConfigMap has `wandb.ai/console-managed: "true"`, Helm continues
rendering these inline settings. Once Console sets that annotation, Helm
preserves the complete live data map, including empty or missing keys. This
follows the OIDC ownership pattern and uses `helm.sh/resource-policy: keep`.

The api, app, glue and parquet workloads import the ConfigMap through `envFrom`,
the same mechanism as the OIDC ConfigMap. The Security ConfigMap is listed after
the api/glue ConfigMaps in each `envFrom` map, so its session keys take
precedence over the copies seeded into those ConfigMaps. Explicit env entries
(container, service and `global.extraEnv`/`global.env` values) still win over
`envFrom`, so user-specified overrides are unaffected.

## Console-owned custom CA certificates

Helm renders `global.customCACerts` into `<release>-ca-certs` with keys such as
`customCA0.crt`. After Console marks the ConfigMap with
`wandb.ai/console-managed: "true"`, Helm preserves its live data through
`lookup`; unmarked ConfigMaps continue following inline values. Roll out the
chart before Console so the ConfigMap exists for Console to patch. Argo CD
offline templating does not resolve live `lookup`.
On Dedicated Cloud, patch access to `<release>-ca-certs` and its consumer
Deployments comes from the `wandb/console` chart in `wandb/deployments`
(`ca-certs-rbac.yaml`), not `console.role`; off Dedicated, Console saves to
user spec and needs no ConfigMap write.

## Customer-owned OIDC configuration

By default, Helm creates `<release>-oidc-configmap` from the existing inline
`global.auth.oidc` settings and CORS inputs. It still creates the ConfigMap when
OIDC is unset; the data is empty unless extra CORS origins are configured.
The app and API always import the selected ConfigMap through `envFrom`.

To hand the chart-created ConfigMap over to Console, Console must set
`wandb.ai/console-managed: "true"` on the ConfigMap when it starts managing its
data. During Helm install/upgrade, `lookup` reads that annotation and reuses the
live data, including an intentionally empty map. The chart continues rendering
the ConfigMap and the annotation; no external name or install hook is needed.
Until the annotation is set, inline values (including operator user-spec and
Terraform inputs) continue to update the ConfigMap as before. Leave
Terraform-controlled configuration unmarked. Removing the annotation returns
data ownership to inline values on the next Helm upgrade.

This preservation requires Helm to render with cluster access, as operator v1
does. Offline `helm template`, including Argo CD rendering, cannot read the live
ConfigMap and renders inline values. Argo therefore needs separate data ownership
rules when it takes over deployment. `helm.sh/resource-policy: keep` protects
against deletion; it does not prevent data updates.

Set `global.auth.oidc.oidcConfigMap.name` to use an existing ConfigMap in the
release namespace instead. Helm then references it without creating or reading
it. Leaving the name empty selects the chart-created ConfigMap.

```yaml
global:
  auth:
    oidc:
      oidcConfigMap:
        name: customer-oidc
```

The keys are the application's fixed environment-variable names. Existing app
versions still consume the `OIDC_*` aliases, so the chart-created ConfigMap
preserves them alongside the API's `GORILLA_*` names. Each pair has one value:

```yaml
apiVersion: v1
kind: ConfigMap
metadata:
  name: customer-oidc
data:
  GORILLA_OIDC_CLIENT_ID: "existing-client-id"
  OIDC_CLIENT_ID: "existing-client-id"
  GORILLA_OIDC_ISSUER: "https://idp.example.com"
  OIDC_ISSUER: "https://idp.example.com"
  GORILLA_AUTH_METHOD: "pkce"
  OIDC_AUTH_METHOD: "pkce"
  GORILLA_CORS_ORIGINS: "https://extra.example.com,https://wandb.example.com,null"
```

An API-only external ConfigMap needs only the `GORILLA_*` keys. For CORS, preserve
`app.extraCors` and, while OIDC is enabled, append `global.host` and the literal
`null` origin. An empty ConfigMap supplies no OIDC variables. Explicit environment
overrides retain precedence over `envFrom`.

By default, Helm always creates `<release>-oidc-secret`, using inline
`global.auth.oidc.secret` when configured and `data: {}` otherwise. This gives
Console an existing Secret to patch, including for customers without a client
secret. Console can take ownership by setting `wandb.ai/console-managed: "true"`
on that Secret along with its data. Helm then preserves the live data, including
empty data, and keeps rendering the Secret after the inline value is removed.
The app/API always reference the chart-created Secret with `optional: true`.
A missing credential key does not add an environment variable or prevent startup;
it does not enable OIDC. Adding the first credential, changing it, or removing
its key takes effect when the consuming workload restarts, without needing a
Helm render to change the Deployment's Secret references. To clear a credential,
Console should remove its key from the Secret. Unmarked Secrets continue
following inline values.

An external `oidcSecret.name` still references an existing Secret without
rendering or looking it up. `oidcSecret.secretKey` remains supported (default
`OIDC_SECRET`), and both `GORILLA_OIDC_SECRET` and `OIDC_SECRET` reference that
same key. Explicit external Secret references remain required, so a missing
Secret or key prevents startup as before. No Secret format migration is required.
As with the ConfigMap,
preservation requires cluster access during Helm rendering; Argo needs separate
ownership rules. Terraform-controlled Secrets must remain unmarked.

Provision a named external ConfigMap before selecting it. A missing named
resource prevents container startup; an empty name uses the inline values.
After changing external data, restart the consuming workloads to pick it up.
Helm's `keep` annotation retains a chart-created ConfigMap or Secret during a same-name
ownership transfer. Console editing and Argo ownership rules are separate work.

## Using External Secrets

The chart supports referencing existing Kubernetes Secrets for sensitive credentials. This allows you to manage secrets externally using tools like External Secrets Operator, Sealed Secrets, or other secret management systems.

### Supported Secret References

The following credentials can be pulled from external Kubernetes Secrets:

| Component | Configuration Path | Secret Fields |
|-----------|-------------------|---------------|
| Component | Configuration Path | Secret Reference Method |
|-----------|-------------------|------------------------|
| **MySQL** | `global.mysql.*` | Each field (host, port, database, user, password) can be a string or a map with `valueFrom` |
| **MySQL** | `global.mysql.fromSecret` | Secret name; host, port, database, user and password are read from keys of the same names |
| **Redis** | `global.redis.secret` | `secretName`, `secretKey` |
| **Redis** | `global.redis.fromSecret` | Secret name; host, port and password are read from keys of the same names. `params` and `caCert` stay in values |
| **Environment** | `global.envFrom` | Map of Secret or ConfigMap name to `secretRef`/`configMapRef`; every key becomes an env var in every wandb-base container |
| **Weave Trace ClickHouse** | `global.clickhouse.*` or an enabled `global.olap.weaveTrace.*` profile | `global.weaveTrace.clickhouseSource` defaults to `auto`; each connection field can be a string or a map with `valueFrom` |
| **Kafka** | `global.kafka.passwordSecret` | `name`, `passwordKey` |
| **OIDC** | `global.auth.oidc.oidcSecret` | `name`, `secretKey` |
| **Session signing** | `global.auth.sessionKey`, `global.auth.sessionKeyPrevious` | Literal value or a map with `valueFrom` |
| **SMTP** | `global.email.smtp.*` | Each field (host, port, user, password) can be a string or a map with `valueFrom` |

`global.weaveTrace.clickhouseSource` defaults to `auto`. Once Weave is installed
and its OLAP connection and credentials are provisioned, setting
`global.olap.weaveTrace.enabled: true` selects that profile automatically if
there is no customized `global.clickhouse` configuration and `clickhouse.install`
is false. The stock chart defaults, including the templated bundled hostname,
do not count as a configured legacy connection. Nonempty custom settings,
including host or credential references, retain the legacy connection.

| Source | Enabled OLAP profile | Customized legacy configuration or bundled ClickHouse | Selected connection |
| --- | --- | --- | --- |
| `auto` (default) | Yes | No | OLAP |
| `auto` (default) | Yes | Yes | Legacy |
| `auto` (default) | No | Either | Legacy |
| `legacy` | Either | Either | Legacy |
| `olap` | Yes | Either | OLAP |
| `olap` | No | Either | Render error |

Set `global.weaveTrace.clickhouseSource: olap` explicitly to cut over an existing
legacy installation. An explicit `legacy` value, including a value retained in
an older release or user spec, prevents automatic selection. Unknown source
values fail rendering. These settings select a connection; they do not install
Weave, create database users, or provision Secrets. Configure the Weave-specific
credential references in the OLAP profile before enabling it; missing fields
still inherit from `global.olap.default`.

For a separate migration identity, enable
`global.olap.weaveTrace.migrator` and provide its user and password through
Kubernetes `valueFrom` references. Only the `weave-trace-migrate` init
container receives those credentials. Runtime Weave containers continue to
use `global.olap.weaveTrace.user` and `global.olap.weaveTrace.password`.
During A/B rotation, update the runtime and migrator password references to
the matching slot in the same rollout.

### Example: Using External Secrets with MySQL/ClickHouse/SMTP

For MySQL, ClickHouse, and SMTP, each field can be configured as either a simple value or a Kubernetes secret reference:

```yaml
global:
  email:
    smtp:
      host: "smtp.example.com"
      port: 587
      user: "noreply@example.com"
      password:
        valueFrom:
          secretKeyRef:
            name: "my-smtp-secret"
            key: "password"
  
  mysql:
    host: "mysql.example.com"
    port: 3306
    database: "wandb_local"
    user:
      valueFrom:
        secretKeyRef:
          name: "my-mysql-secret"
          key: "username"
    password:
      valueFrom:
        secretKeyRef:
          name: "my-mysql-secret"
          key: "password"
```

For complete examples with secrets and additional configurations, see:
- Values: [test-configs/operator-wandb/user-defined-secrets.yaml](../../test-configs/operator-wandb/user-defined-secrets.yaml)
- Secrets: [test-configs/additional-resources/user-defined-secrets/](../../test-configs/additional-resources/user-defined-secrets/)

### Session Key Rotation

The chart generates `GORILLA_SESSION_KEY` on first install and retains it in the
release's `gorilla-session-key` Secret. It can rotate that managed key without
invalidating active sessions by using a three-phase workflow, or perform an
explicit emergency hard cutover. External Secret users can force the required
API and app rollouts with `global.auth.sessionKeyRolloutId`.

See [Session Key Rotation](docs/session-key-rotation.md) for the managed
workflow and external Secret examples.

## Chart Relationship

The operator-wandb chart uses the wandb-base chart as a building block for deploying various W&B services. The wandb-base chart provides a consistent deployment pattern for different services, while allowing for service-specific configuration.

## Examples

### Minimal Installation

```bash
helm install wandb ./charts/operator-wandb \
  --set global.host=https://wandb.example.com \
  --set global.license=your-license-key
```

### Production Installation with External Services

```bash
helm install wandb ./charts/operator-wandb \
  --set global.host=https://wandb.example.com \
  --set global.license=your-license-key \
  --set global.mysql.host=mysql.example.com \
  --set global.mysql.user=wandb \
  --set global.mysql.passwordSecret.name=mysql-secret \
  --set redis.install=false \
  --set global.redis.host=redis.example.com
```

## Additional Resources

For more detailed information and advanced configuration options, please refer to the [W&B documentation](https://docs.wandb.ai/).

## Workload security profile

Enable the optional profile for W&B workloads and Helm test Pods:

```yaml
global:
  workloadSecurityProfile:
    enabled: true
```

The profile defaults to disabled. When enabled, it drops all Linux capabilities,
disables privilege escalation and privileged mode, sets RuntimeDefault seccomp,
and disables service-account token automount. Components that use the Kubernetes
API explicitly retain tokens through their component values. Dependency charts
use their own security settings.

Settings merge from global to chart alias, then Job/CronJob, then container.
Later values take precedence, including explicit `false` values and empty
capability lists. Use `<alias>.workloadSecurityProfile.enabled: false` to opt a
component out. Container overrides affect container fields only.
Profile-controlled fields override existing security contexts; other fields
remain unchanged.

`runAsNonRoot` and `readOnlyRootFilesystem` are optional per-component or
per-container settings. Enable them for compatible images and configure required
writable paths with `volumes` and `volumeMounts`. The profile does not assign
numeric UID/GID values or change existing identity settings.

```yaml
weave-trace:
  workloadSecurityProfile:
    runAsNonRoot: true
    readOnlyRootFilesystem: true
```

See [image compatibility and writable paths](../wandb-base/README.md#image-compatibility-and-writable-paths)
for volume configuration and image-user requirements.

Direct Helm tests inherit the global profile. Override them with
`testHooks.workloadSecurityProfile` or
`testHooks.<connection|weave|mcp|olap>.workloadSecurityProfile`. Python verification
hooks install packages and require writable installation paths.

### Chart-managed bucket connection strings

For chart-managed bucket credentials, Helm writes a complete connection string
into application environment keys (`BUCKET`, `GORILLA_FILE_STORE`,
`GORILLA_RUN_UPDATE_SHADOW_QUEUE_OVERFLOW_BUCKET_STORE`, `GORILLA_STORAGE_BUCKET`,
and `SMJ_FILE_STORE`) in `<release>-bucket`. Bucket consumers load these keys with
`envFrom`; they do not assemble the URL using Kubernetes environment variable
expansion. Helm regenerates the value from the effective
`global.bucket` or `global.defaultBucket` settings on each render. A pod-template
checksum rolls consuming workloads when the URL changes, so existing Console
versions can continue saving bucket settings through the user spec.

The existing bucket ConfigMap fields and credential Secret keys remain available,
including custom credential key names, for compatibility with older chart
versions. Rolling back restores those versions' environment-variable expressions.
Direct edits to individual credential keys do not rebuild the connection strings;
use Helm values to update chart-managed settings.

When `global.bucket.secret.secretName` is supplied, the chart keeps its existing
external-Secret references and runtime URL expansion. It does not copy external
credentials or create a replacement credential Secret. This change does not add
Console ownership, lookups, or change Azure identity or ServiceAccount selection.

Set `global.bucket.consoleSettingsEnabled: false` to ignore Console's bucket-settings
snapshot and use `global.bucket` (or `global.defaultBucket` when no customer bucket
is named) for bucket configuration. The default remains `true` to preserve existing
self-managed behavior.

## Agent Pulse on Dedicated

`agent-lens.install` defaults to `false`. Set it to `true` to enable the Lens
workloads available in this chart release (Pulse and the Go tag scoring worker). Per-service install
settings are optional opt-outs: `agent-pulse.install: false` excludes Pulse.
Omit the per-service setting to follow the master switch; `install: true` is not
supported for individual Lens services, so it cannot bypass the master switch.

```yaml
agent-lens:
  install: true
weave-trace:
  install: true
# Optional exclusion:
# agent-pulse:
#   install: false
```

The optional workload adds the Pulse
API/UI process and a ClusterIP Service; the tag worker is described below.
Neither workload exposes an ingress, creates databases/users, or changes the existing migration mechanism.

Before enabling it, supply an approved Agent Lens image tag/digest containing
the [upstream base-path fix](https://github.com/wandb/agent-lens/pull/1495)
and the [shared MySQL environment loader](https://github.com/wandb/agent-lens/pull/1586). The base-path fix is required for Trace
endpoints served under `/traces`, including the bundled Trace service.

All Lens services reuse Gorilla's MySQL host, port, user, password and CA references
by default. Inherited credentials use Gorilla's URL-encoding convention and are
decoded once by Lens; separate Lens override Secrets use raw credentials.
For the inherited Gorilla connection, `global.mysql.agentLens.database` selects
the shared Lens logical database
(default `agent_lens`). With `connectionSecret` set, its `database` key selects
the database for both workloads and this Helm database value is ignored.
Provision the selected database and grant the selected MySQL user access before enabling Lens; the chart does not create it or change migration ownership.
Custom MySQL CAs use the existing mounts and Gorilla-compatible custom TLS
(encrypted, without chain/hostname verification). Set `MYSQL_TLS_MODE=true` to
require verification. Without a CA, the loader uses `tls=preferred`, matching Gorilla's password-based connection configuration.
RDS IAM token authentication is not supported by Lens: installations using it must
provide a password-based override.

For a separate MySQL connection, set `global.mysql.agentLens.connectionSecret` to
an existing Secret with `host`, `port`, `user`, `password` and `database` keys.
These map directly to `MYSQL_*` variables for every Lens service and replace
Gorilla's connection settings entirely. Passwords are raw values; no URL encoding
is needed. Optional `tlsMode` and `caCertPath` keys configure TLS for this connection.
Use `tlsMode: "true"` for verified TLS with system roots plus any PEM referenced
by `caCertPath`. Setting `caCertPath` without a mode selects Gorilla-compatible
custom TLS. The Secret does not mount that file; use the existing certificate/volume
configuration. Dedicated never emits `DATABASE_URL`; that format remains for SaaS compatibility.
Per-service `connectionSecret` settings have moved to this umbrella setting.

Changing connection settings does not copy existing Lens data. Prefer keeping
an existing installation pointed at its current Lens database during this
configuration migration. Before switching to a different server or logical
database, the application/database owners must plan and complete a data cutover:

- Back up the source and establish a tested restore path. Pause Lens writes and
  workers for the final copy (or use an owner-approved replication/catch-up plan).
- Copy the existing Lens schema and data, including migration metadata, using a
  method supported by the source/target MySQL versions. Coordinate schema-version
  compatibility with the application owners; provisioning an empty database or
  running schema migrations alone does not transfer existing records.
- Validate the destination's schema, records and application reads before
  switching all Lens services together. Verify application writes after cutover
  and retain the source and backups through the agreed rollback window.
- If writes reach the new database, reconcile them before rolling back. Restoring
  the old Secret/values alone would leave those newer writes behind.

When upgrading from the old per-service connection Secret:

1. Select an image containing the shared MySQL loader. It still accepts the old
   `DATABASE_URL` configuration. If the current chart supplies `CLICKHOUSE_URL`
   without `WF_CLICKHOUSE_DATABASE`, deploy the image and the new chart together
   after preparing the MySQL connection.
2. For a separate connection, have the existing secret-delivery owner populate
   `host`, `port`, `user`, `password` and `database` in the target Secret **before**
   changing the Helm values. Use the decoded URL components (raw password bytes),
   with `port` set to `3306` if omitted from the old URL. Review TLS settings and
   supply `tlsMode`/`caCertPath` and the required CA mount where needed. Keep the
   existing Secret keys, including `DATABASE_URL`, while old consumers or rollback
   still require them. Adding the new keys to the same Secret is supported; if
   creating a new Secret, retain the old Secret for rollback.
   Keep `DATABASE_URL` out of the new pods' `env` and `envFrom` sources because
   it takes precedence over the new `MYSQL_*` settings.
3. Remove `agent-pulse.connectionSecret` and
   `agent-pulse-tag-scoring-worker.connectionSecret`, then set
   `global.mysql.agentLens.connectionSecret` once to that prepared Secret.
   Renaming the Helm value alone is insufficient: a Secret containing only
   `DATABASE_URL` cannot start the new workloads. The override's `database` key
   selects the logical database for every Lens service.
4. If adopting the shared Gorilla connection instead, leave the umbrella
   `connectionSecret` empty, remove the old per-service values, and provision the
   database selected by `global.mysql.agentLens.database` plus the shared user's
   grants before switching. Preserve the old Secret and values for rollback.

ClickHouse reuses the complete `WF_CLICKHOUSE_*` configuration selected for Trace,
including existing Secret/ConfigMap references; no separate Lens ClickHouse Secret
or ConfigMap is created.
The selected image must support Trace's `WF_CLICKHOUSE_HOST/PORT/USER/PASS/DATABASE`
connection contract. The Go app enables HTTPS on port 8443, matching Trace; other
ports use HTTP. The chart must not be used with an older image that only accepts
`CLICKHOUSE_URL` and separate username/password variables.

Pulse requires either the bundled Trace workload and its Service to be enabled,
or an explicit `agent-pulse.routing.traceBaseUrl` pointing to an existing Trace
service. Supplying ClickHouse credentials alone does not provide a Trace API.
For an external Trace service, leave `weave-trace.install` disabled and opt out of
the tag-scoring worker, which requires Trace in the same Helm release:

```yaml
agent-pulse:
  routing:
    traceBaseUrl: https://trace.customer.example/traces
agent-pulse-tag-scoring-worker:
  install: false
```

The workload derives Gorilla and bundled Trace URLs using the installation's standard
Service names. Override `routing.apiBaseUrl` or `routing.traceBaseUrl` when the
installation changes them. The chart preserves global customer-CA mounts and
runs the approved image's CA entrypoint with writable `/tmp` as UID 65534.
`/health` is the existing process probe; deployment validation must separately
check database, Gorilla and Trace connectivity.

Pulse requires inference settings at startup, and this chart supplies none.
Provide them through `agent-pulse.env` or `agent-pulse.envFrom` before enabling
Pulse. This chart runs no Pulse database migrations; prepare its schema before
enablement.
The service image is released separately from Gorilla; select its actual published
repository and version, accounting for `global.repositoryPrefix` where used.

Pulse defaults to one replica with explicit resource requests/limits; it is not
restricted to one pod. Override `agent-pulse.replicaCount` and
`agent-pulse.resources` as needed. Pulse-specific t-shirt presets have not been
qualified, so `global.size` does not automatically scale this service.

The shared `wandb-base` HPA is available through
`agent-pulse.autoscaling.horizontal`; it is disabled by default. Enabling it and
setting `minReplicas`, `maxReplicas`, and utilization targets renders an HPA for
the Pulse Deployment. Choose production scaling settings from service/load
validation rather than treating the initial baseline as a capacity guarantee.

`APP_ENV=production` is temporarily retained for image-only rollbacks to binaries
predating wandb/agent-lens#1449. New binaries ignore it. Remove this compatibility
setting after those images are no longer rollback targets.


## Agent Pulse tag scoring worker on Dedicated

`agent-pulse-tag-scoring-worker` follows the same `agent-lens.install` master
switch as Pulse. Omit its `install` key to inherit the master switch, or set
`agent-pulse-tag-scoring-worker.install: false` to exclude it. An existing Lens
enrollment will include this new workload when it adopts this chart version;
set the opt-out before upgrading if its prerequisites are not ready.

The worker uses the same `wandb/agent-pulse` image as the API, with
`/usr/local/bin/wandb-entrypoint /app/bin/tag-scoring-worker`. Set its own approved
`image.tag` or `image.digest` explicitly. MySQL uses the same
`global.mysql.agentLens` configuration as Pulse. The two image pins
must select compatible application releases. Mounted customer CAs, a writable
`/tmp`, non-root execution, and the existing Secret reloader pattern are retained.
There is no HTTP listener, Service, ingress or HTTP probe. Schema preparation is
unchanged and remains an application-team prerequisite.

The worker reads Lens MySQL tag definitions, reads turn context from Trace
ClickHouse and writes matching tag assignments to `conversation_tag_assignments`.
Use the existing Trace ClickHouse cluster and Lens logical MySQL database.
The chart supplies the full `WF_CLICKHOUSE_*` connection from the same helper as
Trace and Pulse, including the existing credential references. Select an image
containing the Trace-compatible connection loader before adopting this chart.

An installed `weave-trace` producer and Kafka/Bufstream connectivity are required.
The worker reads `KAFKA_BROKER_HOST` and `KAFKA_BROKER_PORT` from the existing
`<release>-kafka-configmap`, so it uses the same broker as Trace. Configure
`global.kafka.brokerHost` for an existing broker, or install the bundled Kafka or
Bufstream chart. The fixed producer topic is `weave.score_agent_spans`.
Provision/verify that topic before enabling. The worker-specific consumer group
is `agent-pulse-tag-scoring-worker` and offset reset defaults to `latest`;
`kafka.consumerGroupID` and `kafka.autoOffsetReset` are configurable. First
consumption with no saved offsets starts at the end; it is not a backfill.
Select an image containing the Go worker's [optional SASL/PLAIN support](https://github.com/wandb/agent-lens/pull/1505)
before using an authenticated broker. The worker reads its `KAFKA_CLIENT_USER`
from the existing Kafka ConfigMap key `KAFKA_CLIENT_USER`, and its
`KAFKA_CLIENT_PASSWORD` from the existing Kafka password Secret (`global.kafka.passwordSecret` selects a custom name/key).
A nonempty username enables SASL and requires a password; without a username,
a password is unused and the existing unauthenticated Bufstream path is retained.
A shared broker carrying multiple installations' fixed scoring topic is not a
supported tenant-isolation setup: using a different consumer group alone does
not isolate customer data. Provision a broker/topic boundary per installation;
the default group is intended for that isolated-broker topology.

The worker reuses the generic Kafka ConfigMap and password Secret; it creates no
Lens-specific Kafka configuration objects or keys. Bundled Kafka inherits the
shared username. For a plaintext Kafka listener with a nonempty shared username,
set `agent-pulse-tag-scoring-worker.env.KAFKA_CLIENT_USER: ""` explicitly to disable
SASL for this worker. Unauthenticated Bufstream already has an empty shared username.
Like the Trace worker, this application supports plaintext connections with optional
SASL/PLAIN credentials; it does not expose Kafka TLS or SCRAM configuration.
For multi-user Kafka, do not pass the broker Secret's comma-separated
`client-passwords` list as one password. Supply a single-user password key through
the shared application Secret or `env.KAFKA_CLIENT_PASSWORD`. Existing consumers
keep their original shared credential behavior.
For an external SASL broker, supply the worker's username through
`agent-pulse-tag-scoring-worker.env.KAFKA_CLIENT_USER` and an appropriate password
Secret reference through `env.KAFKA_CLIENT_PASSWORD` or the shared password Secret.
Do not put password values in Helm values. Configure matching credentials on the
Trace producer and any other consumers when using SASL. Existing worker env
overrides remain available for custom listener configuration. Producer and worker
must reach the same logical broker/topic; changing the worker alone does not
redirect Trace. Without a shared or bundled broker, configure Trace's explicit
KAFKA_BROKER_HOST too, including matching port/auth settings. Different listener
addresses are allowed only when they route to that same logical broker. As with
Trace, the chart passes broker and credential settings through without inspecting
listener protocols or password contents. Verify connectivity and authentication
before enablement; application connection errors surface at runtime.

Trace's `WEAVE_ENABLE_AGENT_SCORING` is true when this Go worker is installed or
the existing Python agent-scoring worker is installed. Opting out of Go Tags does
not disable the Python worker's events. No separate Python worker is required for
Go tagging. This switches production on at rollout; it does not coordinate
consumer readiness, so verify topic availability and initial offset behavior in QA.

For CoreWeave Serverless, configure all four inference settings through the worker's
existing `env` contract. The API key must belong to an MT-SaaS W&B/Forge identity
with inference access and permission to use the specified MT-SaaS `entity/project`;
the Dedicated installation's Gorilla key is not a substitute. Provision that identity,
project, billing/access and Secret separately before enablement. The chart consumes
an existing Secret and does not create or rotate inference keys.

```yaml
agent-pulse-tag-scoring-worker:
  env:
    SERVERLESS_INFERENCE_BASE_URL: https://api.inference.wandb.ai
    SERVERLESS_INFERENCE_MODEL: nvidia/NVIDIA-Nemotron-3.5-Lightning-30B-A3B
    SERVERLESS_INFERENCE_WANDB_API_KEY:
      valueFrom:
        secretKeyRef:
          name: agent-lens-inference
          key: api-key
    SERVERLESS_INFERENCE_BILLING_PROJECT:
      valueFrom:
        secretKeyRef:
          name: agent-lens-inference
          key: billing-project
```

Use a customer-specific key. The billing project selected for Dedicated may be
shared across Dedicated installations; confirm its access and quota before enablement. The worker sends the key as an
`Authorization: Bearer` header and the project as `OpenAI-Project`. No Secret values
are read by Helm. The endpoint can also use a required `valueFrom.secretKeyRef`.
The chart rejects a missing/blank endpoint or an optional endpoint reference to
prevent the application's QA-host fallback. An endpoint supplied only through
`envFrom` is rejected; other settings may still use `envFrom`. Kubernetes requires
the referenced Secret keys before starting the container; the application validates
the resolved credentials and project at startup. Verify access, billing and model
availability before enabling a customer. BYO inference integration is separate.

The worker follows the installation's `global.size`, with a service-level `size`
override, using the same HPA pattern and replica ranges as `weave-trace-worker`:
small 1–4, medium 1–6, large 2–10, xlarge 2–15 and xxlarge 2–20. CPU and memory
utilization targets inherit the shared chart's 80% defaults. Explicit
`autoscaling.horizontal` settings override the selected profile; set `enabled: false`
and `replicaCount` for manual scaling. HPA is disabled in the no-size/testing fallback.

Worker resource requests (100m CPU, 256Mi memory) and limits (1 CPU, 1Gi memory)
are inherited through `sizing.default.resources`. Selected profiles override defaults;
explicit `resources` and container resources take precedence over the profile.
Null or empty resource overrides retain inherited defaults, as for other services.
Utilization-based HPA needs a request entry on every admitted container and a
positive Pod total for each enabled metric. Zero-request sidecars are supported.
An omitted request can inherit its limit or a namespace `LimitRange` default.
Missing manifest requests produce an advisory; provide admission defaults or disable
HPA for manual scaling. Known all-zero totals are rejected.
These are initial Go-worker values, not measured MI capacity.
With `maxConcurrentInferenceRequests: 16`, replicas multiply that per-process
inference budget. Verify inference quotas before selecting replica bounds.

The Trace producer keys `weave.score_agent_spans` messages by conversation ID,
falling back to trace ID, and does not pin them to one partition. Provision and
verify enough topic partitions for the intended active consumer count; extra pods
cannot add partition parallelism, and one hot conversation remains on one partition.
This chart does not create or resize the topic. The consumer group rebalances as
pods join/leave. The 30-second termination grace follows SaaS; validate draining
and replay with representative inference latency during Dedicated QA.
This PR does not add sampling, change judging/retry behavior, alter migrations,
or enable QA/customers.

## Insights extraction worker

`weave-insights-worker` follows `agent-lens.install`; set its `install: false` to
opt out. It runs `python -m src.workers.insights_worker` in the approved
`wandb/weave-trace` release image, using Trace's ServiceAccount, ClickHouse and
worker-auth Secret, and the existing Kafka/Redis configuration. It does not
connect directly to MySQL or need a GPU. Resources/HPA follow Trace worker
t-shirt bounds; these are initial allocations pending Dedicated QA.

Supply an explicit image tag/digest and service-level `env` values for
`SERVERLESS_INFERENCE_BASE_URL`, `EMBEDDING_BASE_URL` and `EMBEDDING_MODEL`
(literals or required Secret references). Direct W&B chat also needs the
`SERVERLESS_INFERENCE_WANDB_API_KEY`/`SERVERLESS_INFERENCE_BILLING_PROJECT` pair
and a supported `SERVERLESS_INFERENCE_MODEL`. Dedicated managed inference reuses
the tenant Secret. BYO configuration is separately owned and requires compatible
images; a disabled URL alone does not supply BYO support.

Use `http://agent-lens-insights-embedding:8080/v1` and the served model ID for
the separately provisioned private TEI server. Do not set `OPENAI_API_KEY`: a
missing embedding connection must not fall back to a hosted provider. The same
endpoint/model is needed regardless of the chat provider. Pin model weights
in the embedding deployment before storing vectors.

Distillation is off and the judge trace destination is explicitly empty: the
MT-SaaS billing project need not exist in the local Gorilla. Set
`WEAVE_INSIGHTS_TRACE_PROJECT` only to a project in this installation if tracing
is required. Saved project guidelines are optional: set `WEAVE_INSIGHTS_LENS_URL`
and a required Secret reference in `WEAVE_INSIGHTS_LENS_SECRET` together, after
provisioning the matching Pulse internal-service secret. Default empty URL skips
these reads. No new migration job is added. Verify existing schema preparation,
Redis budgets, Kafka partitions, inference capacity and upgrade/rollback in
Dedicated QA before enrollment.

The application fixes the Kafka consumer group to `weave-insights-worker`.
A broker shared across installations needs an application-level group-isolation
solution before enabling this worker there; Dedicated uses its own broker.

For authenticated Kafka, configure `weave-insights-worker.env.KAFKA_CLIENT_USER`
and `KAFKA_CLIENT_PASSWORD` using the existing broker ConfigMap/Secret references,
as with Trace's Python workers. Leave both absent for Bufstream/no-auth brokers:
Python treats even an empty username as a request to use SASL.
