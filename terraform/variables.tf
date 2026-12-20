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
