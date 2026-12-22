#!/usr/bin/env bash
# Тест CLI без учётных данных, Docker, доступа к облаку и Kubernetes.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/../.."
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
export HOME="$work" trace="$work/helm.log"
sha=$(git rev-parse HEAD)
export sha

git() {
  if [[ "$1" == remote ]]; then
    echo https://github.com/example/balance.git
  else
    command git "$@"
  fi
}
terraform() {
  case "$4" in
    cluster_id) echo cluster ;;
    registry_id) echo registry ;;
    github_publisher_sa_id) echo publisher ;;
    *) return 1 ;;
  esac
}
curl() {
  case "${!#}" in
    */commits/main) jq -n --arg sha "$sha" '{sha:$sha}' ;;
    */ci.yml/runs\?*)
      echo "github runs" >>"$trace"
      if [[ "$scenario" == github-down || "$scenario" == github-retry && ! -f "$work/retry" ]]; then
        touch "$work/retry"
        echo 'partial response'
        echo 'curl: (28) timeout' >&2
        return 28
      fi
      jq -n --arg sha "$sha" '{workflow_runs:[{head_sha:$sha,status:"completed",conclusion:"success",id:12}]}' ;;
    */runs/12/jobs)
      jq -n '{jobs:[{name:"publish / Publish four images",conclusion:(if env.scenario=="skipped" then "skipped" else "success" end)}]}' ;;
    *) return 1 ;;
  esac
}
yc() {
  case "$1 $2 $3" in
    "config get folder-id") echo folder ;;
    "managed-kubernetes cluster get")
      jq -n '{folder_id:"folder",master:{endpoints:{external_v4_endpoint:"https://yc"}},
              status:(if env.scenario=="stopped" then "STOPPED" else "RUNNING" end)}' ;;
    "cloud-registry registry get") echo '{"folder_id":"folder","kind":"DOCKER","status":"ACTIVE"}' ;;
    "cloud-registry artifact list")
      jq -n --arg sha "$sha" '["backend","database-service","frontend","seed"] |
        map(select(. != "seed" or env.scenario != "missing") |
          {path:("balance-"+.),name:("git-"+$sha),status:"ACTIVE",created_by:"publisher"})' ;;
    *) return 1 ;;
  esac
}
kubectl() {
  [[ "$KUBECONFIG" == "$HOME/.kube/balance-yc.yaml" && "$*" == *"--context balance-yc"* ]] || return 1
  case "$1" in
    config) if [[ "$scenario" == mismatch ]]; then echo https://other; else echo https://yc; fi ;;
    --context)
      if [[ "$*" == *"get pod balance-check"* ]]; then
        jq -n --arg sha "$sha" '{
          status:{phase:(if env.scenario == "pod-running" then "Running" else "Failed" end)},
          spec:{containers:[{image:("registry.yandexcloud.net/registry/balance-seed:git-"+$sha)}]}}'
      else
        echo "get secret" >>"$trace"
        if [[ "$scenario" == preview && ! -f "$work/secret-retry" ]]; then
          touch "$work/secret-retry"
          echo 'TLS handshake timeout' >&2
          return 1
        fi
        [[ "$*" == *"get secret balance-postgres"* ]] && echo secret/balance-postgres
      fi ;;
    *) return 1 ;;
  esac
}
helm() {
  echo "$*" >>"$trace"
  case "$1" in
    lint) [[ -f "$2/values-yandex.yaml" && "$*" == *"--quiet"* ]] ;;
    list) echo '[{"status":"deployed","revision":"7"}]' ;;
    upgrade)
      echo 'NOTES: upgrade'
      if [[ "$scenario" == upgrade-error ]]; then
        echo 'UPGRADE FAILED' >&2
        return 1
      fi
      [[ "$*" == *"images.tag=git-$sha"* && "$*" == *"images.registry=registry.yandexcloud.net/registry"* ]] &&
      [[ "$*" == *"--kube-context balance-yc -n balance"* ]] ;;
    test)
      echo 'NOTES: test'
      [[ "$scenario" == success || "$scenario" == github-retry ]] ;;
    status)
      if [[ "$scenario" == status-down || "$scenario" == status-retry && ! -f "$work/status-retry" ]]; then
        touch "$work/status-retry"
        echo 'http2: client connection lost' >&2
        return 1
      fi
      jq -n --arg sha "$sha" '{
        version:(if env.scenario=="wrong-release" then 9 else 8 end),
        info:{status:"deployed"},
        config:{images:{tag:("git-"+$sha),registry:"registry.yandexcloud.net/registry"}},
        hooks:[{name:"balance-check",events:["test"],last_run:{
          phase:(if env.scenario=="status-retry" then "Succeeded"
                 elif env.scenario=="unknown" then "Running" else "Failed" end)}}]}' ;;
    rollback) [[ "$2 $3" == "balance 7" ]] ;;
    *) return 1 ;;
  esac
}
docker() { echo "unexpected docker" >>"$trace"; return 1; }
sleep() { :; }
export work
export -f git terraform curl yc kubectl helm docker sleep

