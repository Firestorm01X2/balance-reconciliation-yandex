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
  folder_id                = "b1g00000000000000001"
  cloud_id                 = "b1g00000000000000002"
  folder_name              = "training-folder"
  admin_ipv4               = "192.0.2.1"
  github_publisher_enabled = false
  public_frontend_enabled  = false
  github_repository        = null
}

run "single_node" {
  command = plan

  assert {
    condition     = length(yandex_vpc_security_group.nodes.ingress) == 1
    error_message = "По умолчанию вход на узлы разрешён только из сетей подов и сервисов."
  }

  assert {
    condition = (
      length(yandex_iam_workload_identity_oidc_federation.github) == 0 &&
      length(yandex_iam_service_account.publisher) == 0 &&
      length(yandex_iam_workload_identity_federated_credential.github) == 0 &&
      length(yandex_cloudregistry_registry_iam_member.push) == 0
    )
    error_message = "По умолчанию стенд не должен выдавать доступ GitHub."
  }

  assert {
    condition     = yandex_kubernetes_node_group.workers.scale_policy[0].fixed_scale[0].size == 1
    error_message = "По умолчанию нужен один узел."
  }

  assert {
    condition     = yandex_cloudregistry_registry_iam_member.pull.role == "cloud-registry.artifacts.puller"
    error_message = "Узлам нужен доступ только на скачивание образов из реестра."
  }
}

run "public_frontend" {
  # У mock_provider поля правил полностью известны только после apply.
  command = apply
  variables {
    public_frontend_enabled = true
  }
  assert {
    condition = (
      length(yandex_vpc_security_group.nodes.ingress) == 2 &&
      length([for rule in yandex_vpc_security_group.nodes.ingress : rule
        if rule.protocol == "TCP" && rule.port == 30080 && contains(rule.v4_cidr_blocks, "0.0.0.0/0")
      ]) == 1
    )
    error_message = "Для демонстрации добавляется только TCP 30080 на рабочих узлах."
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

run "github_publisher_without_federation" {
  command = plan
  variables {
    github_publisher_enabled = true
  }

  assert {
    condition = (
      length(yandex_iam_workload_identity_oidc_federation.github) == 0 &&
      length(yandex_iam_workload_identity_federated_credential.github) == 0 &&
      output.github_oidc_subject == null &&
      length(yandex_iam_service_account.publisher) == 1 &&
      yandex_iam_service_account.publisher["main"].folder_id == var.folder_id &&
      length(yandex_cloudregistry_registry_iam_member.push) == 1 &&
      yandex_cloudregistry_registry_iam_member.push["main"].role == "cloud-registry.artifacts.pusher"
    )
    error_message = "Для JSON-ключа нужны только publisher и роль на реестре."
  }
}

run "github_main_only" {
  command = plan
  variables {
    github_repository = {
      owner         = "Example"
      owner_id      = "123"
      name          = "demo-app"
      repository_id = "456"
    }
  }

  assert {
    condition = (
      yandex_iam_workload_identity_oidc_federation.github["main"].issuer == "https://token.actions.githubusercontent.com" &&
      yandex_iam_workload_identity_oidc_federation.github["main"].jwks_url == "https://token.actions.githubusercontent.com/.well-known/jwks" &&
      yandex_iam_workload_identity_oidc_federation.github["main"].audiences == toset(["https://github.com/Example/demo-app"]) &&
      output.github_oidc_subject == "repo:Example@123/demo-app@456:ref:refs/heads/main"
    )
    error_message = "Доверие должно совпадать с aud и точным immutable subject ветки main."
  }

  assert {
    condition     = yandex_cloudregistry_registry_iam_member.push["main"].role == "cloud-registry.artifacts.pusher"
    error_message = "Издателю нужна роль pusher на реестре."
  }
}

run "reject_injected_subject" {
  command = plan
  variables {
    github_repository = {
      owner         = "Example"
      owner_id      = "123"
      name          = "demo-app:pull_request"
      repository_id = "456"
    }
  }
  expect_failures = [var.github_repository]
}
