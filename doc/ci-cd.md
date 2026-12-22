# CI/CD через GitHub Actions

После отправки [workflow](../.github/workflows/ci.yml) в GitHub откройте **Actions → CI/CD**. По умолчанию выполняются пять заданий проверок и сборки. Публикация и деплой пропускаются.

| Событие | Тесты, Terraform, Helm, сборка четырёх образов | Публикация и деплой |
| --- | --- | --- |
| Push в рабочую ветку | Да | Нет |
| Pull request | Да | Нет |
| Push в `main`, включая merge | Да | Публикация при `BALANCE_PUBLISH_ENABLED=true`. Если `BALANCE_CD_ENABLED=true`, вместо неё выполняется публикация с деплоем на выделенном runner |
| Actions → CI/CD → Run workflow | Да | Только для `main` при `BALANCE_CD_ENABLED=true` |
| Actions → Check Yandex Cloud Registry → Run workflow | Нет | Только проверка доступа из `main`, без публикации |

Фильтров по изменённым файлам нет. Push в ветку открытого PR может запустить обе проверки. В Cloud Registry старые версии сохраняются.

## Проверки и сборка

- [Скрипт тестов](../scripts/ci/test-python.sh) запускает `backend/tests`, `database_service/tests` и `seed.test_seed` в отдельных окружениях Python 3.11. Сервисам требуются разные версии зависимостей.
- Terraform проверяет формат, инициализирует провайдер по lock-файлу, выполняет `validate` и тесты с имитацией провайдера. У CI нет доступа к локальному состоянию Terraform. Инфраструктурой управляют отдельно.
- Helm проверяет и рендерит локальный и облачный профили.
- После успешных проверок [скрипт сборки](../scripts/ci/build.sh) берёт исходники через `git archive` и собирает `balance-backend`, `balance-database-service`, `balance-frontend` и `balance-seed` для Linux amd64. Общий тег — `git-<полный SHA>`. При включённом CD для `main` GitHub передаёт архив этих образов на runner деплоя.

## Шаги 4.4 и 4.5. Проверить доступ и включить публикацию

Настройте [JSON-ключ в окружении GitHub и проверьте доступ](github-registry.md). После проверки включите переменную репозитория `BALANCE_PUBLISH_ENABLED=true`. Оставьте `BALANCE_CD_ENABLED` выключенным. При следующем push в `main` сборка передаст архив четырёх образов [заданию публикации](../.github/workflows/registry.yml) на GitHub-hosted runner. Кластер и релиз Helm останутся без изменений.

## Обновление из WSL

Шаг 4.6. Решение о выпуске принимает оператор. GitHub Actions уже опубликовал четыре образа. [Скрипт деплоя](../scripts/deploy.sh) использует эти образы без локальной сборки и публикации. Docker, ключ издателя и доступ из GitHub к API Kubernetes для этого шага не требуются.

Нужны работающий [облачный стенд](yandex-cloud-wsl.md) с релизом `balance`, профиль yc для его каталога, локальное состояние Terraform, kubeconfig `~/.kube/balance-yc.yaml` с контекстом `balance-yc`, Git, curl, jq, tar и Helm 3.16+. Выполняйте команды в Bash из корня проекта. Не запускайте несколько обновлений одного релиза одновременно.

Проверка перед выпуском без изменения релиза

```bash
bash scripts/deploy.sh --check
```

Обновление одной командой, включая те же проверки публикации и целевого стенда

```bash
bash scripts/deploy.sh
```

