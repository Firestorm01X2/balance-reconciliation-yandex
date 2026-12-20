#!/usr/bin/env bash
set -euo pipefail

: "${YC_REGISTRY_ID:?Set YC_REGISTRY_ID}" "${YC_CLUSTER_ID:?Set YC_CLUSTER_ID}"
export KUBECONFIG="$HOME/.kube/balance-yc.yaml"
revision=$(git rev-parse HEAD)
tag="git-$revision"
registry="registry.yandexcloud.net/$YC_REGISTRY_ID"
chart=helm/balance-reconciliation
target=(--kube-context balance-yc -n balance)

# Не обновлять случайно локальный кластер или другой учебный каталог.
folder=$(yc config get folder-id)
cluster=$(yc managed-kubernetes cluster get --id "$YC_CLUSTER_ID" --format json)
endpoint=$(jq -er '.master.endpoints.external_v4_endpoint' <<< "$cluster")
server=$(kubectl config view --minify --context balance-yc -o jsonpath='{.clusters[0].cluster.server}')
if [[ -z "$folder" || "$endpoint" != "$server" || $(jq -r '.folder_id' <<< "$cluster") != "$folder" ]]; then
  echo "Cluster, kubeconfig or yc folder mismatch" >&2
  exit 1
fi
yc cloud-registry registry get --id "$YC_REGISTRY_ID" --format json |
  jq -e --arg folder "$folder" '.folder_id == $folder and .kind == "DOCKER" and .status == "ACTIVE"' >/dev/null
kubectl --context balance-yc -n balance get secret balance-postgres -o name

# Сохраняем номер рабочей ревизии для отката при ошибке helm test.
releases=$(helm list "${target[@]}" --all --filter '^balance$' -o json)
previous=$(jq -er '
  if length == 0 then "none"
  elif .[0].status == "deployed" then .[0].revision
  else error("Check release status before deploying") end' <<< "$releases")

if [[ -n ${IMAGE_ARCHIVE:-} ]]; then
  docker load --input "$IMAGE_ARCHIVE"
fi

# Временный Docker credential helper выдаёт IAM-токен только для Cloud Registry.
(
  umask 077
  cfg=$(mktemp -d)
  trap 'rm -f -- "$cfg/config.json" "$cfg/docker-credential-balance-yc"; rmdir -- "$cfg"' EXIT
  printf '%s\n' '{"credHelpers":{"registry.yandexcloud.net":"balance-yc"}}' > "$cfg/config.json"
  cat > "$cfg/docker-credential-balance-yc" <<'HELPER'
#!/usr/bin/env bash
set -euo pipefail
[[ "$1" == get && "$(cat)" == registry.yandexcloud.net ]]
yc iam create-token | jq -Rc '{Username:"iam",Secret:.}'
HELPER
  chmod 700 "$cfg/docker-credential-balance-yc"
  export PATH="$cfg:$PATH" DOCKER_CONFIG="$cfg"
  for component in backend database-service frontend seed; do
    image="balance-$component:$tag"
    built=$(docker image inspect -f '{{index .Config.Labels "org.opencontainers.image.revision"}}' "$image")
    if [[ "$built" != "$revision" ]]; then
      echo "Image revision mismatch: $image" >&2
      exit 1
    fi
    docker tag "$image" "$registry/$image"
    docker push "$registry/$image"
  done
)

helm upgrade --install balance "$chart" "${target[@]}" \
  -f "$chart/values-yandex.yaml" \
  --set-string "images.registry=$registry" --set-string "images.tag=$tag" \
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
