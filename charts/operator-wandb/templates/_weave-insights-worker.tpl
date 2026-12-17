{{/* Worker-local context; reuse Trace, Redis and Kafka connection owners. */}}
{{- define "wandb.weaveInsightsWorkerEnvs" -}}
  {{- if and (empty .Values.image.tag) (empty .Values.image.digest) -}}
    {{- fail "weave-insights-worker requires an explicit image.tag or image.digest" -}}
  {{- end -}}
  {{- $container := index .Values.containers "weave-insights-worker" -}}
  {{- range $key := list "SERVERLESS_INFERENCE_BASE_URL" "EMBEDDING_BASE_URL" "EMBEDDING_MODEL" -}}
    {{- if hasKey ($container.env | default dict) $key -}}
      {{- fail (printf "Set %s in weave-insights-worker.env only" $key) -}}
    {{- end -}}
    {{- $value := index ($.Values.env | default dict) $key -}}
    {{- $error := printf "weave-insights-worker.env.%s requires a nonempty literal or required Secret reference" $key -}}
    {{- if kindIs "string" $value -}}
      {{- $_ := required $error (tpl $value $ | trim) -}}
    {{- else if kindIs "map" $value -}}
      {{- $secret := dig "valueFrom" "secretKeyRef" dict $value -}}
      {{- $_ := required $error $secret.name -}}
      {{- $_ := required $error $secret.key -}}
      {{- if $secret.optional -}}
        {{- fail (printf "%s must not use an optional Secret reference" $key) -}}
      {{- end -}}
    {{- else -}}
      {{- fail $error -}}
    {{- end -}}
  {{- end -}}
{{ include "wandb.weaveTraceClickhouseEnvs" . }}
{{ include "wandb.redisEnvs" . }}
- name: WEAVE_REDIS_URL
  value: {{ include "wandb.redis.connectionString" . | trim | quote }}
- name: KAFKA_CLIENT_PASSWORD
  valueFrom:
    secretKeyRef:
      name: {{ include "wandb.kafka.passwordSecret" . | quote }}
      key: {{ include "wandb.kafka.passwordSecret.passwordKey" . | quote }}
      optional: true
{{- end -}}
