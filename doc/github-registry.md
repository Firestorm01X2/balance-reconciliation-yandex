# GitHub Actions и Cloud Registry с JSON-ключом

На шаге 4.4 проверяем вход сервисного аккаунта `publisher`. На шаге 4.5 включаем публикацию четырёх образов при push в `main`. Оба режима работают на GitHub-hosted runner. Доступ к Kubernetes не нужен. Оставьте `BALANCE_CD_ENABLED` выключенным, этот флаг запускает отдельный сценарий с Helm.

## 1. Проверить аккаунт в WSL

Работайте с тем же каталогом и состоянием Terraform, что и при [создании стенда](yandex-cloud-wsl.md). В локальном `terraform/terraform.tfvars` задайте `github_publisher_enabled = true`. Уберите блок `github_repository`, если он остался после ошибки квоты OIDC. Не записывайте ключ в Terraform.

```bash
cd /mnt/c/gitreps/balance-reconciliation-yandex
export PATH="$HOME/.local/bin:$PATH"
yc config get folder-id
terraform -chdir=terraform state list | grep -E 'publisher|push|github'
```

Если уже есть `yandex_iam_service_account.publisher["main"]` и `yandex_cloudregistry_registry_iam_member.push["main"]`, проверьте, что оба ID ниже доступны. После ошибки квоты при создании федерации следующий план может убрать только устаревший output `github_oidc_subject`. Повторный `apply` для получения ключа в таком случае не требуется.

Для базового стенда без издателя [проверьте план](../terraform/README.md). Ожидается `2 to add, 0 to change, 0 to destroy`. Примените его только после проверки каталога и обоих ресурсов.

```bash
YC_PUBLISHER_SA_ID="$(terraform -chdir=terraform output -raw github_publisher_sa_id)"
YC_REGISTRY_ID="$(terraform -chdir=terraform output -raw registry_id)"
printf 'YC_PUBLISHER_SA_ID=%s\nYC_REGISTRY_ID=%s\n' "$YC_PUBLISHER_SA_ID" "$YC_REGISTRY_ID"
yc iam service-account get --id "${YC_PUBLISHER_SA_ID:?}" --format json | jq '{name, folder_id}'
yc cloud-registry registry get --id "${YC_REGISTRY_ID:?}" --format json | jq '{name, folder_id, kind, status}'
```

Проверьте суффикс `-publisher` в имени аккаунта, совпадение обоих `folder_id` с учебным каталогом и значения `DOCKER` и `ACTIVE` у реестра.

## 2. Ограничить доступ в GitHub

