terraform {
  required_version = ">= 1.10"

  required_providers {
    yandex = {
      source  = "yandex-cloud/yandex"
      version = "~> 0.272.0"
    }
  }

  backend "s3" {
    endpoints                   = { s3 = "https://storage.yandexcloud.net" }
    key                         = "scoring/terraform.tfstate"
    region                      = "ru-central1"
    skip_region_validation      = true
    skip_credentials_validation = true
    skip_requesting_account_id  = true
    skip_s3_checksum            = true
    skip_metadata_api_check     = true
  }
}

provider "yandex" {
  folder_id = var.folder_id
  zone      = "ru-central1-a"
}

variable "folder_id" {
  type = string
}

variable "admin_cidrs" {
  type = list(string)
}

variable "enable_gpu" {
  type    = bool
  default = false
}

module "vpc" {
  source      = "./vpc"
  admin_cidrs = var.admin_cidrs
}

module "storage" {
  source    = "./storage"
  folder_id = var.folder_id
}

module "monitoring" {
  source     = "./monitoring"
  folder_id  = var.folder_id
  cluster_id = module.kubernetes.cluster_id
}

module "kubernetes" {
  source        = "./kubernetes"
  folder_id     = var.folder_id
  network_id    = module.vpc.network_id
  master_subnet = module.vpc.master_subnet
  nodes_subnet  = module.vpc.nodes_subnet
  master_sg     = module.vpc.master_sg
  nodes_sg      = module.vpc.nodes_sg
  enable_gpu    = var.enable_gpu
}

output "cluster_id" {
  value = module.kubernetes.cluster_id
}

output "dvc_bucket" {
  value = module.storage.bucket
}
