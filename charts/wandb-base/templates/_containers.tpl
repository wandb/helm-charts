{{/* Match the container enablement used by Pod rendering and validation. */}}
{{- define "wandb-base.containerEnabled" -}}
  {{- $enabled := true -}}
  {{- if hasKey .container "enabled" -}}
    {{- $enabledValue := .container.enabled -}}
    {{- if kindIs "string" $enabledValue -}}
      {{- $enabled = eq (tpl $enabledValue .root | trim) "true" -}}
    {{- else -}}
      {{- $enabled = $enabledValue -}}
    {{- end -}}
  {{- end -}}
  {{- if $enabled -}}true{{- else -}}false{{- end -}}
{{- end -}}

{{/* Merge resource-bearing layers from lowest to highest precedence.
     Preserve removal markers until every layer has been applied. */}}
{{- define "wandb-base.containerResources" -}}
  {{- $resources := dict -}}
  {{- range $layer := . -}}
    {{- if hasKey $layer "resources" -}}
      {{- if kindIs "invalid" $layer.resources -}}
        {{- $resources = dict -}}
      {{- else -}}
        {{- $resources = mergeOverwrite $resources (deepCopy $layer.resources) -}}
      {{- end -}}
    {{- end -}}
  {{- end -}}
  {{- range $resourceType, $quantities := $resources -}}
    {{- if kindIs "invalid" $quantities -}}
      {{- $_ := unset $resources $resourceType -}}
    {{- else -}}
      {{- range $name, $quantity := $quantities -}}
        {{- if kindIs "invalid" $quantity -}}
          {{- $_ := unset $quantities $name -}}
        {{- end -}}
      {{- end -}}
      {{- if empty $quantities -}}
        {{- $_ := unset $resources $resourceType -}}
      {{- end -}}
    {{- end -}}
  {{- end -}}
{{- toYaml $resources -}}
{{- end -}}

