# Кластер в Yandex Cloud

[Terraform](main.tf) создает [сеть с NAT](vpc/main.tf), [кластер с Calico](kubernetes/main.tf), [закрытый бакет DVC](storage/main.tf) и [дашборд мастера](monitoring/main.tf). В кластере от 2 до 4 узлов по 4 vCPU и 8 ГБ памяти. Все в одной зоне `ru-central1-a`.

## Проверка без облака

Нужен Terraform 1.10 или выше. Для проверки без создания ресурсов команды нужно запустить из корня проекта.

```bash
cd terraform
terraform fmt -check -recursive
terraform init -backend=false
terraform validate
```

Проверены конфигурация и тестовый план с имитацией провайдера. Кластер в облаке не создавался.

## Создание кластера

Облачные ресурсы платные. Команды запускаются из `terraform/`. Нужны настроенный `yc`, Helm 3, kubectl и права на создание ресурсов, сервисных аккаунтов и назначение ролей.

В `TF_VAR_admin_cidrs` нужно подставить внешние IP администратора и runner. Бакет для состояния Terraform создается один раз.

```bash
export YC_TOKEN="$(yc iam create-token)"
export YC_CLOUD_ID="$(yc config get cloud-id)"
export TF_VAR_folder_id="$(yc config get folder-id)"
export TF_VAR_admin_cidrs='["192.0.2.10/32","192.0.2.11/32"]'
STATE_BUCKET="scoring-state-$TF_VAR_folder_id"
yc storage bucket create "$STATE_BUCKET"
yc storage bucket update "$STATE_BUCKET" --versioning versioning-enabled
```

В `~/.aws/credentials` нужен профиль `[scoring-state]` с `aws_access_key_id` и `aws_secret_access_key` для этого бакета. Блокировки состояния нет, поэтому нельзя запускать несколько `apply` одновременно.

По умолчанию GPU выключен. Чтобы добавить один платный узел с GPU, нужно получить квоту и выполнить `export TF_VAR_enable_gpu=true` перед `plan`.

```bash
export AWS_PROFILE=scoring-state
terraform init -reconfigure -backend-config="bucket=$STATE_BUCKET"
terraform plan
terraform apply
yc managed-kubernetes cluster get-credentials "$(terraform output -raw cluster_id)" --external
kubectl get nodes
```

## Доступ к приложению

Для доступа извне нужно установить Traefik на порты, открытые в сетевых правилах.

```bash
helm upgrade --install traefik traefik --repo https://traefik.github.io/charts \
  --version 43.4.0 -n traefik --create-namespace \
  --set ports.web.nodePort=30080,ports.websecure.nodePort=30443,service.spec.externalTrafficPolicy=Cluster
kubectl -n traefik get service traefik
```

Домены staging и production нужно направить на `EXTERNAL-IP` из вывода. Затем можно [развернуть приложение](../k8s/README.md).

## Данные в DVC

Для DVC нужны `dvc[s3]` и профиль `[scoring-dvc]` в `~/.aws/credentials` с ключом одноименного сервисного аккаунта. Первая команда запускается из `terraform/`.

```bash
DVC_BUCKET="$(terraform output -raw dvc_bucket)"
cd ..
dvc pull
dvc remote add --local yc "s3://$DVC_BUCKET/dvc"
dvc remote modify --local yc endpointurl https://storage.yandexcloud.net
dvc remote modify --local yc profile scoring-dvc
dvc push -r yc
```

## Удаление

Сначала стоит сохранить нужные данные, затем удалить все версии объектов из бакета DVC. Команды ниже запускаются из корня проекта и удаляют балансировщик и ресурсы Terraform. Бакет состояния останется.

```bash
helm uninstall traefik -n traefik
terraform -chdir=terraform destroy
```
