{{- define "wandb.weaveDDService" -}}
  {{- $container := .Values.containers.weave -}}
  {{- $sizing := include "wandb-base.sizingInfo" . | fromYaml -}}
  {{- $env := merge (dict) ($container.env | default dict) (.Values.env | default dict) (.Values.extraEnv | default dict) -}}
  {{- $optOut := index (.Values.globalOptOut | default dict) "env" | default false -}}
  {{- if ne "true" (tpl ($optOut | toString) . | trim | lower) -}}
    {{- $env = merge $env (.Values.global.env | default dict) (.Values.global.extraEnv | default dict) -}}
  {{- end -}}
  {{- $env = merge $env ($sizing.env | default dict) -}}
  {{- $enabled := index $env "WEAVE_ENABLE_DATADOG" | default "" -}}
  {{- if kindIs "map" $enabled -}}
    {{- $enabled = index $enabled "value" | default "" -}}
  {{- end -}}
  {{- if has ($enabled | toString | lower) (list "true" "1" "t") -}}
    {{- $service := "weave-python" -}}
    {{- if hasKey $env "DD_SERVICE" -}}
      {{- $service = index $env "DD_SERVICE" -}}
      {{- if kindIs "map" $service -}}
        {{- $service = index $service "value" | default "" -}}
      {{- end -}}
    {{- end -}}
    {{- $service | toString -}}
  {{- end -}}
{{- end -}}

{{- define "wandb.weaveDDLabels" -}}
  {{- with include "wandb.weaveDDService" . }}
tags.datadoghq.com/service: {{ . | quote }}
  {{- end -}}
{{- end -}}

{{- define "wandb.weaveDDEnvs" -}}
  {{- with include "wandb.weaveDDService" . }}
- name: DD_SERVICE
  value: {{ . | quote }}
- name: DD_SERVICE_MAPPING
  value: {{ printf "flask:%[1]s,graphql:%[1]s,unnamed-python-service:%[1]s,requests:%[1]s" . | quote }}
  {{- end -}}
{{- end -}}
