resource "yandex_iam_service_account" "cluster" {
  folder_id = local.folder_id
  name      = "${local.prefix}-cluster"
}

resource "yandex_iam_service_account" "nodes" {
  folder_id = local.folder_id
  name      = "${local.prefix}-nodes"
}

resource "yandex_resourcemanager_folder_iam_member" "cluster" {
  for_each = toset(["k8s.clusters.agent", "vpc.publicAdmin"])

  folder_id = local.folder_id
  role      = each.value
  member    = "serviceAccount:${yandex_iam_service_account.cluster.id}"
}
