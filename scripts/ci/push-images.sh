#!/usr/bin/env bash
set -euo pipefail

revision=${1:?Pass the full commit SHA}
[[ "$revision" =~ ^[0-9a-f]{40}$ && "$revision" == "$(git rev-parse HEAD)" ]]
[[ "${YC_REGISTRY_ID:?Set YC_REGISTRY_ID}" =~ ^[a-z0-9]+$ ]]
registry="registry.yandexcloud.net/$YC_REGISTRY_ID"

# Сначала проверяем весь комплект, чтобы не публиковать неполную сборку.
images=()
for component in backend database-service frontend seed; do
  image="balance-$component:git-$revision"
  built=$(docker image inspect -f '{{index .Config.Labels "org.opencontainers.image.revision"}}' "$image")
  if [[ "$built" != "$revision" ]]; then
    echo "Image revision mismatch: $image" >&2
    exit 1
  fi
  images+=("$image")
done

for image in "${images[@]}"; do
  docker tag "$image" "$registry/$image"
  docker push "$registry/$image"
done
