mock_provider "yandex" {
  mock_data "yandex_resourcemanager_folder" {
    defaults = {
      id       = "b1g00000000000000001"
      cloud_id = "b1g00000000000000002"
      name     = "training-folder"
      status   = "active"
    }
  }
}

variables {
  folder_id   = "b1g00000000000000001"
  cloud_id    = "b1g00000000000000002"
  folder_name = "training-folder"
  admin_ipv4  = "192.0.2.1"
}

run "single_node" {
  command = plan

  assert {
    condition     = yandex_kubernetes_node_group.workers.scale_policy[0].fixed_scale[0].size == 1
    error_message = "По умолчанию нужен один узел."
  }

  assert {
    condition     = yandex_cloudregistry_registry_iam_member.pull.role == "cloud-registry.artifacts.puller"
    error_message = "Узлам нужен доступ только на скачивание образов из реестра."
  }
}

run "scale_workers" {
  command = plan
  variables {
    node_count = 2
  }
  assert {
    condition     = yandex_kubernetes_node_group.workers.scale_policy[0].fixed_scale[0].size == 2
    error_message = "Размер группы должен меняться через node_count."
  }
}

run "wrong_folder" {
  command = plan
  variables {
    folder_name = "another-folder"
  }
  expect_failures = [data.yandex_resourcemanager_folder.target]
}

run "reject_open_api" {
  command = plan
  variables {
    admin_ipv4 = "0.0.0.0/0"
  }
  expect_failures = [var.admin_ipv4]
}
