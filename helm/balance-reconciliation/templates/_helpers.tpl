{{- define "balance.name" -}}
{{- if gt (len .Release.Name) 42 -}}
{{- printf "%s-%s" (.Release.Name | trunc 33 | trimSuffix "-") (.Release.Name | sha256sum | trunc 8) -}}
{{- else -}}
{{- .Release.Name -}}
{{- end -}}
{{- end -}}

{{- define "balance.selector" -}}
app.kubernetes.io/name: {{ .root.Chart.Name }}
app.kubernetes.io/instance: {{ .root.Release.Name | quote }}
app.kubernetes.io/component: {{ .component }}
{{- end -}}

{{- define "balance.image" -}}
{{- $images := .root.Values.images -}}
{{- if and $images.requireRegistry (not $images.registry) -}}
{{- fail "Укажите images.registry для облачного развёртывания" -}}
{{- end -}}
{{- if $images.registry }}{{ trimSuffix "/" $images.registry }}/{{ end -}}
balance-{{ .component }}:{{ required "Укажите images.tag" $images.tag }}
{{- end -}}

{{- define "balance.secret" -}}
{{- default (printf "%s-db-auth" (include "balance.name" .)) .Values.postgres.existingSecret -}}
{{- end -}}

{{- define "balance.pod" -}}
automountServiceAccountToken: false
enableServiceLinks: false
{{- with .Values.imagePullSecrets }}
imagePullSecrets:
  {{- toYaml . | nindent 2 }}
{{- end }}
{{- end -}}

{{- define "balance.probes" -}}
startupProbe:
  {{- toYaml .health | nindent 2 }}
  periodSeconds: 3
  failureThreshold: 40
  timeoutSeconds: 3
readinessProbe:
  {{- toYaml (default .health .ready) | nindent 2 }}
  periodSeconds: 5
  timeoutSeconds: 3
livenessProbe:
  {{- toYaml .health | nindent 2 }}
  periodSeconds: 15
  timeoutSeconds: 5
  failureThreshold: 4
{{- end -}}
