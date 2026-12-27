# Кредитный скоринг

Сервис оценивает вероятность дефолта в следующем месяце по лимиту карты и истории платежей за полгода. Обе модели обучены в PyTorch и работают в API через ONNX Runtime.

## Результаты

В [тестовой выборке](reports/README.md) из 6 000 клиентов было 1 327 дефолтов. При пороге 0,5 модель A нашла 389 из них, а B нашла 493. У B на 68 ложных срабатываний больше.

В [нагрузочном тесте](reports/README.md#нагрузка-и-ab) прошли все 3 000 запросов. При 8 потоках получилось 665 запросов в секунду, p95 составил 23,55 мс.

### Этапы проекта

| Этап | Где смотреть |
| --- | --- |
| 1. Подготовка модели к промышленной эксплуатации | [Обучение, ONNX и оптимизация](01_models.ipynb), [нагрузочное тестирование](02_api.ipynb), [отчёт](reports/) |
| 2. Cloud Infrastructure as Code | [Terraform](terraform/). Конфигурация инфраструктуры Yandex Cloud |
| 3. Контейнеризация и оркестрация | [Dockerfile](Dockerfile), [Docker Compose](compose.yaml), [Kubernetes и Helm](k8s/) |
| 4. Дополненный CI/CD-пайплайн | [GitHub Actions](.github/workflows/), [история запусков](https://github.com/Goodir/mlops-credit-scoring/actions) |
| 5. Мониторинг и observability | [Мониторинг](monitoring/). Prometheus, Grafana, Loki, Alertmanager и инструкции по реагированию на инциденты |
| 6. Мониторинг дрифта и управление моделями | [Проверка дрифта](scripts/drift.py), [метрики качества](scripts/quality.py), [A/B-тестирование](app.py) |
| 7. Пайплайн переобучения и автоматизация | [Airflow DAG](dags/retrain.py), [условия переобучения](dags/README.md) |

Compose проверен локально. Для Terraform проверены конфигурация и тестовый план. В облаке проект не запускался.

<details>
<summary>Grafana. Качество моделей, дрифт за 14 дней и A/B-тест</summary>

В имитации 20 декабря сдвиг был у 6 из 13 признаков. ROC-AUC упал до 0,68 у A и до 0,69 у B. Внизу показаны доли запросов с запуска API.

![Динамика метрик моделей A и B, дрифт признаков и доли запросов](reports/screenshots/grafana.png)

</details>

<details>
<summary>Airflow. Обе модели прошли переобучение и проверку ONNX</summary>

В выбранном запуске выполнены все четыре задачи. Розовым слева отмечены задачи, которые Airflow пропустил в других запусках.

![Успешный запуск scoring_retrain](reports/screenshots/airflow.png)

</details>

<details>
<summary>GitHub Actions. Сборка, тесты, Trivy и обновление приложения в kind</summary>

[Запуск на GitHub](https://github.com/Goodir/mlops-credit-scoring/actions/runs/52036821613). Запрос к `/predict` прошел до и после обновления.

![Шаги проверки в GitHub Actions](reports/screenshots/actions.png)

</details>

<details>
<summary>Kubernetes. Работают по две копии frontend и backend, HPA получает метрики CPU</summary>

![Вывод kubectl get pods,hpa после обновления в GitHub Actions](reports/screenshots/kubernetes.png)

</details>

## Как запустить

Нужен Docker с [Compose](compose.yaml). Данные и [готовые модели](models) уже в репозитории. При первом запуске на macOS или Linux команда с `openssl` создаст `.env` с паролем.

```bash
git clone https://github.com/Goodir/mlops-credit-scoring.git
cd mlops-credit-scoring
test -e .env || (umask 077; echo "SCORING_PASSWORD=$(openssl rand -hex 16)" > .env)
docker compose up -d --build --wait
```

В [форме](http://127.0.0.1:8080/) стоит выбрать «С просрочкой» и нажать «Рассчитать». С настройками по умолчанию получится 66,5% (модель B, класс 1).

Заявка из [формы](frontend/index.html) попадает через Nginx в [FastAPI](app.py). По ID клиента сервис закрепляет за ним модель для A/B-теста. В группу A попадает около 80% клиентов, в B около 20%.

| Где смотреть | Что там есть |
| --- | --- |
| [Swagger](http://127.0.0.1:8000/docs) | Какой запрос принимает `POST /predict` и что возвращает |
| [Grafana](http://127.0.0.1:3000/d/scoring) | Качество моделей и дрифт за 14 дней, A/B, нагрузка и логи |
| [Airflow](http://127.0.0.1:8081/dags/scoring_retrain) | Ежедневная проверка данных и история переобучений |
| [Prometheus](http://127.0.0.1:9090/targets) и [Alertmanager](http://127.0.0.1:9093) | Доступность API и сработавшие алерты |

Логин для Grafana и Airflow `admin`, пароль указан в `.env` в строке `SCORING_PASSWORD`. Для остановки всех сервисов достаточно `docker compose down`.

Графики за 14 дней появятся после первой проверки в Airflow. После переобучения новые модели сохраняются в `candidates/`. В API версии автоматически не меняются.

<details>
<summary>Если на Linux у Airflow нет прав на запись в candidates</summary>

Если Airflow выдает `Permission denied`, нужно дать пользователю контейнера (UID 10001) права на папку и повторить запуск DAG. Команды выполняются из корня проекта.

```bash
mkdir -p candidates
sudo chown 10001 candidates
```

</details>

<details>
<summary>Как проверить API из терминала</summary>

Тот же пример с просрочкой. Статусы и платежи идут от сентября к апрелю.

```bash
curl http://127.0.0.1:8080/predict -H 'Content-Type: application/json' \
  -d '{"client_id":1,"limit_bal":20000,"status":[2,2,-1,-1,-2,-2],"payments":[0,689,0,0,0,0]}'
```

</details>

<details>
<summary>Как запустить ноутбуки</summary>

Команды нужно выполнить из корня проекта. DVC загрузит данные из `data/store`.

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-train.txt jupyterlab matplotlib
dvc pull
jupyter lab
```

Первый ноутбук работает без Docker и сохраняет веса в `tmp/models`. Для второго нужен запущенный Compose. Все 3 000 запросов попадут в статистику Grafana.

</details>

Источник данных [Default of Credit Card Clients](https://doi.org/10.24432/C55S3H), I-Cheng Yeh, UCI, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
