#!/usr/bin/env bash
set -euo pipefail

revision=$(git rev-parse HEAD)
images=()
for dir in backend database_service frontend seed; do
  image="balance-${dir//_/-}:git-$revision"
  git archive "$revision:$dir" | docker build --platform linux/amd64 \
    --label "org.opencontainers.image.revision=$revision" --tag "$image" -
  images+=("$image")
done

if [[ -n ${IMAGE_ARCHIVE:-} ]]; then
  docker save --output "$IMAGE_ARCHIVE" "${images[@]}"
fi
