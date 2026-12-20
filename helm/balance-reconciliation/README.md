# Учебный стенд в Kubernetes

Для Ubuntu в WSL 2 выберите [локальный запуск в k3d](README-WSL.md) или [развёртывание в Yandex Cloud](../../doc/yandex-cloud-wsl.md). Ниже приведены команды для PowerShell.

Все команды выполняются в PowerShell 7 из корня репозитория. Нужны Docker с Linux-контейнерами, kubectl, k3d и Helm в PATH. Локальная проверка выполнена с k3d 5.8.3, K3s 1.31.5 и Helm 3.17.3. K3d используется только для локального тестирования. Целевая облачная платформа — Managed Service for Kubernetes.

## 1. Подготовить локальный кластер

По умолчанию k3d устанавливает Traefik и provisioner для StorageClass `local-path`. Выберите свободные порты. Доступ к Ingress и Kubernetes API привязан к loopback. У кластера отдельный kubeconfig, текущий контекст kubectl не меняется.

```powershell
$cluster = 'balance-local'
$kc = "$env:TEMP/$cluster.yaml"
$chart = './helm/balance-reconciliation'
$local = "$chart/values-local.yaml"
k3d cluster create $cluster --servers 1 --agents 0 --api-port 127.0.0.1:16559 -p '127.0.0.1:18559:80@loadbalancer' --kubeconfig-update-default=false --kubeconfig-switch-context=false
k3d kubeconfig get $cluster | Set-Content -Encoding utf8 -LiteralPath $kc
kubectl --kubeconfig $kc get nodes,storageclass,ingressclass
./scripts/k8s/prepare-local.ps1 -Cluster $cluster
```

Скрипт собирает четыре образа из рабочей копии, добавляет `postgres:15` и импортирует их в указанный кластер. Локальный профиль использует `imagePullPolicy: Never` для образов приложения. Повторно создавать кластер для обновления кода не требуется.

## 2. Установить и проверить

```powershell
helm lint $chart --strict -f $local
helm upgrade --install balance $chart --kubeconfig $kc -n balance --create-namespace -f $local --wait --wait-for-jobs --timeout 8m
kubectl --kubeconfig $kc -n balance get pods,svc,ingress,pvc
kubectl --kubeconfig $kc -n balance logs -l app.kubernetes.io/component=seed --tail=10
helm test balance --kubeconfig $kc -n balance
```

Откройте [Streamlit](http://localhost:18559/). Для Ingress важно имя хоста `localhost`. Без Ingress можно выполнить `kubectl --kubeconfig $kc -n balance port-forward svc/balance-frontend 8501:8501` и открыть [порт 8501](http://127.0.0.1:8501/).

| Компонент | Проверка |
| --- | --- |
| PostgreSQL | StatefulSet с одним экземпляром, PVC в состоянии Bound, проверка через pg_isready |
| Database Service | Init-контейнер дожидается соединения с PostgreSQL. Путь `/health` проверяет процесс, `/ready` выполняет запрос к БД |
| Backend | Сервис доступен внутри кластера на порту 8000, проверка по `/health` |
| Frontend | Ingress ведёт только к Streamlit, проверка по `/_stcore/health` |
| Seed Job | На каждой ревизии новая Job добавляет недостающие записи и сверяет расчёт с Excel |

Для долгоживущих контейнеров настроены startup, readiness и liveness probes. Запросы и лимиты CPU и памяти заданы для всех компонентов. Адреса сервисов и параметры вычислений хранятся в ConfigMap. Пароль получают только PostgreSQL и контейнеры Database Service.

Флаги `--wait --wait-for-jobs` позволяют дождаться готовности приложения и завершения загрузки. Успешная Job имеет статус `Complete`, её Pod — `Completed`. Команда `helm test` проверяет доступность Streamlit, наличие каждой из пяти учебных моделей и 17 периодов без дублей и повторно запускает сверку с Excel через Database Service. Успешный тестовый Pod удаляется автоматически. При ошибке смотрите `kubectl --kubeconfig $kc -n balance logs pod/balance-check`. Для запуска без учебных данных задайте `--set seed.enabled=false`. В этом режиме Job и тест учебных данных отключены.

## 3. Обновить

Масштабирование солвера до двух реплик для проверки обновления выполняется вручную.

```powershell
helm upgrade balance $chart --kubeconfig $kc -n balance -f $local --set apps.backend.replicas=2 --wait --wait-for-jobs --timeout 8m
helm history balance --kubeconfig $kc -n balance
helm test balance --kubeconfig $kc -n balance
```

После изменения исходного кода используйте новый тег и передавайте его при следующих обновлениях. Команда ниже применяет число реплик из файла значений.

```powershell
$tag = 'local-v2'
./scripts/k8s/prepare-local.ps1 -Cluster $cluster -Tag $tag
helm upgrade balance $chart --kubeconfig $kc -n balance -f $local --set-string images.tag=$tag --wait --wait-for-jobs --timeout 8m
```

## 4. Удалить релиз или весь локальный стенд

```powershell
helm uninstall balance --kubeconfig $kc -n balance --wait
kubectl --kubeconfig $kc -n balance get pvc,secret
```

При удалении релиза остаются PVC `data-balance-pg-0` и Secret `balance-db-auth`. Для возврата к тем же данным повторите установку с прежними именами релиза и namespace. Сохраните пользователя, имя БД и пароль. Изменение Secret само по себе пароль существующей базы не меняет. При утрате Secret чарт останавливает установку на старый том до восстановления пароля.

**Полное удаление отдельного локального кластера уничтожит и его данные.** Используйте эту команду только для созданного выше учебного кластера, когда данные больше не нужны.

```powershell
k3d cluster delete balance-local
Remove-Item -LiteralPath "$env:TEMP/balance-local.yaml" -ErrorAction SilentlyContinue
```

## 5. Профиль Yandex Cloud

Параметр `frontendNodePort: true` в профиле Yandex Cloud назначает сервису frontend порт `30080` на узлах. Внутренний порт сервиса остаётся `8501`. Доступ из интернета регулирует [отдельное правило Terraform](../../doc/yandex-cloud-wsl.md#временная-ссылка-для-проверяющего). Для k3d параметр по умолчанию выключен.

Профиль [values-yandex.yaml](values-yandex.yaml) предполагает подготовленные кластер, реестр, доступ узлов к образам, StorageClass по умолчанию и Secret `balance-postgres` с ключом `password` в namespace приложения. Имя Secret меняется через `postgres.existingSecret`. При необходимости укажите `imagePullSecrets` и `postgres.storageClass`. Образы в реестре должны называться `balance-backend`, `balance-database-service`, `balance-frontend` и `balance-seed` с общим тегом.

До настройки контроллера, DNS и TLS облачный Ingress выключен. Для публикации предусмотрены `ingress.enabled`, `ingress.className`, `ingress.host`, `ingress.annotations` и `ingress.tls`. Облачное развёртывание использует отдельный профиль без локальных переопределений.

Пример проверки с условным именем реестра без создания ресурсов в облаке:

```powershell
helm lint $chart --strict -f "$chart/values-yandex.yaml" --set-string images.registry=registry.yandexcloud.net/example --set-string images.tag=demo
```

Для установки передайте реальный префикс реестра и тег. Устанавливайте чарт через Helm, чтобы при повторных запусках работал поиск существующего Secret. Не публикуйте вывод `helm template` с локальным сгенерированным паролем.