1. В репозитории откройте **Settings → Environments → New environment** и создайте `balance-registry`.
2. В **Deployment branches and tags** выберите **Selected branches and tags**. Добавьте правило типа **Branch** для `main`. [Правило окружения](https://docs.github.com/en/actions/reference/workflows-and-actions/deployments-and-environments) ограничивает доступ к секрету. Проверяйте изменения в `main`, особенно в `.github/workflows/` и `scripts/ci/`.
3. В **Environment variables** добавьте `YC_PUBLISHER_SA_ID` и `YC_REGISTRY_ID` из предыдущего шага. Второй ID указывается без префикса `registry.yandexcloud.net/`.
4. В **Settings → Secrets and variables → Actions → Variables** пока оставьте `BALANCE_PUBLISH_ENABLED` и `BALANCE_CD_ENABLED` выключенными или незаданными.

## 3. Создать и сохранить ключ

В том же терминале WSL создайте [авторизованный ключ](https://yandex.cloud/ru/docs/iam/operations/authentication/manage-authorized-keys) один раз. Файл появится во временной папке Linux с доступом только для владельца. Команда выводит ID ключа для последующего отзыва. Не отправляйте содержимое файла в чат или Git.

```bash
KEY_DIR="$(mktemp -d)"
KEY_FILE="${KEY_DIR:?}/yc-publisher.json"
(
  set -euo pipefail
  umask 077
  yc iam key create --service-account-id "${YC_PUBLISHER_SA_ID:?}" \
    --description "balance-registry GitHub Actions" --output "$KEY_FILE"
  jq -er --arg sa "$YC_PUBLISHER_SA_ID" 'select(.service_account_id == $sa) | .id' "$KEY_FILE"
)
```

При ошибке остановитесь. Если файл уже создан, используйте его повторно. Сохраните ID ключа для отзыва. Для передачи секрета выберите один способ.

- **Через GitHub CLI**, если `gh` уже авторизован в WSL, [передайте файл через stdin](https://cli.github.com/manual/gh_secret_set). Для форка замените репозиторий.

```bash
gh secret set YC_SA_JSON_CREDENTIALS --env balance-registry \
  --repo Firestorm01X2/balance-reconciliation-yandex < "$KEY_FILE"
```

- **Через браузер без GitHub CLI** откройте **Settings → Environments → balance-registry → Environment secrets → Add environment secret**. Имя секрета — `YC_SA_JSON_CREDENTIALS`. Откройте временный файл командой ниже в Блокноте, скопируйте всё содержимое в поле значения и сохраните. Если включена синхронизация буфера обмена, предпочтителен GitHub CLI. Закройте файл и очистите буфер и его историю.

```bash
notepad.exe "$(wslpath -w "$KEY_FILE")"
```

Убедитесь, что имя секрета появилось в нужном окружении. Удалите локальную копию в том же терминале.

```bash
rm -- "${KEY_FILE:?}"
rmdir -- "${KEY_DIR:?}"
unset KEY_FILE KEY_DIR
```

## 4. Проверить вход без публикации

После отправки [workflow](../.github/workflows/registry.yml) в `main` выберите **Actions → Check Yandex Cloud Registry → Run workflow → main**. Задание сверит аккаунт с JSON, получит временный [IAM-токен](https://yandex.cloud/ru/docs/iam/operations/iam-token/create-for-sa) и прочитает [метаданные реестра](https://yandex.cloud/ru/docs/cloud-registry/api-ref/Registry/get). Ожидается `The Docker registry is accessible and active.` Проверка не выполняет `docker push`.

При ошибке проверьте точное имя окружения, секрет и два ID. Не печатайте ключ или токен в логах. При `403` проверьте роль на нужном реестре.

## 5. Включить автопубликацию

Создайте **переменную репозитория** `BALANCE_PUBLISH_ENABLED` со значением `true` в **Settings → Secrets and variables → Actions → Variables**. Оставьте `BALANCE_CD_ENABLED` выключенным. При следующем push в `main` после тестов и сборки откройте **Actions → CI/CD → publish**. Задание [проверит ревизии и отправит образы](../scripts/ci/push-images.sh) с тегом `git-<полный SHA>`. При ручном запуске и в pull request автопубликация пропускается.

```bash
yc cloud-registry artifact list --registry-id "${YC_REGISTRY_ID:?}"
```

Проверьте общий тег у `balance-backend`, `balance-database-service`, `balance-frontend` и `balance-seed`. Первую запись подтвердит именно успешная публикация. Обновление приложения в кластере выполняется отдельно.

## Отключение и ротация

Для паузы установите `BALANCE_PUBLISH_ENABLED=false`. [Роль издателя](https://yandex.cloud/ru/docs/cloud-registry/security/index) также разрешает удалять артефакты. [Yandex Cloud рекомендует](https://yandex.cloud/ru/docs/security/standard/authentication) менять ключ не реже раза в 90 дней. При плановой замене создайте новый ключ, обновите секрет, проверьте вход и удалите старый ключ по сохранённому ID. При утечке отзовите ключ немедленно.

После защиты удалите ключ у аккаунта `publisher` в Yandex Cloud IAM и секрет `YC_SA_JSON_CREDENTIALS` в GitHub. Удаление файла или секрета само по себе не отзывает ключ.
