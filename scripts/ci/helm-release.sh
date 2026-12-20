#!/usr/bin/env bash
# Общая часть для WSL и выделенного runner. Вызывающий скрипт задаёт ID из Terraform.
export KUBECONFIG="$HOME/.kube/balance-yc.yaml"
target=(--kube-context balance-yc -n balance)

balance_check_target() {
  local folder cluster endpoint server status
  folder=$(yc config get folder-id)
  cluster=$(yc managed-kubernetes cluster get --id "${YC_CLUSTER_ID:?}" --format json)
  status=$(jq -er '.status' <<< "$cluster")
  if [[ "$status" != RUNNING ]]; then
    echo "Кластер $YC_CLUSTER_ID в состоянии $status. Для обновления нужен RUNNING." >&2
    exit 1
  fi
  endpoint=$(jq -er '.master.endpoints.external_v4_endpoint' <<< "$cluster")
  server=$(kubectl config view --minify --context balance-yc -o jsonpath='{.clusters[0].cluster.server}')
  if [[ -z "$folder" || "$endpoint" != "$server" || $(jq -r '.folder_id' <<< "$cluster") != "$folder" ]]; then
    echo "Cluster, kubeconfig or yc folder mismatch" >&2
    exit 1
  fi
  yc cloud-registry registry get --id "${YC_REGISTRY_ID:?}" --format json |
    jq -e --arg folder "$folder" '.folder_id == $folder and .kind == "DOCKER" and .status == "ACTIVE"' >/dev/null ||
    { echo "Check registry, status and yc folder" >&2; exit 1; }
  kubectl --context balance-yc -n balance get secret balance-postgres -o name
}

balance_helm_release() {
  local chart=$1 revision=$2 mode=$3 previous
  local opts=(-f "$chart/values-yandex.yaml"
              --set-string "images.registry=registry.yandexcloud.net/$YC_REGISTRY_ID"
              --set-string "images.tag=git-$revision")
  helm lint "$chart" --strict "${opts[@]}"
  balance_check_target
  previous=$(helm list "${target[@]}" --all --filter '^balance$' -o json |
    jq -er 'if length == 0 then "none"
            elif length == 1 and .[0].status == "deployed" then .[0].revision
            else error("Check release status before deploying") end')

  # Из WSL обновляем только существующий стенд. Первичная установка остаётся у runner.
  if [[ "$previous" == none && "$mode" != install-or-upgrade ]]; then
    echo "Нет работающего релиза balance. Для первой установки см. doc/yandex-cloud-wsl.md" >&2
    exit 1
  fi
  echo "balance-yc / balance, текущая ревизия $previous, новый тег git-$revision"
  case "$mode" in
    check)
      helm upgrade balance "$chart" "${target[@]}" "${opts[@]}" --dry-run=server --hide-secret >/dev/null
      echo "Проверка пройдена. Релиз не изменён."
      return ;;
    install-or-upgrade) opts+=(--install) ;;
    upgrade) ;;
    *) echo "Invalid release mode" >&2; exit 1 ;;
  esac

  helm upgrade balance "$chart" "${target[@]}" "${opts[@]}" \
    --atomic --wait --wait-for-jobs --timeout 10m

  if ! helm test balance "${target[@]}" --timeout 3m; then
    if [[ "$previous" != none ]]; then
      echo "Helm test failed, rolling back to revision $previous" >&2
      helm rollback balance "$previous" "${target[@]}" --wait --wait-for-jobs --timeout 10m
    else
      echo "Helm test failed on first install. No previous revision to restore." >&2
    fi
    exit 1
  fi
}