1. Скрипт сверяет локальный `HEAD` с веткой `main` публичного репозитория GitHub из `origin`. Для этого коммита должны успешно завершиться CI/CD от push и задание `publish / Publish four images`. При расхождении проверьте `git status` и синхронизируйте ветку. Если сборка ещё идёт, дождитесь публикации. При недоступности GitHub или превышении лимита API выпуск прервётся.
2. Из Terraform читаются `cluster_id`, `registry_id` и `github_publisher_sa_id`. В Cloud Registry проверяются активные образы backend, database-service, frontend и seed с тегом `git-<полный SHA>` и издателем из Terraform. Скрипт извлекает чарт через `git archive` из того же коммита и проверяет его через `helm lint`. Незакоммиченные правки чарта не войдут в релиз.
3. [Общая часть деплоя](../scripts/ci/helm-release.sh) проверяет состояние кластера, адрес API, каталог, реестр, Secret `balance-postgres` и рабочую ревизию Helm. При `STOPPED` или `STOPPING` скрипт завершится без запуска кластера. В режиме `--check` для работающего кластера Helm симулирует обновление с `--dry-run=server`. При этом новые поды и тесты не запускаются.
4. Обычный запуск выполняет `helm upgrade --atomic --wait --wait-for-jobs`, затем `helm test`. При ошибке обновления Helm попытается откатить релиз. Откат не восстанавливает содержимое PostgreSQL.

### Если оборвалось соединение

При временной сетевой ошибке скрипт один раз повторяет запрос к GitHub API через 2 секунды. Такой же повтор предусмотрен для чтения состояния через kubectl и Helm и для проверки `--dry-run=server`. При повторном сбое скрипт выводит последнюю ошибку. Команды обновления, тестирования и отката запускаются один раз. Если статус публикации узнать не удалось, скрипт останавливается до обновления.

Внутри одного запуска `balance-check` проверяет доступность Streamlit через `/_stcore/health`. При сетевой ошибке или ответе HTTP 502, 503 или 504 под делает до трёх попыток с тайм-аутом 5 секунд и паузой 3 секунды между ними. Если ни одна попытка не удалась, тест завершается с ошибкой. Проверки моделей, смен и расчёта Excel выполняются один раз после ответа HTTP 200.

При ошибке команды `helm test` скрипт сверяет текущую ревизию, статус релиза, реестр, тег и сохранённый результат `balance-check`.

- `Succeeded` подтверждает успех теста. Релиз остаётся на новой версии.
- При `Failed` у теста и у его пода с ожидаемым образом скрипт откатывает релиз к сохранённой ревизии и возвращает ошибку.
- Если подтверждения нет или активна другая ревизия, скрипт возвращает ошибку без отката. Проверьте состояние перед повторным запуском.

```bash
export KUBECONFIG="$HOME/.kube/balance-yc.yaml"
helm history balance --kube-context balance-yc -n balance
helm status balance --kube-context balance-yc -n balance
kubectl --context balance-yc -n balance get pods
```

После ошибки под `balance-check` сохраняется до следующего теста. Чтобы увидеть причину сбоя, выполните `kubectl --context balance-yc -n balance logs balance-check` до повторного запуска. После успешного теста Helm удаляет под. Для проверки прошлой ревизии добавьте к `helm status` параметр `--revision <номер>`.

Для проверки скрипта без облачных учётных данных запустите `bash scripts/checks/test-deploy.sh`. Этот тест также выполняется в CI.

## Альтернативный деплой через выделенный runner

Уже должны существовать [облачный стенд](yandex-cloud-wsl.md), namespace `balance` и Secret `balance-postgres` с ключом `password`. Используйте тот же Secret, что и при первом запуске БД. Настройку runner и переменных выполняет администратор GitHub.

