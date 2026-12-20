variable "cloud_id" {
  description = "Идентификатор учебного облака."
  type        = string
}

variable "folder_id" {
  description = "Идентификатор выделенного каталога."
  type        = string
}

variable "folder_name" {
  description = "Ожидаемое имя каталога для проверки перед развёртыванием."
  type        = string
}

variable "admin_ipv4" {
  description = "Внешний IPv4 администратора без маски. Kubernetes API разрешён только с этого адреса."
  type        = string

  validation {
    condition     = can(cidrnetmask("${var.admin_ipv4}/32")) && var.admin_ipv4 != "0.0.0.0"
    error_message = "Укажите один IPv4-адрес без маски."
  }
}

variable "public_frontend_enabled" {
  description = "Разрешить публичный доступ к Streamlit через TCP 30080 на рабочих узлах на время проверки."
  type        = bool
  default     = false
  nullable    = false
}

variable "zone" {
  description = "Зона для мастера, подсети и группы узлов."
  type        = string
  default     = "ru-central1-a"
}

variable "kubernetes_version" {
  description = "Версия Kubernetes из канала STABLE для мастера и узлов."
  type        = string
  default     = "1.35"
}

variable "node_count" {
  description = "Количество рабочих узлов в группе."
  type        = number
  default     = 1

  validation {
    condition     = var.node_count >= 1 && floor(var.node_count) == var.node_count
    error_message = "Количество узлов должно быть целым положительным числом."
  }
}

variable "github_publisher_enabled" {
  description = "Создать аккаунт публикации и выдать права на реестр без обязательной OIDC-федерации. Ключ создаётся вне Terraform."
  type        = bool
  default     = false
  nullable    = false
}

variable "github_repository" {
  description = "Репозиторий GitHub с immutable subject для публикации из main. Без него OIDC отключён."
  type = object({
    owner         = string
    owner_id      = string
    name          = string
    repository_id = string
  })
  default = null

  validation {
    condition = var.github_repository == null ? true : (
      can(regex("^[A-Za-z0-9-]+$", var.github_repository.owner)) &&
      can(regex("^[A-Za-z0-9_.-]+$", var.github_repository.name)) &&
      can(regex("^[1-9][0-9]*$", var.github_repository.owner_id)) &&
      can(regex("^[1-9][0-9]*$", var.github_repository.repository_id))
    )
    error_message = "Укажите логин владельца, имя репозитория без пути и их положительные числовые ID из GitHub API."
  }
}
