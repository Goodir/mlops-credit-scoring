# Мониторинг

## Локально

После [запуска Compose](../README.md#как-запустить) стоит рассчитать оба примера в [форме](http://127.0.0.1:8080) и открыть [Grafana](http://127.0.0.1:3000/d/scoring). Для входа в Grafana и Airflow нужны логин `admin` и пароль из `SCORING_PASSWORD` в `.env`.

| Раздел | Что показывает |
| --- | --- |
| Качество и дрифт по дням | 14 дней [имитации](../dags/README.md#откуда-берутся-данные). Одна точка за день. Пунктиром отмечены пороги переобучения |
| Качество на тесте | [Метрики](../models/quality.csv) и ошибки обеих моделей на одних и тех же 6 000 клиентах |
| A/B | Запросы с запуска API и доля прогнозов дефолта. Повторные запросы тоже учитываются |
| После переобучения | Разница между метриками новой и рабочей модели на одном тесте. Положительное значение означает, что у новой модели метрика выше. До первого переобучения таблица пустая |
| Нагрузка и логи | Время расчета, CPU, память и логи frontend и backend |

Модель A показана синим, B оранжевым. У заявок из формы нет факта дефолта, поэтому на графики качества они не влияют.

- Если нет данных по дням, запустить [scoring_retrain](http://127.0.0.1:8081/dags/scoring_retrain) в Airflow.
- Если нет метрик API, проверить статус `backend` в [Prometheus](http://127.0.0.1:9090/targets). Должно быть `UP`. Метрики обновляются каждые 5 секунд.
- Если нет логов, проверить Alloy. Он отправляет логи в Loki.

## Что делать при алерте

Активные алерты видны в [Alertmanager](http://127.0.0.1:9093). Внешняя рассылка отключена.

| Алерт | Когда срабатывает | Что проверить |
| --- | --- | --- |
| `ScoringDown` | 2 минуты нет метрик API | `docker compose ps`, ответы [/health](http://127.0.0.1:8000/health) и [/metrics](http://127.0.0.1:8000/metrics) |
| `ScoringSlow` | p95 выше 500 мс 5 минут подряд | Какая модель тормозит, сколько запросов и как загружен CPU |
| `ScoringErrors` | От 3 строк ERROR за 5 минут | В Grafana Explore выбрать Loki и найти ошибки по запросу ниже |

```logql
{app="backend"} |= "ERROR"
```

## В Kubernetes

Нужны Helm 3, kubectl, [настроенные окружения](../k8s/README.md) и StorageClass по умолчанию. Prometheus и Loki запрашивают по 10 ГиБ. Метрики хранятся 7 дней, логи 3 дня.

В кластере Prometheus собирает метрики раз в 15 секунд. Статистика A/B охватывает последние 5 минут.

Для установки мониторинга в staging и production выполнить из корня проекта следующие команды.

```bash
helm repo add prometheus-community https://prometheus-community.github.io/helm-charts
helm repo add grafana-community https://grafana-community.github.io/helm-charts
helm repo add grafana https://grafana.github.io/helm-charts
helm repo update
helm upgrade --install obs prometheus-community/kube-prometheus-stack --version 96.10.0 -n monitoring --create-namespace -f monitoring/prometheus.yaml --wait --timeout 10m
kubectl apply -n monitoring -f monitoring/scoring.yaml
helm upgrade --install loki grafana-community/loki --version 22.7.0 -n monitoring -f monitoring/loki.yaml --wait
helm upgrade --install alloy grafana/alloy --version 1.17.0 -n monitoring -f monitoring/alloy.yaml --wait
```

Проверить поды, получить пароль для `admin` и открыть доступ к [Grafana кластера](http://127.0.0.1:3001/d/scoring).

```bash
kubectl -n monitoring get pods
kubectl -n monitoring get secret obs-grafana -o jsonpath='{.data.admin-password}' | base64 -d
kubectl -n monitoring port-forward svc/obs-grafana 3001:80
```

Для доступа к [Alertmanager кластера](http://127.0.0.1:9094) в другом терминале выполнить `kubectl -n monitoring port-forward svc/obs-kube-prometheus-stack-alertmanager 9094:9093`.

При алерте в production стоит проверить поды, масштабирование и историю обновлений. Для staging заменить `scoring-production` на `scoring-staging`.

```bash
kubectl -n scoring-production get pods,hpa
kubectl -n scoring-production describe deploy/backend
helm history scoring -n scoring-production
```

Для отката нужно подставить номер рабочей версии из `helm history` вместо `N` в команду `helm rollback scoring N -n scoring-production --wait`. После отката повторить запрос к `/predict` и убедиться, что алерт погас.
