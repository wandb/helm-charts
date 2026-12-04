{{/* Called from the agent-pulse subchart; Values contains its local settings. */}}
{{- define "wandb.agentPulseEnvs" -}}
  {{- if and (empty .Values.image.tag) (empty .Values.image.digest) -}}
    {{- fail "agent-pulse requires an explicit image.tag or image.digest" -}}
  {{- end -}}
  {{- $apiURL := .Values.routing.apiBaseUrl -}}
  {{- if not $apiURL -}}
    {{- if .Values.global.api.enabled -}}
      {{- $apiURL = printf "http://%s-api:8081" .Release.Name -}}
    {{- else -}}
      {{- $apiURL = printf "http://%s-app:8080" .Release.Name -}}
    {{- end -}}
  {{- end -}}
- name: WANDB_ORIGIN
  value: {{ .Values.global.host | quote }}
- name: WANDB_COOKIE_NAME
  value: {{ .Values.routing.cookieName | quote }}
- name: WANDB_CLIENT_BASE_URL
  value: {{ tpl $apiURL . | quote }}
- name: WEAVE_CLIENT_BASE_URL
  value: {{ tpl (default (printf "http://%s-weave-trace:8722/traces" .Release.Name) .Values.routing.traceBaseUrl) . | quote }}
  {{- if .Values.searchOnly }}
- name: AGENT_LENS_SEARCH_ONLY
  value: "true"
{{ include "wandb.weaveTraceClickhouseEnvs" . }}
  {{- else }}
    {{- if not (hasKey .Values.env "WF_CLICKHOUSE_DATABASE") }}
      {{- range (include "wandb.weaveTraceClickhouseEnvs" . | fromYamlArray) }}
        {{- if eq .name "WF_CLICKHOUSE_DATABASE" }}
{{ toYaml (list .) }}
        {{- end }}
      {{- end }}
    {{- end }}
    {{- $secret := required "agent-pulse.connectionSecret is required" .Values.connectionSecret }}
    {{- range $key := list "DATABASE_URL" "CLICKHOUSE_URL" "CLICKHOUSE_USERNAME" "CLICKHOUSE_PASSWORD" }}
- name: {{ $key }}
  valueFrom:
    secretKeyRef:
      name: {{ $secret | quote }}
      key: {{ $key }}
    {{- end }}
  {{- end }}
{{- end -}}

{{/* Resolve the service using the same subchart context as wandb-base. */}}
{{- define "wandb.agentPulseServiceName" -}}
  {{- $pulse := index .Subcharts "agent-pulse" -}}
  {{- $name := default (include "wandb-base.fullname" $pulse) $pulse.Values.service.name -}}
  {{- tpl $name $pulse | trunc 63 | trimSuffix "-" -}}
{{- end -}}

{{- define "wandb.agentPulseServicePort" -}}
  {{- $port := "" -}}
  {{- range (index .Subcharts "agent-pulse").Values.service.ports -}}
    {{- if eq .name "http" -}}{{- $port = .port -}}{{- end -}}
  {{- end -}}
  {{- required "Agent Pulse search routing requires a Service port named http" $port -}}
{{- end -}}
