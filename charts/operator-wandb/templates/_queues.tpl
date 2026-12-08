{{/*
These are the variables a service can expect
            - name: KAFKA_BROKER_HOST
              value: "{{ include "wandb.kafka.brokerHost" . }}"
            - name: KAFKA_BROKER_PORT
              value: "{{ include "wandb.kafka.brokerPort" . }}"
            - name: KAFKA_CLIENT_USER
              value: "{{ include "wandb.kafka.user" . }}"
            - name: KAFKA_CLIENT_PASSWORD
              valueFrom:
                secretKeyRef:
                  name: {{ include "wandb.kafka.passwordSecret" . }}
                  key: KAFKA_CLIENT_PASSWORD
*/}}

{{/*
Return the kafka client user
*/}}
{{- define "wandb.kafka.user" -}}
  {{- if .Values.kafka.install -}}
{{ .Values.global.kafka.user }}
  {{- end -}}
{{- end -}}

{{/*
Return the kafka client password
*/}}
{{- define "wandb.kafka.password" -}}
  {{- if .Values.kafka.install -}}
{{ .Values.global.kafka.password }}
  {{- end -}}
{{- end -}}

{{/*
Return name of secret where kafka information is stored
*/}}
{{- define "wandb.kafka.passwordSecret" -}}
  {{- if .Values.global.kafka.passwordSecret.name }}
  {{- .Values.global.kafka.passwordSecret.name -}}
  {{- else -}}
  {{- print .Release.Name "-kafka" -}}
  {{- end -}}
{{- end }}

{{/*
Return name of secret where kafka information is stored
*/}}
{{- define "wandb.kafka.passwordSecret.passwordKey" -}}
  {{- if .Values.global.kafka.passwordSecret.name }}
  {{- .Values.global.kafka.passwordSecret.passwordKey -}}
  {{- else -}}
  KAFKA_CLIENT_PASSWORD
  {{- end -}}
{{- end }}

{{/*
Return the kafka broker url port
*/}}
{{- define "wandb.kafka.brokerHost" -}}
  {{- if eq .Values.global.kafka.brokerHost "" -}}
    {{- if .Values.kafka.install -}}
      {{ printf "%s-%s" .Release.Name "kafka" }}
    {{- else if .Values.bufstream.install -}}
      {{- $bufstreamNamespace := default .Release.Namespace .Values.bufstream.namespaceOverride -}}
      {{ printf "bufstream.%s.svc.cluster.local" $bufstreamNamespace }}
    {{- else -}}
bufstream.bufstream.svc.cluster.local
    {{- end -}}
  {{- else -}}
{{ .Values.global.kafka.brokerHost }}
  {{- end -}}
{{- end -}}

{{/*
Return kafka broker url port
*/}}
{{- define "wandb.kafka.brokerPort" -}}
{{- print .Values.global.kafka.brokerPort -}}
{{- end -}}


{{/*
Return the kafka topic name for run-updates-shadow
*/}}
{{- define "wandb.kafka.runUpdatesShadowTopic" -}}
  {{ printf "%s-%s" .Release.Name "run-updates-shadow" | trunc 63 | trimSuffix "-" }}
{{- end -}}

{{/*
Return the number of partitions for run-updates-shadow
*/}}
{{- define "wandb.kafka.runUpdatesShadowNumPartitions" -}}
{{- print .Values.global.kafka.runUpdatesShadowNumPartitions -}}
{{- end -}}

{{- define "wandb.runUpdateShadowTopicProducer" -}}
  {{- if .Values.global.pubSub.enabled -}}
pubsub:/{{ .Values.global.pubSub.project }}/{{ .Values.global.pubSub.runUpdateShadowTopic }}
  {{- else if .Values.global.bufstream.enabled -}}
kafka://$(KAFKA_BROKER_HOST):$(KAFKA_BROKER_PORT)/$(KAFKA_TOPIC_RUN_UPDATE_SHADOW_QUEUE)?num_partitions=$(KAFKA_RUN_UPDATE_SHADOW_QUEUE_NUM_PARTITIONS)
  {{- else -}}
