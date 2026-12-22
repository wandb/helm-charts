# Agent Lens connection and upgrade details

For enablement and the service flow, see [Agent Lens](../README.md#agent-lens).

## MySQL, TLS and connection upgrades

Pulse and the tag scoring worker reuse Gorilla's MySQL host, port, user, password and CA references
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
These map directly to `MYSQL_*` variables for both MySQL consumers and replace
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
  switching both MySQL consumers together. Verify application writes after cutover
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
   selects the logical database for both MySQL consumers.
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

## Image and routing compatibility

Pulse and tag-scoring images must support the shared `MYSQL_*` loader and Trace's
`WF_CLICKHOUSE_*` connection contract. Pulse must preserve API base URL paths
(including `/traces`). Pulse/tag images are released separately from the
Trace image used by Insights workloads. Select explicit published tags or digests.

Pulse derives Gorilla and bundled Trace URLs from standard Service names. Override
`agent-pulse.routing.apiBaseUrl` or `traceBaseUrl` when needed. External Trace
requires opting out of the workers that depend on the bundled Trace configuration.
The chart does not create ingress routes. Pulse's `/health` probe checks the
process; validate database, Gorilla and Trace connectivity separately.

`APP_ENV=production` is retained for rollback to old Pulse images. Current binaries
ignore it; remove the compatibility setting only when those images are no longer
rollback targets.

## Inference and Kafka credentials

Supply the tag-scoring, extraction and clustering workers' inference URLs explicitly
in `env`, as a literal or required Secret reference; `envFrom` alone does not satisfy chart validation. Direct W&B
inference credentials must belong to an MT-SaaS W&B/Forge identity with access to
the selected model and billing project. Use customer-specific credentials and
manage provisioning/rotation separately. BYO inference needs compatible application
configuration; a disabled managed-inference URL alone does not enable BYO.

For tag scoring, an empty Kafka username leaves authentication off; a nonempty
username enables SASL/PLAIN and requires a password. For the Python Insights
workers, omit both Kafka credential variables when authentication is off, since
even an empty username activates SASL. Reference existing ConfigMaps/Secrets when
authentication is enabled, and keep producers/consumers on the same broker with
compatible topic access. Use an isolated broker/topic boundary per installation.

## Metric-threshold alert worker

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

## Resource overrides

The clustering worker follows shared chart inheritance: container resources take
precedence over service resources, then sizing defaults. A null override inherits
an available lower-priority value. In particular, `global.size: testing` supplies
100m CPU and 128Mi memory requests when the service requests are nulled.
