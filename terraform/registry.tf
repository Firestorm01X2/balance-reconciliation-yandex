resource "yandex_cloudregistry_registry" "images" {
  folder_id = local.folder_id
  name      = "${local.prefix}-images"
  kind      = "DOCKER"
  type      = "LOCAL"
}

resource "yandex_cloudregistry_registry_iam_member" "pull" {
  registry_id = yandex_cloudregistry_registry.images.id
  role        = "cloud-registry.artifacts.puller"
  member      = "serviceAccount:${yandex_iam_service_account.nodes.id}"
}
