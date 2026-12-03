{{- define "wandb.agentLensClickhouseDatabaseEnv" -}}
  {{- range $env := include "wandb.weaveTraceClickhouseEnvs" . | fromYamlArray -}}
    {{- if eq $env.name "WF_CLICKHOUSE_DATABASE" -}}
{{- toYaml (list $env) -}}
    {{- end -}}
  {{- end -}}
{{- end -}}
