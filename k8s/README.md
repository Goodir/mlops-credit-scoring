# Kubernetes и GitHub Actions

[Helm-чарт](templates) запускает две копии frontend. Для backend HPA меняет число копий от 2 до 6, чтобы загрузка CPU в среднем была около 70% от запрошенных 250m. [Мониторинг](../monitoring/README.md#в-kubernetes) устанавливается отдельно.

## Подготовка кластера

Нужны Helm 3 и kubectl. Все команды запускаются из корня проекта.

В облаке нужно [создать кластер и установить Traefik](../terraform/README.md). Локально достаточно запустить Minikube и включить сбор метрик.

```bash
minikube start --cni=calico
minikube addons enable metrics-server
```

Следующие команды создадут в кластере два окружения, каждое со своим `AB_SALT`. Долю группы B можно изменить через `bPercent` в [values.yaml](values.yaml).

```bash
for ns in scoring-staging scoring-production; do
  kubectl create namespace "$ns"
  kubectl -n "$ns" create secret generic scoring-ab --from-literal=AB_SALT="$(openssl rand -hex 32)"
done
kubectl top nodes
```

## Проверка в Minikube

```bash
docker build -t scoring-backend:dev .
docker build -t scoring-frontend:dev frontend
minikube image load scoring-backend:dev
minikube image load scoring-frontend:dev
helm upgrade --install scoring k8s -n scoring-staging --atomic --wait --timeout 5m
kubectl -n scoring-staging get pods,hpa
kubectl -n scoring-staging port-forward svc/frontend 18080:80
```

Для проверки можно отправить заявку через [форму](http://127.0.0.1:18080) или выполнить в другом терминале `python3 scripts/smoke.py http://127.0.0.1:18080`. В ответе должны быть версия модели, вероятность и класс.

## Деплой из GitHub

[GitHub Actions](../.github/workflows/ci-cd.yml) собирает образы, проверяет прогнозы и запускает Trivy. В тестовом кластере kind доля группы B меняется с 10% до 20%. До и после обновления проверяется `/predict`. Список подов и загрузку CPU для HPA можно посмотреть в Summary.

Для [деплоя в staging и production](../.github/workflows/deploy.yml) нужно выполнить четыре шага.

1. Настроить свой runner на Linux x64 с Git и kubectl. Добавить его IP в `admin_cidrs`. Если kubeconfig использует `yc`, настроить и его. На этом runner запускать только доверенный код.
2. В GitHub разрешить деплой из `main` в `staging` и `production`. В каждом окружении задать домен в `INGRESS_HOST`, а kubeconfig для своего namespace в формате base64 сохранить в секрете `KUBECONFIG_B64`.
3. Для HTTPS создать в Kubernetes TLS-секрет и указать его имя в `TLS_SECRET`. Для закрытого GHCR создать секрет типа `docker-registry` и указать его имя в `PULL_SECRET`.
4. В переменных репозитория задать `DEPLOY=true`.

При обновлении `main` одни и те же образы из GHCR попадают сначала в staging, затем в production. В каждом окружении `scoring-smoke` вызывает `/predict`. При ошибке проверки или таймауте Helm откатывает обновление.

Установка и rolling update проверены локально в kind. Деплой из GitHub в облако не запускался.
