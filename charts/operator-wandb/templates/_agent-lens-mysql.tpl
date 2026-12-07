{{/* Share Gorilla connection references while selecting a Lens-owned database. */}}
{{- define "wandb.agentLensMySQLEnvs" -}}
  {{- if .Values.connectionSecret -}}
    {{- fail "service connectionSecret has moved to global.mysql.agentLens.connectionSecret" -}}
  {{- end -}}
  {{- $mysql := .Values.global.mysql.agentLens -}}
  {{- if $mysql.connectionSecret }}
- name: DATABASE_URL
  valueFrom:
    secretKeyRef:
      name: {{ $mysql.connectionSecret | quote }}
      key: DATABASE_URL
  {{- else }}
    {{- if .Values.global.mysql.rdsIamAuth -}}
      {{- fail "Lens does not support MySQL RDS IAM authentication; set global.mysql.agentLens.connectionSecret to a password-based DATABASE_URL" -}}
    {{- end -}}
    {{- range $env := (include "wandb.mysqlConfigEnvs" . | fromYamlArray) }}
      {{- if ne $env.name "MYSQL_DATABASE" }}
{{ toYaml (list $env) }}
      {{- end }}
    {{- end }}
- name: MYSQL_DATABASE
  value: {{ required "global.mysql.agentLens.database is required" $mysql.database | quote }}
  {{- end }}
{{- end -}}
