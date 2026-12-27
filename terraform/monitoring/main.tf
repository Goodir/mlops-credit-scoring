terraform {
  required_providers {
    yandex = { source = "yandex-cloud/yandex" }
  }
}

variable "folder_id" { type = string }
variable "cluster_id" { type = string }

locals {
  filter = "{project=\"folder__${var.folder_id}\", cluster=\"default\", service=\"__managed-kubernetes__\", cluster_id=\"${var.cluster_id}\"}"
}

resource "yandex_monitoring_dashboard" "master" {
  name  = "scoring-kubernetes"
  title = "Загрузка мастера Kubernetes"

  widgets {
    chart {
      title          = "CPU и память, %"
      display_legend = true
      queries {
        target {
          query     = "\"master.cpu.utilization_percent\"${local.filter}"
          text_mode = true
        }
        target {
          query     = "\"master.memory.utilization_percent\"${local.filter}"
          text_mode = true
        }
      }
    }

    position {
      x = 0
      y = 0
      w = 24
      h = 8
    }
  }
}
