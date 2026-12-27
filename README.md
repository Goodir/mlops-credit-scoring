# Кредитный скоринг

Сервис оценивает вероятность дефолта в следующем месяце по лимиту карты и истории платежей за полгода. Обе модели обучены в PyTorch и работают в API через ONNX Runtime.

В тестовой выборке из 6 000 клиентов было 1 327 дефолтов. При пороге 0,5 модель A нашла 389 из них, а B нашла 493. У B на 68 ложных срабатываний больше. [Все результаты](reports/README.md) можно посмотреть без запуска проекта.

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

После первой проверки в Airflow на графиках появятся 14 дней смоделированных данных. Новые модели после переобучения остаются в `candidates/`. В API версии автоматически не меняются.

## Ноутбуки и документация

| Раздел | Что в нем |
| --- | --- |
| [01_models.ipynb](01_models.ipynb) | Подготовка данных, обучение A и B, проверка ONNX, квантизация и замеры на CPU и GPU |
| [02_api.ipynb](02_api.ipynb) | Нагрузочный тест через Nginx и сравнение групп A/B |
| [Отчет](reports/README.md) | Качество, скорость, результаты под нагрузкой и пример дрифта |
| [Airflow и Evidently](dags/README.md) | Откуда берутся заявки по дням, когда запускается переобучение и как подключить свой CSV |
| [Мониторинг](monitoring/README.md) | Как читать графики в Grafana, найти логи в Loki и проверить причину алерта |
| [Kubernetes и GitHub Actions](k8s/README.md) | Как собрать, проверить и обновить приложение в тестовом и рабочем окружениях |
| [Terraform](terraform/README.md) | Как создать сеть, кластер Kubernetes и хранилище для DVC в Yandex Cloud |

Запуск в Compose и обновление в Kubernetes (kind) проверены локально. Для Terraform проверены конфигурация и тестовый план. В облаке проект не запускался.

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
