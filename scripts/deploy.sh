#!/usr/bin/env bash
# Обновление существующего релиза balance в Yandex Cloud образами из GitHub Actions.
set -euo pipefail

fail() { echo "$*" >&2; exit 1; }
mode=upgrade
case "${1:-}" in
  --check) mode=check ;;
  -h|--help) echo "bash scripts/deploy.sh [--check]   Проверить публикацию и обновить balance. С --check только проверка."; exit 0 ;;
  "") ;;
  *) fail "Использование: bash scripts/deploy.sh [--check]" ;;
esac
(( $# <= 1 )) || fail "Ожидается только --check или запуск без параметров."

cd "$(dirname "${BASH_SOURCE[0]}")/.."
export PATH="$HOME/.local/bin:$PATH"
for tool in git curl jq terraform yc kubectl helm tar; do
  command -v "$tool" >/dev/null || fail "Не найдена команда $tool"
done
source scripts/ci/helm-release.sh

# Входные данные берём из текущего checkout и состояния стенда, без terraform apply.
revision=$(git rev-parse HEAD)
origin=$(git remote get-url origin)
repo=${origin#https://github.com/}
repo=${repo#git@github.com:}
repo=${repo%.git}
[[ "$repo" =~ ^[a-zA-Z0-9_-]+/[a-zA-Z0-9_.-]+$ ]] || fail "Проверьте GitHub remote origin."
YC_CLUSTER_ID=$(terraform -chdir=terraform output -raw cluster_id)
YC_REGISTRY_ID=$(terraform -chdir=terraform output -raw registry_id)
publisher=$(terraform -chdir=terraform output -raw github_publisher_sa_id)
[[ -n "$publisher" ]] || fail "Нет ID аккаунта publisher в Terraform."

github_get() {
  local response code attempt
  for attempt in 1 2 3; do
    # Не смешиваем частичный ответ оборванного запроса с результатом следующего.
    if response=$(curl -fsS --connect-timeout 15 --max-time 40 "https://api.github.com/repos/$repo/$1"); then
      printf '%s\n' "$response"
      return
    else
      code=$?
    fi
    case "$code" in
      6|7|16|18|28|35|52|55|56|92) ;;
      *) break ;;
    esac
    if (( attempt < 3 )); then
      echo "Ошибка связи с GitHub (curl $code). Повторяю запрос..." >&2
      sleep 2
    fi
  done
  fail "GitHub API недоступен (curl $code). Статус публикации неизвестен. Релиз не изменён."
}

echo "Проверяю публикацию $repo, git-$revision"
remote_sha=$(github_get commits/main | jq -er .sha)
[[ "$revision" == "$remote_sha" ]] || fail "HEAD не совпадает с main на GitHub. Проверьте git status и синхронизируйте main."
runs=$(github_get "actions/workflows/ci.yml/runs?branch=main&event=push&head_sha=$revision&per_page=1")
run_id=$(jq -er --arg sha "$revision" '.workflow_runs[0] |
    select(.head_sha == $sha and .status == "completed" and .conclusion == "success") | .id' <<< "$runs") ||
  fail "Для этого коммита ещё нет успешного запуска CI/CD от push в main."
jobs=$(github_get "actions/runs/$run_id/jobs")
jq -e 'any(.jobs[]; .name == "publish / Publish four images" and .conclusion == "success")' <<< "$jobs" >/dev/null ||
  fail "Публикация не подтверждена. Проверьте https://github.com/$repo/actions/runs/$run_id"

artifacts=$(yc cloud-registry artifact list --registry-id "$YC_REGISTRY_ID" --format json)
for component in backend database-service frontend seed; do
  image="balance-$component"
  jq -e --arg image "$image" --arg tag "git-$revision" --arg sa "$publisher" '
    any(.[]; .path == $image and .name == $tag and .status == "ACTIVE"
        and .created_by == $sa and (.modified_by // $sa) == $sa)
  ' <<< "$artifacts" >/dev/null || fail "Нет подтверждённого образа publisher для $image:git-$revision"
  echo "OK $image"
done

# Публикация относится к конкретному SHA. Используем и чарт строго из него.
chart=helm/balance-reconciliation
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
git archive "$revision" "$chart" | tar -xf - -C "$work"
balance_helm_release "$work/$chart" "$revision" "$mode"
