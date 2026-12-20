provider "yandex" {
  cloud_id  = var.cloud_id
  folder_id = var.folder_id
  zone      = var.zone
}

# Сверяем выбранный каталог с ожидаемым до планирования его ресурсов.
data "yandex_resourcemanager_folder" "target" {
  folder_id = var.folder_id

  lifecycle {
    postcondition {
      condition     = self.cloud_id == var.cloud_id && self.name == var.folder_name && lower(self.status) == "active"
      error_message = "Проверьте облако, имя и статус учебного каталога. Нужен активный каталог ${var.folder_name}."
    }
  }
}

locals {
  folder_id = data.yandex_resourcemanager_folder.target.id
  prefix    = "balance-${substr(local.folder_id, -6, 6)}"
}
