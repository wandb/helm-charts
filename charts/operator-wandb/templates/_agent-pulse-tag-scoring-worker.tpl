{{/* Called from the worker subchart; Values contains its local settings. */}}
{{- define "wandb.agentPulseTagScoringWorkerEnvs" -}}
  {{- if and (empty .Values.image.tag) (empty .Values.image.digest) -}}
    {{- fail "agent-pulse-tag-scoring-worker requires an explicit image.tag or image.digest" -}}
  {{- end -}}
  {{- $container := index .Values.containers "tag-scoring-worker" -}}
  {{- if hasKey ($container.env | default dict) "SERVERLESS_INFERENCE_BASE_URL" -}}
    {{- fail "Set SERVERLESS_INFERENCE_BASE_URL in agent-pulse-tag-scoring-worker.env only. A container override can make the inference endpoint optional." -}}
  {{- end -}}
  {{- $inferenceURL := index (.Values.env | default dict) "SERVERLESS_INFERENCE_BASE_URL" -}}
  {{- $inferenceURLError := "agent-pulse-tag-scoring-worker.env.SERVERLESS_INFERENCE_BASE_URL requires a nonempty literal URL or a required Secret reference; omitting it activates the application's QA inference default" -}}
  {{- if kindIs "string" $inferenceURL -}}
    {{- $_ := required $inferenceURLError (trim $inferenceURL) -}}
  {{- else if kindIs "map" $inferenceURL -}}
    {{- $secret := dig "valueFrom" "secretKeyRef" dict $inferenceURL -}}
    {{- $_ := required $inferenceURLError $secret.name -}}
    {{- $_ := required $inferenceURLError $secret.key -}}
    {{- if $secret.optional -}}
      {{- fail "agent-pulse-tag-scoring-worker inference URL Secret reference must not be optional" -}}
    {{- end -}}
  {{- else -}}
    {{- fail $inferenceURLError -}}
  {{- end -}}
{{ include "wandb.agentLensMySQLEnvs" . }}
  {{- range $key := list "KAFKA_BROKER_HOST" "KAFKA_BROKER_PORT" }}
- name: {{ $key }}
  valueFrom:
    configMapKeyRef:
      name: {{ printf "%s-kafka-configmap" $.Release.Name | quote }}
      key: {{ $key }}
  {{- end }}
- name: KAFKA_CLIENT_USER
  valueFrom:
    configMapKeyRef:
      name: {{ printf "%s-kafka-configmap" .Release.Name | quote }}
      key: KAFKA_CLIENT_USER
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
{{ include "wandb.weaveTraceClickhouseEnvs" . }}
{{- end -}}
