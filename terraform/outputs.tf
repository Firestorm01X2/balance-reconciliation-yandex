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