**Репозиторий публичный.** Не подключайте личный WSL с доступом к облаку как общедоступный runner. [GitHub рекомендует использовать self-hosted runners для приватных репозиториев](https://docs.github.com/en/actions/how-tos/manage-runners/self-hosted-runners/add-runners). Условия `if` и метка runner сами по себе не защищают от стороннего workflow. Если нет изолированного runner с ограничением на доверенный workflow, оставьте CD выключенным и используйте ручной запуск из WSL ниже.

1. Предоставьте выделенный Linux x64 runner с метками `self-hosted`, `linux`, `x64` и `balance-yc`. Ограничьте доступ на стороне GitHub конкретным репозиторием и [группой runner для выбранного workflow](https://docs.github.com/en/actions/how-tos/manage-runners/self-hosted-runners/manage-access) `OWNER/REPO/.github/workflows/ci.yml@refs/heads/main`. Защитите `main` от непроверенных изменений. Не запускайте на этом хосте задания из PR.
2. Установите Git, Bash, Docker, jq, Helm 3, kubectl и yc. От имени пользователя runner настройте отдельный профиль yc с правами читать метаданные кластера и реестра, публиковать образы в целевой реестр и управлять релизом в namespace `balance`. Используйте отдельную учётную запись с ограниченными правами. Не переносите в GitHub свой IAM-токен, kubeconfig или пароль PostgreSQL.
3. Подготовьте `$HOME/.kube/balance-yc.yaml` с контекстом `balance-yc` для этого пользователя по шагу 4 [инструкции WSL](yandex-cloud-wsl.md). Проверьте доступ runner к API мастера. Для внешнего подключения в группе безопасности должен быть разрешён его фактический исходящий IPv4 с маской `/32`. У текущей конфигурации Terraform один `admin_ipv4`. Если runner выходит через другой адрес, спланируйте отдельное правило, сохранив доступ администратора.
4. В GitHub откройте **Settings → Environments**. Создайте окружение `balance-yc`, разрешите деплой только из ветки `main`. Укажите переменные окружения из таблицы. Чтобы вручную подтверждать каждую публикацию, добавьте проверяющего в настройках окружения, если это доступно.
5. В **Settings → Secrets and variables → Actions → Variables** создайте переменную **репозитория** `BALANCE_CD_ENABLED` со значением `true`. Она проверяется до назначения runner. Первый запуск выполните через **Run workflow** на `main`. Для отключения публикации удалите эту переменную или установите `false`.

| Переменная окружения `balance-yc` | Команда из корня проекта в WSL |
| --- | --- |
| `YC_CLUSTER_ID` | `terraform -chdir=terraform output -raw cluster_id` |
| `YC_REGISTRY_ID` | `terraform -chdir=terraform output -raw registry_id` |

[Скрипт деплоя](../scripts/ci/deploy.sh) сверяет адрес API и каталог облачных ресурсов, наличие Secret и статус предыдущего релиза. Docker получает временный токен через отдельный credential helper. После публикации выполняются `helm upgrade --install --atomic --wait --wait-for-jobs` и `helm test`. Одновременно разрешён один деплой в `balance-yc`.

Для runner действуют те же [правила проверки теста и отката](#если-оборвалось-соединение). При первой установке предыдущей ревизии нет.

## Резервный сценарий со сборкой и публикацией из WSL

Эти команды **публикуют образы и меняют облачный релиз**. Запускайте их только для проверенного коммита, из корня репозитория с настроенным yc и отдельным kubeconfig. Незакоммиченные правки приложения не войдут в образы. Перед запуском сверьте `git status` и `git log -1`, поскольку Helm использует файлы рабочей копии.

```bash
(
  set -euo pipefail
  YC_CLUSTER_ID="$(terraform -chdir=terraform output -raw cluster_id)"
  YC_REGISTRY_ID="$(terraform -chdir=terraform output -raw registry_id)"
  export YC_CLUSTER_ID YC_REGISTRY_ID
  bash scripts/ci/build.sh
  bash scripts/ci/deploy.sh
)
```

## Проверка результата без изменения релиза

```bash
export KUBECONFIG="$HOME/.kube/balance-yc.yaml"
helm history balance --kube-context balance-yc -n balance
kubectl --context balance-yc -n balance get pods,jobs,pvc
kubectl --context balance-yc -n balance get deploy -o 'custom-columns=NAME:.metadata.name,IMAGE:.spec.template.spec.containers[0].image'
```

Ожидайте `deployed` у последней ревизии и общий тег у трёх Deployment. Четвёртый образ использует Job загрузчика. В тесте Helm проверяются Streamlit, пять моделей, 17 периодов и контрольный расчёт по Excel.
