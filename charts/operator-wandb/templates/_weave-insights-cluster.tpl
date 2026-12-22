{{/* Scheduler-local context; reuse the existing Trace and Redis configuration. */}}
{{- define "wandb.weaveInsightsClusterEnvs" -}}
  {{- if and (empty .Values.image.tag) (empty .Values.image.digest) -}}
    {{- fail "weave-insights-cluster requires an explicit image.tag or image.digest" -}}
  {{- end -}}
{{ include "wandb.weaveTraceClickhouseEnvs" . }}
{{ include "wandb.redisEnvs" . }}
- name: WEAVE_REDIS_URL
  value: {{ include "wandb.redis.connectionString" . | trim | quote }}
{{- end -}}
