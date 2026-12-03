{{/* Called from the worker subchart; Values contains its local settings. */}}
{{- define "wandb.agentPulseTagScoringWorkerEnvs" -}}
  {{- if and (empty .Values.image.tag) (empty .Values.image.digest) -}}
    {{- fail "agent-pulse-tag-scoring-worker requires an explicit image.tag or image.digest" -}}
  {{- end -}}
  {{- $secret := required "agent-pulse-tag-scoring-worker.connectionSecret is required" .Values.connectionSecret -}}
  {{- range $key := list "DATABASE_URL" "CLICKHOUSE_URL" "CLICKHOUSE_USERNAME" "CLICKHOUSE_PASSWORD" }}
- name: {{ $key }}
  valueFrom:
    secretKeyRef:
      name: {{ $secret | quote }}
      key: {{ $key }}
  {{- end }}
  {{- range $key := list "KAFKA_BROKER_HOST" "KAFKA_BROKER_PORT" "KAFKA_CLIENT_USER" }}
- name: {{ $key }}
  valueFrom:
    configMapKeyRef:
      name: {{ printf "%s-kafka-configmap" $.Release.Name | quote }}
      key: {{ $key }}
  {{- end }}
- name: KAFKA_CLIENT_PASSWORD
  valueFrom:
    secretKeyRef:
      name: {{ include "wandb.kafka.passwordSecret" . | quote }}
      key: {{ include "wandb.kafka.passwordSecret.passwordKey" . | quote }}
      optional: true
- name: KAFKA_TOPIC
  value: weave.score_agent_spans
- name: KAFKA_CONSUMER_GROUP_ID
  value: {{ required "agent-pulse-tag-scoring-worker.kafka.consumerGroupID is required" .Values.kafka.consumerGroupID | quote }}
- name: KAFKA_AUTO_OFFSET_RESET
  value: {{ .Values.kafka.autoOffsetReset | quote }}
- name: SERVERLESS_INFERENCE_MAX_CONCURRENT_REQUESTS
  value: {{ .Values.maxConcurrentInferenceRequests | quote }}
{{ include "wandb.agentLensClickhouseDatabaseEnv" . }}
{{- end -}}
