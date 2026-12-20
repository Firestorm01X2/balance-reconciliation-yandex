locals {
  github_issuer = "https://token.actions.githubusercontent.com"
  github        = var.github_repository == null ? {} : { main = var.github_repository }
  # Сохраняем адреса publisher["main"] и push["main"] при смене способа входа.
  publisher = var.github_publisher_enabled || var.github_repository != null ? toset(["main"]) : toset([])
}

resource "yandex_iam_workload_identity_oidc_federation" "github" {
  for_each = local.github

  folder_id = local.folder_id
  name      = "${local.prefix}-github"
  issuer    = local.github_issuer
  jwks_url  = "${local.github_issuer}/.well-known/jwks"
  audiences = ["https://github.com/${each.value.owner}/${each.value.name}"]
  disabled  = false
}

resource "yandex_iam_service_account" "publisher" {
  for_each = local.publisher

  folder_id = local.folder_id
  name      = "${local.prefix}-publisher"
}

resource "yandex_iam_workload_identity_federated_credential" "github" {
  for_each = local.github

  federation_id      = yandex_iam_workload_identity_oidc_federation.github[each.key].id
  service_account_id = yandex_iam_service_account.publisher[each.key].id
  # GitHub immutable subject. У задания не должно быть environment.
  external_subject_id = "repo:${each.value.owner}@${each.value.owner_id}/${each.value.name}@${each.value.repository_id}:ref:refs/heads/main"
}

resource "yandex_cloudregistry_registry_iam_member" "push" {
  for_each = local.publisher

  registry_id = yandex_cloudregistry_registry.images.id
  role        = "cloud-registry.artifacts.pusher"
  member      = "serviceAccount:${yandex_iam_service_account.publisher[each.key].id}"
}
