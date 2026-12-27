terraform {
  required_providers {
    yandex = { source = "yandex-cloud/yandex" }
  }
}

variable "folder_id" { type = string }

resource "yandex_storage_bucket" "dvc" {
  bucket    = "scoring-dvc-${var.folder_id}"
  folder_id = var.folder_id

  versioning {
    enabled = true
  }

  anonymous_access_flags {
    read        = false
    list        = false
    config_read = false
  }
}

resource "yandex_iam_service_account" "dvc" {
  name = "scoring-dvc"
}

resource "yandex_storage_bucket_iam_binding" "dvc" {
  bucket  = yandex_storage_bucket.dvc.bucket
  role    = "storage.uploader"
  members = ["serviceAccount:${yandex_iam_service_account.dvc.id}"]
}

output "bucket" { value = yandex_storage_bucket.dvc.bucket }
