{{- define "wandb.turnSearchProjectionSecret" -}}
  {{- if .Values.global.turnSearch.enabled }}
- name: WEAVE_TURN_SEARCH_PROJECTION_SECRET
  valueFrom:
    secretKeyRef:
      name: {{ required "global.turnSearch.projectionSecret.name is required" .Values.global.turnSearch.projectionSecret.name | quote }}
      key: {{ required "global.turnSearch.projectionSecret.key is required" .Values.global.turnSearch.projectionSecret.key | quote }}
  {{- end }}
{{- end -}}

{{- define "wandb.turnSearchKafkaAuth" -}}
  {{- if and .Values.global.turnSearch.enabled .Values.global.turnSearch.kafkaSasl }}
- name: KAFKA_CLIENT_USER
  value: {{ required "turn search SASL requires global.kafka.user" .Values.global.kafka.user | quote }}
- name: KAFKA_CLIENT_PASSWORD
  valueFrom:
    secretKeyRef:
      name: {{ include "wandb.kafka.passwordSecret" . | quote }}
      key: {{ include "wandb.kafka.passwordSecret.passwordKey" . | quote }}
  {{- end }}
{{- end -}}
