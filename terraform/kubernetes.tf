resource "yandex_kubernetes_cluster" "main" {
  folder_id               = local.folder_id
  name                    = "${local.prefix}-k8s"
  network_id              = yandex_vpc_network.main.id
  cluster_ipv4_ranges     = [local.pod_cidr]
  service_ipv4_range      = local.service_cidr
  service_account_id      = yandex_iam_service_account.cluster.id
  node_service_account_id = yandex_iam_service_account.nodes.id
  release_channel         = "STABLE"

  master {
    version   = var.kubernetes_version
    public_ip = true
    security_group_ids = [
      yandex_vpc_security_group.cluster.id,
      yandex_vpc_security_group.master.id,
    ]

    master_location {
      zone      = var.zone
      subnet_id = yandex_vpc_subnet.nodes.id
    }
  }

  depends_on = [
    yandex_resourcemanager_folder_iam_member.cluster,
    yandex_cloudregistry_registry_iam_member.pull,
  ]
}

resource "yandex_kubernetes_node_group" "workers" {
  cluster_id = yandex_kubernetes_cluster.main.id
  name       = "${local.prefix}-workers"
  version    = var.kubernetes_version

  instance_template {
    platform_id = "standard-v3"

    resources {
      cores         = 2
      core_fraction = 100
      memory        = 4
    }

    boot_disk {
      type = "network-hdd"
      size = 32
    }

    network_interface {
      nat        = true
      subnet_ids = [yandex_vpc_subnet.nodes.id]
      security_group_ids = [
        yandex_vpc_security_group.cluster.id,
        yandex_vpc_security_group.nodes.id,
      ]
    }

    container_runtime {
      type = "containerd"
    }
  }

  allocation_policy {
    location {
      zone = var.zone
    }
  }

  scale_policy {
    fixed_scale {
      size = var.node_count
    }
  }

  # Обновляем без временной дополнительной ВМ при ограниченных квотах.
  deploy_policy {
    max_expansion   = 0
    max_unavailable = 1
  }
}
