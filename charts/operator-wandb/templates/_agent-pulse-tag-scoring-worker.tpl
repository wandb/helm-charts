{{/* Called from the worker subchart; Values contains its local settings. */}}
{{- define "wandb.agentPulseTagScoringWorkerEnvs" -}}
  {{- if and (empty .Values.image.tag) (empty .Values.image.digest) -}}
    {{- fail "agent-pulse-tag-scoring-worker requires an explicit image.tag or image.digest" -}}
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
      key: KAFKA_TAG_SCORING_CLIENT_USER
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

{{/* Match wandb-base.containers explicit env precedence for broker/auth validation. */}}
{{- define "wandb.agentLensExplicitContainerEnv" -}}
  {{- $root := .root -}}
  {{- $values := $root.Values -}}
  {{- $optOut := dig "env" false (default dict $values.globalOptOut) -}}
  {{- if kindIs "string" $optOut -}}
    {{- $optOut = eq (tpl $optOut $root | trim | lower) "true" -}}
  {{- end -}}
  {{- $globalEnv := ternary dict (default dict $values.global.env) $optOut -}}
  {{- $globalExtraEnv := ternary dict (default dict $values.global.extraEnv) $optOut -}}
  {{- $containerEnv := default dict (dig .container "env" dict $values.containers) -}}
  {{- $env := merge (deepCopy $containerEnv) (default dict $values.env) (default dict $values.extraEnv) $globalEnv $globalExtraEnv -}}
  {{- $sizing := include "wandb-base.sizingInfo" $root | fromYaml -}}
  {{- $env = merge $env (default dict $sizing.env) -}}
  {{- $resolved := dict -}}
  {{- range (tpl (include "wandb-base.env" (dict "env" $env)) $root | fromYamlArray) -}}
    {{- $_ := set $resolved .name (omit . "name") -}}
  {{- end -}}
{{ toYaml $resolved }}
{{- end -}}

{{/* Apply the same explicit host/port overrides in validation and default SASL selection. */}}
{{- define "wandb.agentLensWorkerKafkaEndpoint" -}}
  {{- $endpoint := dict "host" (include "wandb.kafka.brokerHost" .root | trim) "port" (include "wandb.kafka.brokerPort" .root | trim) -}}
  {{- range $name, $field := dict "KAFKA_BROKER_HOST" "host" "KAFKA_BROKER_PORT" "port" -}}
    {{- if hasKey $.env $name -}}
      {{- $value := get $.env $name -}}
      {{- $_ := set $endpoint $field (default "" $value.value) -}}
    {{- end -}}
  {{- end -}}
{{ toYaml $endpoint }}
{{- end -}}
