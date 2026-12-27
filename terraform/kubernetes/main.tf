terraform {
  required_providers {
    yandex = { source = "yandex-cloud/yandex" }
  }
}

variable "folder_id" { type = string }
variable "network_id" { type = string }
variable "master_subnet" { type = string }
variable "nodes_subnet" { type = string }
variable "master_sg" { type = list(string) }
variable "nodes_sg" { type = list(string) }
variable "enable_gpu" { type = bool }

resource "yandex_iam_service_account" "cluster" {
  name = "scoring-cluster"
}

resource "yandex_iam_service_account" "nodes" {
  name = "scoring-nodes"
}

resource "yandex_resourcemanager_folder_iam_member" "cluster" {
  for_each  = toset(["k8s.clusters.agent", "vpc.publicAdmin", "load-balancer.admin"])
  folder_id = var.folder_id
  role      = each.value
  member    = "serviceAccount:${yandex_iam_service_account.cluster.id}"
}

resource "yandex_resourcemanager_folder_iam_member" "nodes" {
  folder_id = var.folder_id
  role      = "container-registry.images.puller"
  member    = "serviceAccount:${yandex_iam_service_account.nodes.id}"
}

resource "yandex_kubernetes_cluster" "scoring" {
  name                    = "scoring"
  network_id              = var.network_id
  service_account_id      = yandex_iam_service_account.cluster.id
  node_service_account_id = yandex_iam_service_account.nodes.id
  cluster_ipv4_ranges     = ["10.96.0.0/16"]
  service_ipv4_range      = "10.112.0.0/16"
  network_policy_provider = "CALICO"

  master {
    public_ip          = true
    security_group_ids = var.master_sg

    master_location {
      zone      = "ru-central1-a"
      subnet_id = var.master_subnet
    }
  }

  depends_on = [yandex_resourcemanager_folder_iam_member.cluster, yandex_resourcemanager_folder_iam_member.nodes]
}

locals {
  groups = {
    cpu = { platform = "standard-v3", cores = 4, memory = 8, min = 2, max = 4 }
    gpu = { platform = "gpu-standard-v2", cores = 8, memory = 48, min = 0, max = 1 }
  }
}

resource "yandex_kubernetes_node_group" "scoring" {
  for_each   = { for name, group in local.groups : name => group if name == "cpu" || var.enable_gpu }
  cluster_id = yandex_kubernetes_cluster.scoring.id
  name       = "scoring-${each.key}"

  instance_template {
    platform_id = each.value.platform

    network_interface {
      subnet_ids         = [var.nodes_subnet]
      security_group_ids = var.nodes_sg
      nat                = false
    }

    resources {
      cores  = each.value.cores
      memory = each.value.memory
      gpus   = each.key == "gpu" ? 1 : 0
    }

    dynamic "gpu_settings" {
      for_each = each.key == "gpu" ? [1] : []
      content {
        gpu_environment = "runc_drivers_cuda"
      }
    }

    boot_disk {
      type = "network-ssd"
      size = 64
    }
  }

  scale_policy {
    auto_scale {
      min     = each.value.min
      max     = each.value.max
      initial = each.key == "cpu" ? 2 : 1
    }
  }

  allocation_policy {
    location {
      zone = "ru-central1-a"
    }
  }

  maintenance_policy {
    auto_repair  = true
    auto_upgrade = true
  }
}

output "cluster_id" { value = yandex_kubernetes_cluster.scoring.id }
