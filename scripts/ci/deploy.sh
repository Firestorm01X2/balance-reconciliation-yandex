#!/usr/bin/env bash
set -euo pipefail

: "${YC_REGISTRY_ID:?Set YC_REGISTRY_ID}" "${YC_CLUSTER_ID:?Set YC_CLUSTER_ID}"
source scripts/ci/helm-release.sh
revision=$(git rev-parse HEAD)
balance_check_target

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
  bash scripts/ci/push-images.sh "$revision"
)

balance_helm_release helm/balance-reconciliation "$revision" install-or-upgrade
