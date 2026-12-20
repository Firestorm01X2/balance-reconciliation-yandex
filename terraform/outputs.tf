output "cluster_id" {
  description = "Идентификатор кластера для yc managed-kubernetes cluster get-credentials."
  value       = yandex_kubernetes_cluster.main.id
}

output "node_group_id" {
  description = "Идентификатор группы рабочих узлов."
  value       = yandex_kubernetes_node_group.workers.id
}

output "registry_id" {
  description = "Идентификатор Docker-реестра Cloud Registry."
  value       = yandex_cloudregistry_registry.images.id
}

output "images_registry" {
  description = "Префикс образов для Docker и параметра images.registry в Helm."
  value       = "registry.yandexcloud.net/${yandex_cloudregistry_registry.images.id}"
}

output "github_publisher_sa_id" {
  description = "ID сервисного аккаунта издателя для переменной GitHub Actions YC_PUBLISHER_SA_ID."
  value       = one(values(yandex_iam_service_account.publisher)[*].id)
}

output "github_oidc_subject" {
  description = "Точное значение sub для заданий GitHub Actions в main."
  value       = one(values(yandex_iam_workload_identity_federated_credential.github)[*].external_subject_id)
}
