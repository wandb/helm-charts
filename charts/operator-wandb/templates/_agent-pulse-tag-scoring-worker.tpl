{{/* Called from the worker subchart; Values contains its local settings. */}}
{{- define "wandb.agentPulseTagScoringWorkerEnvs" -}}
  {{- if and (empty .Values.image.tag) (empty .Values.image.digest) -}}
    {{- fail "agent-pulse-tag-scoring-worker requires an explicit image.tag or image.digest" -}}
  {{- end -}}
{{ include "wandb.agentLensMySQLEnvs" . }}
- name: SERVERLESS_INFERENCE_MAX_CONCURRENT_REQUESTS
  value: {{ .Values.maxConcurrentInferenceRequests | quote }}
{{ include "wandb.weaveTraceClickhouseEnvs" . }}
{{- end -}}
