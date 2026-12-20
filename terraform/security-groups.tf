# Группа назначена и мастеру, и узлам, поэтому правило self связывает их.
resource "yandex_vpc_security_group" "cluster" {
  folder_id  = local.folder_id
  name       = "${local.prefix}-internal"
  network_id = yandex_vpc_network.main.id

  ingress {
    protocol          = "TCP"
    predefined_target = "loadbalancer_healthchecks"
    from_port         = 0
    to_port           = 65535
  }

  ingress {
    protocol          = "ANY"
    predefined_target = "self_security_group"
    from_port         = 0
    to_port           = 65535
  }

  ingress {
    protocol       = "ICMP"
    v4_cidr_blocks = yandex_vpc_subnet.nodes.v4_cidr_blocks
  }

  egress {
    protocol          = "ANY"
    predefined_target = "self_security_group"
    from_port         = 0
    to_port           = 65535
  }

  egress {
    protocol       = "ANY"
    v4_cidr_blocks = [local.pod_cidr]
    from_port      = 0
    to_port        = 65535
  }
}

resource "yandex_vpc_security_group" "master" {
  folder_id  = local.folder_id
  name       = "${local.prefix}-master"
  network_id = yandex_vpc_network.main.id

  dynamic "ingress" {
    for_each = [443, 6443]
    content {
      protocol       = "TCP"
      port           = ingress.value
      v4_cidr_blocks = ["${var.admin_ipv4}/32"]
    }
  }

  egress {
    description    = "NTP"
    protocol       = "UDP"
    port           = 123
    v4_cidr_blocks = ["0.0.0.0/0"]
  }
}

resource "yandex_vpc_security_group" "nodes" {
  folder_id  = local.folder_id
  name       = "${local.prefix}-nodes"
  network_id = yandex_vpc_network.main.id

  dynamic "ingress" {
    for_each = var.public_frontend_enabled ? [30080] : []
    content {
      description    = "Streamlit frontend NodePort"
      protocol       = "TCP"
      port           = ingress.value
      v4_cidr_blocks = ["0.0.0.0/0"]
    }
  }

  ingress {
    protocol       = "ANY"
    v4_cidr_blocks = [local.pod_cidr, local.service_cidr]
    from_port      = 0
    to_port        = 65535
  }

  egress {
    protocol       = "ANY"
    v4_cidr_blocks = ["0.0.0.0/0"]
    from_port      = 0
    to_port        = 65535
  }
}
