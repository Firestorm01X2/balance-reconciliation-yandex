# Развёртывание стенда через Helm в WSL 2

Стенд запускается в локальном кластере k3d. После установки откройте [Streamlit](http://localhost:18559/) в браузере Windows. Для этой проверки не нужен доступ к Yandex Cloud.

Команды проверялись в Ubuntu 22.04 с Docker Desktop, k3d 5.8.3, kubectl 1.30.2 и Helm 3.16.2. Выполняйте блоки по порядку в одном терминале Bash. Если стенд уже установлен, выполните шаги 1 и 3, затем переходите к шагу 6.

## 1. Проверить окружение

Запустите Docker Desktop с Linux-контейнерами и включите интеграцию WSL для Ubuntu. Откройте Ubuntu в Windows Terminal или выполните `wsl -d Ubuntu` из PowerShell. Дальше все команды выполняются в Ubuntu.

```bash
cd /mnt/c/gitreps/balance-reconciliation-yandex
CHART=./helm/balance-reconciliation
docker version
kubectl version --client
helm version --short
k3d version
k3d cluster list
```

Если проект лежит в другом каталоге, замените путь в `cd`. В выводе `docker version` должны быть разделы Client и Server. Если виден только Client, проверьте Docker Desktop и интеграцию с дистрибутивом Ubuntu.

## 2. Создать кластер один раз

Если `balance-local` уже работает, пропустите этот шаг. Если он остановлен, выполните `k3d cluster start balance-local`. Для нового кластера нужны свободные порты 16559 и 18559.

```bash
k3d cluster create balance-local \
  --servers 1 --agents 0 \
  --api-port 127.0.0.1:16559 \
  -p "127.0.0.1:18559:80@loadbalancer" \
  --kubeconfig-update-default=false \
  --kubeconfig-switch-context=false
```

Порт 16559 ведёт к Kubernetes API. Порт 18559 принимает HTTP-запросы и передаёт их через балансировщик k3d в Traefik.

## 3. Подключиться из текущего терминала

k3d создаёт отдельный файл kubeconfig. Переменная `KUBECONFIG` действует в этой сессии Bash. В новом терминале повторите шаги 1 и 3.

```bash
export KUBECONFIG="$(k3d kubeconfig write balance-local)"
kubectl config current-context
kubectl get nodes
kubectl get storageclass,ingressclass
```

Перед продолжением убедитесь, что активен **`k3d-balance-local`**, узел имеет статус `Ready`, а в списке есть `local-path` и `traefik`. При первом запуске установка системных компонентов может занять несколько минут.

## 4. Собрать образы и импортировать их в k3d

Профиль [values-local.yaml](values-local.yaml) задаёт `imagePullPolicy: Never` для приложения. После сборки импортируйте образы из Docker в хранилище узла k3d.

```bash
TAG=local
docker build -t "balance-backend:$TAG" ./backend
docker build -t "balance-database-service:$TAG" ./database_service
docker build -t "balance-frontend:$TAG" ./frontend
docker build -t "balance-seed:$TAG" ./seed
docker image inspect postgres:15 >/dev/null 2>&1 || docker pull postgres:15

k3d image import \
  "balance-backend:$TAG" "balance-database-service:$TAG" \
  "balance-frontend:$TAG" "balance-seed:$TAG" postgres:15 \
  -c balance-local
```

Проверьте, что все четыре сборки завершились успешно и k3d сообщил об импорте пяти образов. При изменении кода повторите этот шаг с новым тегом, например `TAG=local-v2`, затем выполните шаги 5 и 6. Новый тег запускает обновление Pod даже при неизменных шаблонах чарта.

## 5. Установить или обновить релиз

```bash
helm lint "$CHART" --strict -f "$CHART/values-local.yaml"
helm upgrade --install balance "$CHART" \
  --kube-context k3d-balance-local \
  -n balance --create-namespace \
  -f "$CHART/values-local.yaml" \
  --set-string images.tag="${TAG:?Задайте тег из шага 4}" \
  --wait --wait-for-jobs --timeout 8m
```

Ожидаемый результат — `STATUS: deployed`. Helm ждёт готовности приложения и завершения Job загрузчика. Если установка не завершилась, проверьте события и логи из шага 6.

## 6. Проверить приложение и данные

```bash
helm list -n balance
kubectl get pods,svc,ingress,pvc,jobs -n balance
kubectl logs -n balance -l app.kubernetes.io/component=seed --tail=15
helm test balance -n balance
curl -fsS http://localhost:18559/_stcore/health
```

| Проверка | Ожидаемый результат |
| --- | --- |
| Backend, Database Service, Frontend и PostgreSQL | По одному Pod со статусом `Running` и готовностью `1/1` при первой установке |
| PVC `data-balance-pg-0` | `Bound`, размер 1 GiB |
| Загрузчик | Job со статусом `Complete`, Pod со статусом `Completed` |
| `helm test` | `Phase: Succeeded`. Проверены Streamlit, пять моделей, 17 периодов без дублей и расчёт по Excel |
| `curl` | Ответ `ok` через Ingress |

Откройте [http://localhost:18559/](http://localhost:18559/) в Windows. Для маршрута Ingress используйте имя **localhost**. В калькуляторе выберите **Пример 1**, нажмите **Рассчитать баланс** и откройте **Результаты**. Ожидаются GTst около 0,1529, сумма квадратов поправок 0,31106054 и максимальная невязка меньше 0,000001 т/ч.

При старте загрузчик может несколько раз вывести `Connection refused`, пока Database Service готовится к работе. Проверьте итоговый статус Job. При `ErrImageNeverPull` проверьте тег и повторите импорт из шага 4. Для диагностики выполните

```bash
kubectl get events -n balance --sort-by=.metadata.creationTimestamp
kubectl logs -n balance deployment/balance-database-service --tail=30
```

Если `helm test` завершился ошибкой, посмотрите `kubectl logs -n balance pod/balance-check`. Для проверки интерфейса в обход Ingress запустите в отдельном терминале после шага 3 команду `kubectl port-forward -n balance svc/balance-frontend 8501:8501` и откройте [http://127.0.0.1:8501/](http://127.0.0.1:8501/).

## 7. Проверить масштабирование и откат

Сначала запомните номер текущей рабочей ревизии из `helm history`. При первой установке это 1. Следующая команда увеличит число реплик солвера до трёх и сохранит остальные настройки релиза.

```bash
helm history balance -n balance
helm upgrade balance "$CHART" -n balance --reuse-values \
  --set apps.backend.replicas=3 --wait --wait-for-jobs --timeout 8m
kubectl get deployment balance-backend -n balance
helm test balance -n balance
kubectl top pods -n balance
```

Ожидайте `3/3` в столбце READY. Сбор первых метрик может занять некоторое время. Для отката замените `1` на номер рабочей ревизии, если он другой.

```bash
helm rollback balance 1 -n balance --wait --wait-for-jobs --timeout 8m
helm history balance -n balance
kubectl get pods -n balance
helm test balance -n balance
```

После отката к первой установке останется одна реплика Backend. Helm создаст новую ревизию, а Job получит имя из восстановленного манифеста. Данные PostgreSQL сохранятся.

## 8. Остановить или удалить стенд

Для паузы с сохранением приложения и данных выполните `k3d cluster stop balance-local`. Чтобы продолжить, выполните `k3d cluster start balance-local`, затем шаги 3 и 6.

Чтобы удалить только релиз, оставив том и пароль PostgreSQL для повторной установки, используйте

```bash
helm uninstall balance --kube-context k3d-balance-local -n balance --wait
kubectl get pvc,secret -n balance
```

При повторной установке используйте те же имена релиза и namespace. Сохраните PVC `data-balance-pg-0` и Secret `balance-db-auth` вместе.

**Полное удаление кластера уничтожит и данные локального тома.** Если они больше не нужны, выполните `k3d cluster delete balance-local`. Закройте терминал, чтобы завершить сеанс с отдельным kubeconfig.
