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
  balance_read kubectl --context balance-yc -n balance get secret balance-postgres -o name --request-timeout=40s
}

# Повторяем только чтение и dry-run. Частичные ответы отбрасываем.
balance_read() {
  local response attempt
  for attempt in 1 2 3; do
    if response=$("$@"); then
      printf '%s\n' "$response"
      return
    fi
    if (( attempt < 3 )); then
      echo "Не удалось получить ответ от $1. Повторяю проверку..." >&2
      sleep 2
    fi
  done
  return 1
}

balance_test_phase() {
  local expected=$1 revision=$2
  balance_read helm status balance "${target[@]}" -o json |
    jq -er --arg version "$expected" --arg tag "git-$revision" \
      --arg registry "registry.yandexcloud.net/$YC_REGISTRY_ID" '
      select((.version | tostring) == $version and .info.status == "deployed"
        and .config.images.tag == $tag and .config.images.registry == $registry)
      | [.hooks[]? | select(.events | index("test"))]
      | select(length == 1 and .[0].name == "balance-check")
      | .[0].last_run.phase'
}

balance_helm_release() {
  local chart=$1 revision=$2 mode=$3 previous
  local opts=(-f "$chart/values-yandex.yaml"
              --set-string "images.registry=registry.yandexcloud.net/$YC_REGISTRY_ID"
              --set-string "images.tag=git-$revision")
  helm lint "$chart" --strict "${opts[@]}"
  balance_check_target
  previous=$(balance_read helm list "${target[@]}" --all --filter '^balance$' -o json |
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
      balance_read helm upgrade balance "$chart" "${target[@]}" "${opts[@]}" --dry-run=server --hide-secret >/dev/null
      echo "Проверка пройдена. Релиз не изменён."
      return ;;
    install-or-upgrade) opts+=(--install) ;;
    upgrade) ;;
    *) echo "Invalid release mode" >&2; exit 1 ;;
  esac

  helm upgrade balance "$chart" "${target[@]}" "${opts[@]}" \
    --atomic --wait --wait-for-jobs --timeout 10m

  if helm test balance "${target[@]}" --timeout 3m; then
    return 0
  fi

  # Клиент может потерять соединение уже после сохранения результата теста.
  local expected=1 phase
  if [[ "$previous" != none ]]; then expected=$((previous + 1)); fi
  echo "Команда helm test вернула ошибку. Проверяю balance-check в ревизии $expected." >&2
  phase=$(balance_test_phase "$expected" "$revision") || phase=Unknown
  if [[ "$phase" == Succeeded ]]; then
    echo "Helm подтвердил успех balance-check для ревизии $expected. Откат не нужен."
    return 0
  fi

  # Ошибка наблюдения за подом тоже может привести к фазе Failed в Helm.
  if [[ "$phase" == Failed ]] &&
    balance_read kubectl --context balance-yc -n balance get pod balance-check -o json --request-timeout=40s |
      jq -e --arg image "registry.yandexcloud.net/$YC_REGISTRY_ID/balance-seed:git-$revision" \
        '.status.phase == "Failed" and .spec.containers[0].image == $image' >/dev/null; then
    if [[ "$previous" == none ]]; then
      echo "Тест первой установки не прошёл. Предыдущей ревизии нет." >&2
    else
      echo "Тест не прошёл. Возвращаю ревизию $previous." >&2
      helm rollback balance "$previous" "${target[@]}" --wait --wait-for-jobs --timeout 10m
    fi
  else
    echo "Не удалось подтвердить результат теста. Автоматический откат не выполнен." >&2
    echo "Проверьте helm status balance --kube-context balance-yc -n balance и под balance-check." >&2
  fi
  exit 1
}
