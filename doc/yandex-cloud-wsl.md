# Ручное развёртывание в Yandex Cloud из WSL 2

Terraform создаёт инфраструктуру в выделенном каталоге. Docker публикует четыре образа в Cloud Registry, Helm устанавливает приложение и PostgreSQL в Managed Kubernetes. Streamlit доступен на компьютере через [127.0.0.1:18501](http://127.0.0.1:18501/). Публичный Ingress выключен.

**Если стенд уже работает**, откройте Ubuntu в Windows Terminal и выполните только эту команду. Если порт уже проброшен, сразу откройте ссылку выше.

```bash
kubectl --kubeconfig "$HOME/.kube/balance-yc.yaml" --context balance-yc \
  -n balance port-forward --address 127.0.0.1 svc/balance-frontend 18501:8501
```

Оставьте терминал открытым. `Ctrl+C` остановит проброс порта. Облачные ресурсы продолжат работать и тарифицироваться. Если файла подключения ещё нет, начните с шагов 1 и 4. Для проверки релиза перейдите к шагу 7, для удаления — к шагу 9.

## 1. Проверить инструменты и учебный каталог

Запустите Docker Desktop с Linux-контейнерами и интеграцией WSL для Ubuntu. Дальше выполняйте команды в **Bash из корня репозитория** в одном терминале. Замените путь к проекту, если он отличается. При ошибке остановитесь и устраните её перед следующим блоком.

```bash
cd /mnt/c/gitreps/balance-reconciliation-yandex
export PATH="$HOME/.local/bin:$PATH"
CHART=helm/balance-reconciliation
command -v git curl openssl jq
docker version
terraform version
yc version
kubectl version --client
helm version --short
yc config profile list
```

Нужны Terraform 1.7+ ветки 1.x, Helm 3 и kubectl, совместимый с выбранным Kubernetes. Для стенда использованы Terraform 1.16.5, yc 1.55.0 и Helm 3.16.2. Если инструментов ещё нет, см. [установку yc](https://yandex.cloud/ru/docs/cli/operations/install-cli) и [установку Terraform](https://yandex.cloud/ru/docs/terraform/quickstart).

Если профиль не настроен, выполните `yc init --no-browser`. Откройте ссылку в браузере Windows, войдите под учебной учётной записью, вернитесь в терминал и выберите существующий каталог. Для [федеративного входа](https://yandex.cloud/ru/docs/cli/operations/authentication/federated-user) используйте выданный курсом идентификатор федерации.

```bash
yc config get cloud-id
yc config get folder-id
yc resource-manager folder get "$(yc config get folder-id)"
yc managed-kubernetes list-versions
```

Сверьте ID и имя каталога с кабинетом курса. Статус должен быть `ACTIVE`. Проверьте наличие версии из `terraform.tfvars` в канале `STABLE`. Вам нужны права создавать ресурсы, назначать роли в каталоге и публиковать образы. Квоты могут быть общими для всего учебного облака.

## 2. Задать параметры и проверить план

Для нового стенда скопируйте [пример](../terraform/terraform.tfvars.example). `cp -n` сохраняет существующий файл. Если инфраструктура уже создана, работайте с её исходным `terraform/terraform.tfstate`. При потере состояния сначала восстановите его.

```bash
curl -4fsS https://ident.me && echo
curl -4fsS https://api.ipify.org && echo
cp -n terraform/terraform.tfvars.example terraform/terraform.tfvars
nano terraform/terraform.tfvars
git check-ignore terraform/terraform.tfvars
```

- Внесите `cloud_id`, `folder_id` и `folder_name` из шага 1.
- В `admin_ipv4` укажите внешний IPv4, с которого kubectl обращается к мастеру, без маски. Замените тестовый `192.0.2.1`. Terraform добавит `/32` для TCP 443 и 6443.
- Начальная конфигурация — `ru-central1-a`, Kubernetes `1.35` и один рабочий узел. В nano сохраните файл через `Ctrl+O`, `Enter` и выйдите через `Ctrl+X`.

**VPN с раздельной маршрутизацией.** У двух сервисов проверки IP могут быть разные маршруты. В нашем случае ipify шёл через VPN, а ident.me и мастер Kubernetes — через Ethernet. Если адреса различаются, уточните маршрут по шагу 8. Не открывайте API для `0.0.0.0/0`.

Функция ниже ограничивает действие настроек зеркала и IAM-токена одной командой Terraform. Повторите её определение в новом терминале перед командами `balance_tf`. Не включайте `set -x` и не записывайте токен в файлы проекта.

```bash
balance_tf() (
  set -euo pipefail
  export TF_CLI_CONFIG_FILE="$PWD/terraform/mirror.tfrc"
  YC_TOKEN="$(yc iam create-token)"
  export YC_TOKEN
  terraform -chdir=terraform "$@"
)

balance_tf init -input=false -lockfile=readonly
terraform -chdir=terraform fmt -check -recursive
terraform -chdir=terraform validate
terraform -chdir=terraform test
balance_tf plan -input=false
```

Для первого запуска ожидается `Plan: 13 to add, 0 to change, 0 to destroy`. Проверьте каталог, зону, роли, размер группы и оба правила `/32`. [Состав инфраструктуры](../terraform/README.md) описан отдельно. План не резервирует квоты.

## 3. Создать инфраструктуру

**С этого шага расходуются ресурсы облака.** Дождитесь повторного показа плана, проверьте его и только затем наберите `yes` английскими буквами без пробелов.

```bash
balance_tf apply
```

Ожидается `Apply complete! Resources: 13 added, 0 changed, 0 destroyed.` При `Apply cancelled` подтвердите заново после повторной проверки плана. Если создание прервалось с ошибкой, сохраните состояние, выполните `terraform -chdir=terraform state list` и `balance_tf plan`. После устранения причины повторите `balance_tf apply` для недостающих ресурсов.

## 4. Подключить kubectl отдельно от k3d

Выполните из корня проекта. При повторном подключении к тому же кластеру можно использовать уже созданный файл. Если кластер пересоздан, сохраните старый kubeconfig под другим именем перед получением нового.

```bash
CLUSTER_ID="$(terraform -chdir=terraform output -raw cluster_id)"
REGISTRY="$(terraform -chdir=terraform output -raw images_registry)"
REGISTRY_ID="$(terraform -chdir=terraform output -raw registry_id)"
yc managed-kubernetes cluster get --id "$CLUSTER_ID" --format json |
  jq '{name, status, health, endpoint: .master.endpoints.external_v4_endpoint}'
yc managed-kubernetes cluster list-nodes --id "$CLUSTER_ID"
yc cloud-registry registry get --id "$REGISTRY_ID"
export KUBECONFIG="$HOME/.kube/balance-yc.yaml"
mkdir -p "$HOME/.kube"
if [[ ! -e "$KUBECONFIG" ]]; then
  yc managed-kubernetes cluster get-credentials --id "$CLUSTER_ID" \
    --external --kubeconfig "$KUBECONFIG" --context-name balance-yc
fi
kubectl config current-context
kubectl config view --minify -o jsonpath='{.clusters[0].cluster.server}' && echo
kubectl cluster-info
kubectl get nodes
kubectl get storageclass
```

Проверьте контекст `balance-yc` и совпадение адреса API с `endpoint` из yc. Кластер должен быть `RUNNING / HEALTHY`, узел — `Ready`, реестр — `ACTIVE`. Для PostgreSQL используется класс хранения по умолчанию, на стенде это `yc-network-hdd`. Доступ через kubeconfig зависит от активной сессии yc.

## 5. Собрать и опубликовать четыре образа

Войдите в [Cloud Registry через Docker CLI](https://yandex.cloud/ru/docs/cloud-registry/operations/docker/authentication). Блок использует отдельный временный каталог конфигурации Docker. При выходе он выполняет `docker logout` и удаляет временный файл конфигурации.

`git archive` берёт исходники из выбранного коммита. Локальные правки в сборку не попадут. Сверьте коммит и реестр. Для сборки другой версии используйте новый тег. При повторной установке уже опубликованной версии задайте её `TAG` и пропустите сборку.

```bash
REV="$(git rev-parse HEAD)"
TAG="git-$(git rev-parse --short HEAD)"
printf '%s\n' "$REGISTRY" "$TAG"
yc cloud-registry artifact list --registry-id "$REGISTRY_ID"
```

```bash
(
  set -euo pipefail
  : "${REGISTRY:?Выполните шаг 4}" "${REV:?Задайте REV}" "${TAG:?Задайте TAG}"
  cfg="$(mktemp -d)"
  trap 'docker --config "$cfg" logout registry.yandexcloud.net >/dev/null 2>&1 || true
        rm -f -- "$cfg/config.json"
        rmdir -- "$cfg"' EXIT
  yc iam create-token | docker --config "$cfg" login --username iam --password-stdin registry.yandexcloud.net
  for dir in backend database_service frontend seed; do
    image="$REGISTRY/balance-${dir//_/-}:$TAG"
    git archive "$REV:$dir" | docker build --platform linux/amd64 \
      --label "org.opencontainers.image.revision=$REV" -t "$image" -
    docker --config "$cfg" push "$image"
  done
)
```

```bash
yc cloud-registry artifact list --registry-id "$REGISTRY_ID" --format json |
  jq -r --arg tag "$TAG" '.[] | select(.name == $tag) | [.path, .status] | @tsv'
```

Должны появиться четыре строки со статусом `ACTIVE` для `balance-backend`, `balance-database-service`, `balance-frontend` и `balance-seed`. PostgreSQL использует `postgres:15`.

## 6. Создать Secret и установить релиз

Проверьте, что кластер и namespace выбраны правильно. При первой установке список релизов пуст, namespace может отсутствовать.

```bash
kubectl config current-context
helm list --kube-context balance-yc -n balance --all
kubectl --context balance-yc -n balance get pvc,secret -o name
```

Создайте namespace и пароль **только при первой установке**. Если namespace уже существует, пропустите первую команду. Если есть Secret `balance-postgres`, сохраните его. Если сохранился PVC, но Secret утерян, восстановите исходный пароль, иначе PostgreSQL отвергнет подключение.

```bash
kubectl --context balance-yc create namespace balance
(
  set -euo pipefail
  password="$(openssl rand -hex 32)"
  printf '%s' "$password" | kubectl --context balance-yc -n balance \
    create secret generic balance-postgres --from-file=password=/dev/stdin
)
```

Установите единый чарт с [облачным профилем](../helm/balance-reconciliation/values-yandex.yaml). Команда также подходит для обновления. Перед обновлением сохраните номер рабочей ревизии из `helm history balance -n balance`.

```bash
(
  set -euo pipefail
  opts=(-f "$CHART/values-yandex.yaml"
        --set-string "images.registry=${REGISTRY:?Выполните шаг 4}"
        --set-string "images.tag=${TAG:?Задайте тег из шага 5}")
  helm lint "$CHART" --strict "${opts[@]}"
  helm upgrade --install balance "$CHART" --kube-context balance-yc -n balance \
    "${opts[@]}" --wait --wait-for-jobs --timeout 10m
)
```

Ожидается `STATUS: deployed`. Helm дождётся готовности сервисов и завершения Job загрузчика. При первой установке PostgreSQL запросит отдельный диск на 10 GiB через PVC. Этот диск создаётся вне Terraform.

## 7. Проверить приложение

В новом терминале сначала выполните `export KUBECONFIG="$HOME/.kube/balance-yc.yaml"` и убедитесь, что выбран контекст `balance-yc`.

```bash
helm list -n balance
kubectl -n balance get pods,svc,pvc,jobs
kubectl -n balance logs -l app.kubernetes.io/component=seed --tail=15
helm test balance --kube-context balance-yc -n balance --timeout 3m
kubectl -n balance top pods
```

| Проверка | Ожидаемый результат |
| --- | --- |
| Backend, Database Service, Frontend, PostgreSQL | Четыре пода `1/1 Running` при одной реплике каждого сервиса |
| `data-balance-pg-0` | `Bound`, 10 GiB |
| Загрузчик | Job `Complete`, под `Completed`, сверка семи потоков и трёх узлов |
| `helm test` | `Phase: Succeeded`. Проверены Streamlit, пять моделей, 17 периодов без дублей и расчёт по Excel |

Для просмотра из Windows запустите проброс порта из начала инструкции. В другом терминале WSL проверьте `curl -fsS http://127.0.0.1:18501/_stcore/health`. Ответ — `ok`.

Откройте [Streamlit](http://127.0.0.1:18501/). На вкладке **Модель завода** загрузите модели из БД. На вкладке **Данные** выберите **[demo] Excel · Пример 1**, загрузите периоды, выберите исходные измерения и нажмите **Рассчитать по данным из БД**. На вкладке **Результаты** должны быть семь потоков, сумма квадратов поправок `0.31106054`, GTst около `0.1529` и невязка меньше `0.000001` т/ч.

### Временная ссылка для проверяющего

В профиле Yandex Cloud Helm выделяет TCP-порт `30080` на рабочих узлах только для Streamlit. По умолчанию Terraform блокирует вход из интернета. Локальный k3d продолжает использовать Ingress.

**Доступ публичный, без пароля и HTTPS.** Используйте только демонстрационные данные. Пока стенд доступен, любой посетитель сможет запускать расчёты. Компьютер с WSL можно выключить, кластер должен работать.

1. После установки или обновления чарта проверьте владельца порта в WSL. Ожидается `balance-frontend` с типом `NodePort` и портами `8501:30080/TCP`. Остальные сервисы должны иметь тип `ClusterIP`.

   ```bash
   export KUBECONFIG="$HOME/.kube/balance-yc.yaml"
   kubectl --context balance-yc -n balance get svc
   ```

2. В локальном `terraform/terraform.tfvars` задайте `public_frontend_enabled = true`. Из корня проекта выполните команды ниже с функцией `balance_tf` из шага 2. Для работающего стенда ожидается изменение только `yandex_vpc_security_group.nodes` на месте. Подтверждайте только добавление входящего TCP 30080 для `0.0.0.0/0`.

   ```bash
   balance_tf plan
   balance_tf apply
   ```

3. Получите текущий адрес рабочего узла и проверьте ответ `ok`. Откройте напечатанную ссылку в браузере перед отправкой. После остановки или замены узла IP может измениться.

   ```bash
   ip=$(kubectl --context balance-yc get nodes -o json | jq -er 'first(.items[].status.addresses[] | select(.type=="ExternalIP") | .address)')
   url="http://${ip:?}:30080/"
   curl -fsS --max-time 10 "${url}_stcore/health" && printf '\n%s\n' "$url"
   ```

**После проверки** задайте `public_frontend_enabled = false` и повторите `balance_tf plan` и `balance_tf apply`. Должно исчезнуть только правило TCP 30080. Повторите внешний запрос и убедитесь, что приложение недоступно извне. Локальный проброс порта продолжит работать. Закройте правило и перед удалением релиза, чтобы порт не достался другому приложению с открытым доступом.

## 8. Диагностика

- **Тайм-аут kubectl.** Сверьте адрес мастера из шага 4 и оба правила `/32`. В PowerShell Windows сравните маршруты к мастеру и сервисам проверки IP командой ниже. Введите только IPv4 мастера без `https://`. Если разные интерфейсы дают разные внешние адреса, используйте адрес интерфейса, через который идёт запрос к мастеру.
- **Смена IP.** Исправьте только `admin_ipv4` в локальном `terraform/terraform.tfvars`. Выполните `balance_tf plan`. Если меняется только `yandex_vpc_security_group.master` на месте, выполните `balance_tf apply`, проверьте план и подтвердите. Повторите `kubectl get nodes`.
- **`ImagePullBackOff`.** Проверьте адрес и тег в описании пода, наличие образа в реестре и роль `cloud-registry.artifacts.puller` у аккаунта узлов.
- **`Connection refused` в начале загрузки.** Загрузчик повторяет запросы, пока стартует Database Service. Проверьте итоговый статус Job и события. При ошибке теста посмотрите `kubectl -n balance logs pod/balance-check`.
- **Порт занят.** Если это уже работающий проброс стенда, откройте страницу. Иначе замените `18501:8501` на `18502:8501` и укажите порт 18502 в браузере.

```powershell
$masterIP = Read-Host "IPv4 мастера Kubernetes"
foreach ($target in @($masterIP, "ident.me", "api.ipify.org")) {
    $ip = [System.Net.Dns]::GetHostAddresses($target) |
        Where-Object AddressFamily -EQ InterNetwork | Select-Object -First 1
    $route = Find-NetRoute -RemoteIPAddress $ip.IPAddressToString | Select-Object -First 1
    "$target -> $($route.InterfaceAlias)"
}
```

События, логи и историю релизов можно посмотреть из Bash.

```bash
kubectl -n balance get events --sort-by=.metadata.creationTimestamp
kubectl -n balance describe pods -l app.kubernetes.io/component=backend
kubectl -n balance logs deployment/balance-database-service --tail=30
helm history balance -n balance
```

## 9. Удалить стенд после демонстрации

**Пропустите этот раздел, пока стенд нужен.** Удаление данных необратимо. Сохраните нужные данные и образы заранее. Для нового терминала восстановите функцию `balance_tf` из шага 2 и переменные из шага 4. Остановите проброс порта, проверьте каталог, адрес кластера, релиз и том.

```bash
yc config get folder-id
kubectl config view --minify -o jsonpath='{.clusters[0].cluster.server}' && echo
helm list --kube-context balance-yc -n balance
kubectl --context balance-yc -n balance get pvc,secret -o name
terraform -chdir=terraform state list
```

**Удалить только приложение.** Кластер, реестр, том PostgreSQL и Secret сохранятся. Для повторной установки с этими данными используйте те же имена релиза, namespace и Secret.

```bash
helm uninstall balance --kube-context balance-yc -n balance --wait --timeout 10m
kubectl --context balance-yc -n balance get pvc,secret -o name
```

**Полностью удалить инфраструктуру.** Сначала проверьте, что в кластере и реестре нет других проектов. Запишите имя PV и ID диска. Дождитесь удаления тома до удаления кластера. При политике `Retain` разберите сохранение или удаление диска отдельно.

```bash
PV="$(kubectl --context balance-yc -n balance get pvc data-balance-pg-0 -o jsonpath='{.spec.volumeName}')"
kubectl --context balance-yc get pv "$PV" -o 'custom-columns=PV:.metadata.name,POLICY:.spec.persistentVolumeReclaimPolicy,DISK:.spec.csi.volumeHandle'
```

Следующие команды удалят данные и пароль PostgreSQL. Выполняйте их только при политике `Delete` и наличии нужных резервных копий.

```bash
kubectl --context balance-yc -n balance delete pvc data-balance-pg-0
kubectl --context balance-yc wait --for=delete "pv/$PV" --timeout=5m
kubectl --context balance-yc -n balance delete secret balance-postgres
```

Сверьте в консоли Yandex Cloud, что диск удалён. Проверьте содержимое реестра. Для очистки удалите только артефакты этого стенда по [инструкции Cloud Registry](https://yandex.cloud/ru/docs/cloud-registry/operations/artifacts/delete).

```bash
yc cloud-registry artifact list --registry-id "$REGISTRY_ID"
balance_tf plan -destroy
```

Для исходной конфигурации ожидается `0 to add, 0 to change, 13 to destroy`. С [аккаунтом публикации](github-registry.md) будет 15 ресурсов, с [федерацией GitHub OIDC](github-oidc.md) — 17. Перед удалением стенда выключите публикацию, отзовите ключ и удалите секрет GitHub. Проверьте все имена перед подтверждением. После подтверждения `yes` Terraform удалит кластер, его группу узлов, реестр, сеть и остальные ресурсы из плана.

```bash
balance_tf destroy
```

Проверьте `terraform -chdir=terraform state list` и отсутствие ресурсов стенда в консоли, включая диски и публичные IP. Если удаление завершилось ошибкой, сохраните состояние, устраните причину и заново проверьте план удаления. Не публикуйте `terraform.tfstate`, резервные копии состояния, `terraform.tfvars`, kubeconfig или токены в Git.