{{/*
  wandb-base.containers should be passed a dict with key `containers` containing the map of containers and a key `root`
  containing the . from the calling context
*/}}
{{- define "wandb-base.containers" -}}
  {{- range $containerName, $containerSource := .containers -}}
    {{- $enabled := eq (include "wandb-base.containerEnabled" (dict "container" $containerSource "root" $.root)) "true" -}}
    {{- if $enabled -}}
      {{- $globalOptOutEnv := false -}}
      {{- $globalOptOutVolumes := false -}}
      {{- $globalOptOut := (default dict $.root.Values.globalOptOut) -}}
      {{- if hasKey $globalOptOut "env" -}}
        {{- if kindIs "string" $globalOptOut.env -}}
          {{- $globalOptOutEnv = eq (tpl $globalOptOut.env $.root | trim | lower) "true" -}}
        {{- else -}}
          {{- $globalOptOutEnv = $globalOptOut.env -}}
        {{- end -}}
      {{- end -}}
      {{- if and (hasKey $globalOptOut "volumes") -}}
        {{- if kindIs "string" $globalOptOut.volumes -}}
          {{- $globalOptOutVolumes = eq (tpl $globalOptOut.volumes $.root | trim) "true" -}}
        {{- else -}}
          {{- $globalOptOutVolumes = $globalOptOut.volumes -}}
        {{- end -}}
      {{- end -}}
      {{- $globalEnv := ternary dict (default dict $.root.Values.global.env) $globalOptOutEnv }}
      {{- $globalExtraEnv := ternary dict (default dict $.root.Values.global.extraEnv) $globalOptOutEnv }}
      {{- $globalEnvFrom := ternary dict (default dict $.root.Values.global.envFrom) $globalOptOutEnv }}
      {{- $globalVolumeMounts := ternary list (default list $.root.Values.global.volumeMounts) $globalOptOutVolumes }}
      {{- $globalVolumeMountTpls := ternary list (default list $.root.Values.global.volumeMountsTpls) $globalOptOutVolumes }}
      {{- $container := dict }}
      {{- $_ := deepCopy $containerSource | merge $container -}}
      {{- $_ = set $container "name" $containerName -}}
      {{- $_ = set $container "globalVolumeMounts" $globalVolumeMounts -}}
      {{- $_ = set $container "globalVolumeMountsTpls" $globalVolumeMountTpls -}}
      {{- $_ = set $container "securityContext" (coalesce $container.securityContext (merge $.root.Values.securityContext $.root.Values.container.securityContext)) -}}
      {{- $profile := include "wandb-base.securityProfile" (dict "root" $.root "podData" $.podData "container" $containerSource) | fromYaml -}}
      {{- if $profile.enabled -}}
        {{- $_ = set $container "securityContext" (include "wandb-base.containerSecurityProfile" (dict "context" $container.securityContext "profile" $profile) | fromYaml) -}}
      {{- end -}}
      {{- $_ = set $container "image" (coalesce $container.image $.root.Values.image) }}
      {{- $_ = set $container "envFrom" (merge (default (dict) ($container.envFrom)) (default (dict) ($.root.Values.envFrom)) $globalEnvFrom) -}}
      {{- $_ = set $container "envFromTpls" (concat (default list $.root.Values.envFromTpls) (default list $container.envFromTpls)) -}}
      {{- $_ = set $container "env" (merge (default (dict) ($container.env)) (default (dict) ($.root.Values.env)) $.root.Values.extraEnv $globalEnv $globalExtraEnv) -}}
      {{- $_ = set $container "root" $.root -}}
      {{- if eq $.source "containers" }}
        {{- $sizingInfo := fromYaml (include "wandb-base.sizingInfo" $.root) -}}
        {{- $resourceLayers := list (dict "resources" $sizingInfo.resources) $.root.Values $containerSource -}}
        {{- $_ = set $container "resources" (include "wandb-base.containerResources" $resourceLayers | fromYaml) -}}

        {{- if $sizingInfo.env }}
          {{- $_ = set $container "env" (merge (default (dict) ($container.env)) (default (dict) ($sizingInfo.env))) -}}
        {{- end -}}
      {{- end -}}

      {{- /* Render shared and container-specific env templates. */ -}}
      {{- $envTpls := list }}
      {{- if $.root.Values.envTpls -}}
        {{- range $.root.Values.envTpls }}
          {{- $envTpls = concat $envTpls (tpl . $.root | fromYamlArray) -}}
        {{- end -}}
      {{- end -}}

      {{- $containerEnvTpls := list }}
      {{- if $container.envTpls -}}
        {{- range $container.envTpls }}
          {{- $containerEnvTpls = concat $containerEnvTpls (tpl . $.root | fromYamlArray) -}}
        {{- end -}}
      {{- end -}}

      {{- /* Container templates override shared templates by variable name. */ -}}
      {{- range $containerEnvVar := $containerEnvTpls }}
        {{- range $envVar := $envTpls }}
          {{- if eq $containerEnvVar.name $envVar.name -}}
            {{- $envTpls = without $envTpls $envVar -}}
          {{- end -}}
        {{- end -}}
      {{- end -}}
      {{- $envTpls = concat $envTpls $containerEnvTpls -}}

      {{- /* Explicit env values override all rendered env templates. */ -}}
      {{- range $index, $envVar := $envTpls }}
        {{- if hasKey $container.env $envVar.name -}}
          {{- $envTpls = without $envTpls $envVar -}}
        {{- end -}}
      {{- end -}}
      {{- $_ = set $container "envTpls" $envTpls -}}

      {{- /* Prerender portsTpls and merge them into the static ports list so that
             conditional ports (e.g. lumen) can be omitted entirely when empty */ -}}
      {{- $ports := default list $container.ports }}
      {{- if $container.portsTpls -}}
        {{- range $container.portsTpls }}
          {{- $renderedPorts := tpl . $.root }}
          {{- if trim $renderedPorts }}
            {{- $ports = concat $ports ($renderedPorts | fromYamlArray) -}}
          {{- end }}
        {{- end -}}
      {{- end -}}
      {{- $_ = set $container "ports" $ports -}}

      {{ include "wandb-base.container" $container }}
    {{- end -}}
  {{- end -}}
{{- end -}}