kafka://$(KAFKA_CLIENT_USER):$(KAFKA_CLIENT_PASSWORD)@$(KAFKA_BROKER_HOST):$(KAFKA_BROKER_PORT)/$(KAFKA_TOPIC_RUN_UPDATE_SHADOW_QUEUE)?num_partitions=$(KAFKA_RUN_UPDATE_SHADOW_QUEUE_NUM_PARTITIONS)
  {{- end -}}
{{- end -}}

{{/*
TODO(Zachary B) - Check with dpanzella to see if this is correct.
*/}}
{{- define "wandb.runUpdateShadowQueue" -}}
  {{- if .Values.global.pubSub.enabled -}}
pubsub:/{{ .Values.global.pubSub.project }}/{{ .Values.global.pubSub.runUpdateShadowTopic }}/{{ .Values.pubSub.subscription }}
  {{- else if .Values.global.bufstream.enabled -}}
kafka://$(KAFKA_BROKER_HOST):9092/$(KAFKA_TOPIC_RUN_UPDATE_SHADOW_QUEUE)?consumer_group_id={{ .Values.kafka.consumerGroupId }}&num_partitions=$(KAFKA_RUN_UPDATE_SHADOW_QUEUE_NUM_PARTITIONS)
  {{- else -}}
kafka://$(KAFKA_CLIENT_USER):$(KAFKA_CLIENT_PASSWORD)@$(KAFKA_BROKER_HOST):9092/$(KAFKA_TOPIC_RUN_UPDATE_SHADOW_QUEUE)?consumer_group_id={{ .Values.kafka.consumerGroupId }}&num_partitions=$(KAFKA_RUN_UPDATE_SHADOW_QUEUE_NUM_PARTITIONS)
  {{- end -}}
{{- end -}}

{{/* TODO(dpanzella) - Probably need to make this support kafka as well*/}}
{{- define "wandb.fileStreamStoreProducer" -}}
  {{- if .Values.global.pubSub.enabled -}}
pubsub:/{{ .Values.global.pubSub.project }}/{{ .Values.global.pubSub.filestreamTopic }}
  {{- else -}}
{{ include "wandb.mysql" . }}
  {{- end -}}
{{- end -}}

{{/* TODO(dpanzella) - Probably need to make this support kafka as well*/}}
{{- define "wandb.fileStreamStoreConsumer" -}}
  {{- if .Values.global.pubSub.enabled -}}
pubsub:/{{ .Values.global.pubSub.project }}/{{ .Values.global.pubSub.filestreamTopic }}/{{ .Values.pubSub.subscription }}
  {{- else -}}
{{ include "wandb.mysql" . }}
  {{- end -}}
{{- end -}}

{{/* Scope plaintext auth selection to this consumer; preserve existing Kafka helpers. */}}
{{- define "wandb.kafka.tagScoringUser" -}}
  {{- $bundled := eq (include "wandb.kafka.isBundledHost" (dict "root" . "host" (include "wandb.kafka.brokerHost" . | trim) "port" (include "wandb.kafka.brokerPort" . | trim))) "true" -}}
  {{- $protocol := upper (dig "listeners" "client" "protocol" "PLAINTEXT" .Values.kafka) -}}
  {{- if not (and $bundled (eq $protocol "PLAINTEXT")) -}}
{{ include "wandb.kafka.user" . }}
  {{- end -}}
{{- end -}}

{{/* Recognize the bundled service's standard Kubernetes DNS spellings. References remain opaque. */}}
{{- define "wandb.kafka.isBundledHost" -}}
  {{- $name := printf "%s-kafka" .root.Release.Name -}}
  {{- $namespaced := printf "%s.%s" $name .root.Release.Namespace -}}
  {{- $aliases := list $name $namespaced (printf "%s.svc" $namespaced) (printf "%s.svc.cluster.local" $namespaced) -}}
  {{- $clientPort := dig "service" "ports" "client" 9092 .root.Values.kafka -}}
{{ and .root.Values.kafka.install (has (trimSuffix "." .host) $aliases) (eq (toString .port) (toString $clientPort)) }}
{{- end -}}
