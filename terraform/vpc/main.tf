terraform {
  required_providers {
    yandex = { source = "yandex-cloud/yandex" }
  }
}

variable "admin_cidrs" { type = list(string) }

resource "yandex_vpc_network" "scoring" {
  name = "scoring"
}

resource "yandex_vpc_gateway" "nat" {
  name = "scoring-nat"
  shared_egress_gateway {}
}

resource "yandex_vpc_route_table" "nat" {
  network_id = yandex_vpc_network.scoring.id
  name       = "scoring-nat"

  static_route {
    destination_prefix = "0.0.0.0/0"
    gateway_id         = yandex_vpc_gateway.nat.id
  }
}

resource "yandex_vpc_subnet" "master" {
  name           = "scoring-master"
  network_id     = yandex_vpc_network.scoring.id
  v4_cidr_blocks = ["10.10.1.0/24"]
}

resource "yandex_vpc_subnet" "nodes" {
  name           = "scoring-nodes"
  network_id     = yandex_vpc_network.scoring.id
  v4_cidr_blocks = ["10.10.0.0/24"]
  route_table_id = yandex_vpc_route_table.nat.id
}

resource "yandex_vpc_security_group" "internal" {
  name       = "scoring-internal"
  network_id = yandex_vpc_network.scoring.id

  ingress {
    protocol          = "ANY"
    predefined_target = "self_security_group"
    from_port         = 0
    to_port           = 65535
  }

  ingress {
    protocol       = "ANY"
    v4_cidr_blocks = ["10.96.0.0/16", "10.112.0.0/16"]
    from_port      = 0
    to_port        = 65535
  }

  ingress {
    protocol       = "ICMP"
    v4_cidr_blocks = concat(yandex_vpc_subnet.nodes.v4_cidr_blocks, yandex_vpc_subnet.master.v4_cidr_blocks)
  }

  egress {
    protocol       = "ANY"
    v4_cidr_blocks = ["0.0.0.0/0"]
    from_port      = 0
    to_port        = 65535
  }
}

resource "yandex_vpc_security_group" "api" {
  name       = "scoring-kubernetes-api"
  network_id = yandex_vpc_network.scoring.id

  dynamic "ingress" {
    for_each = [443, 6443]
    content {
      protocol       = "TCP"
      port           = ingress.value
      v4_cidr_blocks = var.admin_cidrs
    }
  }
}

resource "yandex_vpc_security_group" "nodes" {
  name       = "scoring-traefik"
  network_id = yandex_vpc_network.scoring.id

  ingress {
    protocol          = "TCP"
    predefined_target = "loadbalancer_healthchecks"
    from_port         = 0
    to_port           = 65535
  }

  dynamic "ingress" {
    for_each = [30080, 30443]
    content {
      protocol       = "TCP"
      port           = ingress.value
      v4_cidr_blocks = ["0.0.0.0/0"]
    }
  }
}

output "network_id" { value = yandex_vpc_network.scoring.id }
output "master_subnet" { value = yandex_vpc_subnet.master.id }
output "nodes_subnet" { value = yandex_vpc_subnet.nodes.id }
output "master_sg" { value = [yandex_vpc_security_group.internal.id, yandex_vpc_security_group.api.id] }
output "nodes_sg" { value = [yandex_vpc_security_group.internal.id, yandex_vpc_security_group.nodes.id] }