check_case() {
  local scenario=$1 expected=$2 result=ok
  export scenario
  shift 2
  : >"$trace"
  bash scripts/deploy.sh "$@" >"$work/output" 2>&1 || result=error
  if [[ "$result" != "$expected" ]] || grep -q '^unexpected docker' "$trace"; then
    cat "$work/output" "$trace" >&2
    exit 1
  fi
  echo "OK $scenario"
}

for issue in skipped missing mismatch stopped github-down; do
  check_case "$issue" error
  if grep -Eq '^(upgrade|rollback|test) ' "$trace"; then exit 1; fi
done
grep -q 'Статус публикации неизвестен' "$work/output"
[[ $(grep -c '^github runs' "$trace") == 2 ]]
[[ $(grep -c 'curl: (28) timeout' "$work/output") == 1 ]]
if grep -q 'ещё нет успешного запуска' "$work/output"; then exit 1; fi
check_case github-retry ok
[[ $(grep -c '^github runs' "$trace") == 2 ]]
if grep -q 'timeout' "$work/output"; then exit 1; fi
grep -q '^test balance ' "$trace"
check_case preview ok --check
[[ $(grep -c '^get secret' "$trace") == 2 ]]
if grep -Eq 'TLS handshake timeout|secret/balance-postgres|NOTES:' "$work/output"; then exit 1; fi
grep -q 'Релиз не изменён' "$work/output"
grep -q '^upgrade .*--dry-run=server' "$trace"
if grep -Eq '^(rollback|test) ' "$trace"; then exit 1; fi
check_case success ok
grep -q 'Тест пройден' "$work/output"
if grep -Eq 'NOTES:|^OK balance-|secret/balance-postgres' "$work/output"; then exit 1; fi
grep -q '^upgrade .*--atomic --wait --wait-for-jobs' "$trace"
grep -q '^test balance ' "$trace"
if grep -q '^rollback ' "$trace"; then exit 1; fi
check_case upgrade-error error
grep -q 'UPGRADE FAILED' "$work/output"
grep -q '^upgrade .*--atomic' "$trace"
[[ $(grep -c '^upgrade ' "$trace") == 1 ]]
if grep -Eq '^(rollback|test) ' "$trace"; then exit 1; fi
check_case test-error error
grep -q '^rollback balance 7 ' "$trace"
check_case status-retry ok
[[ $(grep -c '^status balance ' "$trace") == 2 ]]
[[ $(grep -c '^test balance ' "$trace") == 1 ]]
if grep -q '^rollback ' "$trace"; then exit 1; fi
for issue in status-down wrong-release unknown pod-running; do
  check_case "$issue" error
  grep -q '^status balance ' "$trace"
  if [[ "$issue" == status-down ]]; then
    [[ $(grep -c '^status balance ' "$trace") == 2 ]]
    [[ $(grep -c 'http2: client connection lost' "$work/output") == 1 ]]
  fi
  if grep -q '^rollback ' "$trace"; then exit 1; fi
done
