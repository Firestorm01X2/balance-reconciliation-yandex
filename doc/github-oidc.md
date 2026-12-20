# Альтернативная проверка доступа к Yandex Cloud Registry через OIDC

При исчерпанной квоте федераций используйте [инструкцию для JSON-ключа](github-registry.md). Эта страница описывает только проверку OIDC. Автопубликация в `registry.yml` использует JSON-ключ и сама на OIDC не переключается.

Цель шага — запустить из `main` [ручную проверку](../.github/workflows/oidc-check.yml), получить временный IAM-токен и прочитать сведения о Docker-реестре. [Федерация Yandex Cloud](https://yandex.cloud/ru/docs/iam/tutorials/wlif-github-integration) позволяет обойтись без постоянного ключа сервисного аккаунта. Проверка не публикует образы и не обращается к Kubernetes. Оставьте `BALANCE_CD_ENABLED` выключенным.

## 1. Проверить исходные данные в WSL

Работайте в Ubuntu из корня проекта с тем же состоянием Terraform, которое использовали для [создания стенда](yandex-cloud-wsl.md). Если команда `state list` не показывает существующий кластер и реестр, остановитесь и проверьте каталог проекта и файл состояния.

```bash
cd /mnt/c/gitreps/balance-reconciliation-yandex
export PATH="$HOME/.local/bin:$PATH"
yc config get folder-id
terraform -chdir=terraform state list
git check-ignore terraform/terraform.tfvars
```

Сверьте каталог с `folder_id` в `terraform/terraform.tfvars`. Последняя команда должна вывести путь к файлу. Не добавляйте его и файлы состояния в Git.

Получите публичные данные своего репозитория. Для форка замените значение `REPO`.

```bash
REPO=Firestorm01X2/balance-reconciliation-yandex
curl -fsS "https://api.github.com/repos/$REPO" |
  jq '{owner: .owner.login, owner_id: (.owner.id | tostring), name, repository_id: (.id | tostring)}'
```

В `terraform/terraform.tfvars` проверьте блок `github_repository`. Если его нет, добавьте его один раз по [образцу](../terraform/terraform.tfvars.example). Для исходного репозитория значения такие

```hcl
github_repository = {
  owner         = "Firestorm01X2"
  owner_id      = "17512620"
  name          = "balance-reconciliation-yandex"
  repository_id = "1503210643"
}
```

[Конфигурация Terraform](../terraform/github-oidc.tf) ожидает [формат GitHub с числовыми ID](https://docs.github.com/en/actions/reference/security/oidc#immutable-subject-claims). Проверьте настройки OIDC, если репозиторий создан до 15 июля 2026 года или использует нестандартный `sub`. По умолчанию без блока `github_repository` Terraform не создаёт доступ для GitHub.

## 2. Проверить и применить план

Выполните в том же терминале. Функция получает IAM-токен для запуска Terraform и оставляет его в пределах дочерней оболочки.

```bash
balance_tf() (
  set -euo pipefail
  export TF_CLI_CONFIG_FILE="$PWD/terraform/mirror.tfrc"
  YC_TOKEN="$(yc iam create-token)"
  export YC_TOKEN
  terraform -chdir=terraform "$@"
)
balance_tf init -input=false -lockfile=readonly
balance_tf plan
```

Для базового стенда ожидается **`4 to add, 0 to change, 0 to destroy`**. Если аккаунт и роль уже созданы, Terraform добавит только федерацию и привязку. В результате в плане и состоянии должны быть следующие ресурсы

- отдельная OIDC-федерация для GitHub с `aud` равным `https://github.com/Firestorm01X2/balance-reconciliation-yandex` для исходного проекта
- сервисный аккаунт `publisher`
- привязка аккаунта к точному `sub` ветки `main`
- назначение роли `cloud-registry.artifacts.pusher` на реестр приложения

[Роль pusher](https://yandex.cloud/ru/docs/cloud-registry/security/index#cloud-registry-artifacts-pusher) позволяет в том числе удалять артефакты. Подходящий токен может запросить любое задание с `id-token: write` и теми же `sub` и `aud`. Защитите ветку `main`, проверяйте изменения в `.github/workflows/` и не запускайте в таком задании код из сторонних pull request.

Если план совпадает, запустите следующую команду. Ещё раз сверьте план и подтвердите создание словом `yes`.

```bash
balance_tf apply
```

## 3. Настроить GitHub Actions

После успешного применения получите идентификаторы и ожидаемое значение `sub`.

```bash
terraform -chdir=terraform output -raw github_publisher_sa_id
echo
terraform -chdir=terraform output -raw registry_id
echo
terraform -chdir=terraform output -raw github_oidc_subject
echo
```

Откройте **Settings → Secrets and variables → Actions → Variables → New repository variable**. Создайте две переменные уровня репозитория.

| Переменная | Значение из Terraform |
| --- | --- |
| `YC_PUBLISHER_SA_ID` | `github_publisher_sa_id` |
| `YC_REGISTRY_ID` | `registry_id` без префикса `registry.yandexcloud.net/` |

Для проверки достаточно этих двух ID. Не сохраняйте токены в GitHub. Задание работает без `environment`, поскольку привязка к окружению меняет стандартный `sub`.

## 4. Запустить проверку

После коммита и отправки workflow в `main` откройте **Actions → Check Yandex Cloud OIDC → Run workflow**, выберите `main` и запустите проверку. Для других веток задание будет пропущено.

При успехе в журнале появится `OIDC exchange succeeded. The Docker registry is accessible and active.` Проверка подтверждает обмен токенами и чтение метаданных активного реестра. Право загрузки образов проверяется при первой публикации на следующем шаге.

Если запуск завершился ошибкой, проверьте переменные репозитория, соответствие `github_oidc_subject` фактическому формату GitHub и назначение роли на нужный реестр. Не выводите токены в журнал. При несовпадении `sub` исправьте точную привязку в Terraform, сохраняя ограничение на `main`.
