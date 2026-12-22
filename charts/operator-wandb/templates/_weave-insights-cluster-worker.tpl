{{/* Worker-local context; reuse Trace, Redis and Kafka connection owners. */}}
{{- define "wandb.weaveInsightsClusterWorkerEnvs" -}}
  {{- if and (empty .Values.image.tag) (empty .Values.image.digest) -}}
    {{- fail "weave-insights-cluster-worker requires an explicit image.tag or image.digest" -}}
  {{- end -}}
  {{- $container := index .Values.containers "weave-insights-cluster-worker" -}}
  {{- $key := "SERVERLESS_INFERENCE_BASE_URL" -}}
  {{- if hasKey ($container.env | default dict) $key -}}
    {{- fail (printf "Set %s in weave-insights-cluster-worker.env only" $key) -}}
  {{- end -}}
  {{- $value := index ($.Values.env | default dict) $key -}}
  {{- $error := printf "weave-insights-cluster-worker.env.%s requires a nonempty literal or required Secret reference" $key -}}
  {{- if kindIs "string" $value -}}
    {{- $_ := required $error (tpl $value $ | trim) -}}
  {{- else if kindIs "map" $value -}}
    {{- $secret := dig "valueFrom" "secretKeyRef" dict $value -}}
    {{- if not (and (kindIs "string" $secret.name) (kindIs "string" $secret.key)) -}}
      {{- fail $error -}}
    {{- end -}}
    {{- $_ := required $error (tpl ($secret.name | default "" | toString) $ | trim) -}}
    {{- $_ := required $error (tpl ($secret.key | default "" | toString) $ | trim) -}}
    {{- if $secret.optional -}}
      {{- fail (printf "%s must not use an optional Secret reference" $key) -}}
    {{- end -}}
  {{- else -}}
    {{- fail $error -}}
  {{- end -}}
  {{- $sizing := include "wandb-base.sizingInfo" . | fromYaml -}}
  {{- $layers := list (dict "resources" $sizing.resources) .Values $container -}}
  {{- $resources := include "wandb-base.containerResources" (dict "layers" $layers "omitNullQuantities" .Values.omitNullResourceQuantities) | fromYaml -}}
  {{- $cpuLimit := dig "limits" "cpu" "" $resources -}}
  {{- $zeroQuantity := "^[-+]?(0+([.]0*)?|[.]0+)([eE][-+]?[0-9]+|[numkKMGTPE]i?)?$" -}}
  {{- if and (not (empty $cpuLimit)) (not (regexMatch $zeroQuantity (toString $cpuLimit))) }}
    {{/* Bound Numba to the effective container CPU limit rather than all node cores. */}}
- name: NUMBA_NUM_THREADS
  valueFrom:
    resourceFieldRef:
      resource: limits.cpu
  {{- end }}
{{ include "wandb.weaveTraceClickhouseEnvs" . }}
{{ include "wandb.redisEnvs" . }}
- name: WEAVE_REDIS_URL
  value: {{ include "wandb.redis.connectionString" . | trim | quote }}
  {{/* Like Trace's Python workers, omit Kafka auth unless supplied in env. */}}
{{- end -}}