{{- define "wandb-base.container" }}
- name: {{ .name }}
  {{- if .command }}
  command:
    {{- toYaml .command | nindent 4 }}
  {{- end }}
  {{- if .args }}
  args:
    {{- toYaml .args | nindent 4 }}
  {{- end }}
  envFrom:
  {{- if .envFrom }}
    {{- tpl (include "wandb-base.envFrom" . | nindent 4) $.root }}
  {{- end }}
  {{- range .envFromTpls }}
    {{- with tpl . $.root | trim }}
      {{- . | nindent 4 }}
    {{- end }}
  {{- end }}
  env:
  {{- if .envTpls }}
    {{- .envTpls | toYaml | nindent 4 }}
  {{- end }}
  {{- if .env }}
    {{- tpl (include "wandb-base.env" . | nindent 4) $.root }}
  {{- end }}
  {{- if .securityContext }}
  securityContext:
    {{- toYaml .securityContext | nindent 4 }}
  {{- end }}
  {{- $repository := .image.repository }}
  {{- if $.root.Values.global.repositoryPrefix }}
    {{- $repository = printf "%s/%s" $.root.Values.global.repositoryPrefix $repository }}
  {{- end }}

  {{- if .imageTpl }}
  image:
  {{ tpl .imageTpl $.root | nindent 4 }}
  {{- else if .image.digest }}
  image: "{{ $repository }}@{{ .image.digest }}"
  {{- else if .image.tag }}
  image: "{{ $repository }}:{{ .image.tag }}"
  {{- else }}
  image: "{{ $repository }}:latest"
  {{- end }}
  imagePullPolicy: {{ .image.pullPolicy }}
  {{- with .ports }}
  ports:
    {{- toYaml . | nindent 4 }}
  {{- end }}
  {{- if .livenessProbe }}
  livenessProbe:
    {{- toYaml .livenessProbe | nindent 4 }}
  {{- end }}
  {{- if .readinessProbe }}
  readinessProbe:
    {{- toYaml .readinessProbe | nindent 4 }}
  {{- end }}
  {{- if .startupProbe }}
  startupProbe:
    {{- toYaml .startupProbe | nindent 4 }}
  {{- end }}
  {{- if .lifecycle }}
  lifecycle:
    {{- toYaml .lifecycle | nindent 4 }}
  {{- end }}
  {{- if .resources }}
  resources:
    {{- toYaml .resources | nindent 4 }}
  {{- end }}
  {{- $localVolumeMounts := default list .volumeMounts }}
  {{- $localVolumeMountTpls := default list .volumeMountsTpls }}
  {{- $volumeMountNames := list }}
  {{- $combinedVolumeMounts := list }}
  {{- range $volumeMount := $localVolumeMounts }}
    {{- $combinedVolumeMounts = append $combinedVolumeMounts $volumeMount }}
    {{- if and (kindIs "map" $volumeMount) (hasKey $volumeMount "name") }}
      {{- $volumeMountNames = append $volumeMountNames $volumeMount.name }}
    {{- end }}
  {{- end }}
  {{- range $volumeMount := .globalVolumeMounts }}
    {{- if and (kindIs "map" $volumeMount) (hasKey $volumeMount "name") }}
      {{- if not (has $volumeMount.name $volumeMountNames) }}
        {{- $combinedVolumeMounts = append $combinedVolumeMounts $volumeMount }}
        {{- $volumeMountNames = append $volumeMountNames $volumeMount.name }}
      {{- end }}
    {{- else }}
      {{- $combinedVolumeMounts = append $combinedVolumeMounts $volumeMount }}
    {{- end }}
  {{- end }}
  {{- $combinedVolumeMountTpls := concat $localVolumeMountTpls .globalVolumeMountsTpls }}
  {{- if or $combinedVolumeMounts $combinedVolumeMountTpls }}
  volumeMounts:
    {{- range $combinedVolumeMountTpls }}
{{ tpl . $.root | indent 4 }}
    {{- end }}
    {{- if $combinedVolumeMounts }}
{{ tpl (toYaml $combinedVolumeMounts | nindent 4) $.root }}
    {{- end }}
  {{- end }}
{{- end }}

{{- define "wandb-base.env" -}}
  {{- range $key, $value := .env -}}
    {{- if kindIs "map" $value }}
- name: {{ $key }}
{{- toYaml $value | nindent 2 }}
    {{- else }}
- name: {{ $key }}
  value: {{ toString $value | quote }}
    {{- end -}}
  {{- end -}}
{{- end -}}

{{- define "wandb-base.envFrom" -}}
  {{- range $key, $value := .envFrom }}
- {{ $value }}:
    name: {{ $key }}
  {{- end }}
{{- end }}
