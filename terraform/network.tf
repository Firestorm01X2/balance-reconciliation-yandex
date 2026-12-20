locals {
  pod_cidr     = "10.96.0.0/16"
  service_cidr = "10.112.0.0/16"
}

resource "yandex_vpc_network" "main" {
  folder_id = local.folder_id
  name      = "${local.prefix}-network"
}

resource "yandex_vpc_subnet" "nodes" {
  folder_id      = local.folder_id
  name           = "${local.prefix}-nodes"
  network_id     = yandex_vpc_network.main.id
  zone           = var.zone
  v4_cidr_blocks = ["10.128.0.0/24"]
}
