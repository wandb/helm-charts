{{/* Share Gorilla connection references while selecting a Lens-owned database. */}}
{{- define "wandb.agentLensMySQLEnvs" -}}
  {{- if .Values.connectionSecret -}}
    {{- fail "service connectionSecret has moved to global.mysql.agentLens.connectionSecret" -}}
  {{- end -}}
  {{- $mysql := .Values.global.mysql.agentLens -}}
- name: MYSQL_CREDENTIALS_URL_ENCODED
  value: {{ ternary "false" "true" (not (empty $mysql.connectionSecret)) | quote }}
  {{- if $mysql.connectionSecret }}
    {{- range $field := list
    (dict "env" "MYSQL_HOST" "key" "host")
    (dict "env" "MYSQL_PORT" "key" "port")
    (dict "env" "MYSQL_USER" "key" "user")
    (dict "env" "MYSQL_PASSWORD" "key" "password")
    (dict "env" "MYSQL_DATABASE" "key" "database")
    (dict "env" "MYSQL_TLS_MODE" "key" "tlsMode" "optional" true)
    (dict "env" "MYSQL_CA_CERT_PATH" "key" "caCertPath" "optional" true)
    }}
      {{/* Clear the previous inline value when an upgrade switches to a Secret.
           Kubernetes rejects a nonempty value alongside valueFrom. */}}
- name: {{ $field.env }}
  value: ""
  valueFrom:
    secretKeyRef:
      name: {{ $mysql.connectionSecret | quote }}
      key: {{ $field.key }}
      {{- if $field.optional }}
      optional: true
      {{- end }}
    {{- end }}
  {{- else }}
    {{- if .Values.global.mysql.rdsIamAuth -}}
      {{- fail "Lens does not support MySQL RDS IAM authentication; set global.mysql.agentLens.connectionSecret to a password-based MySQL Secret" -}}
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
