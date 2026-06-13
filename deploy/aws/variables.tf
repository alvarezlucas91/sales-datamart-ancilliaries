variable "environment" {
  description = "The name of the current environment to run"
  type        = string
  default     = "dev"
}

variable "eks_namespace" {
  description = "The name of the EKS namespace where service account is"
  type        = string
  default     = "airflow"
}

variable "service_account" {
  description = "The name of the current K8S service account"
  type        = string
  default     = ""
}

variable "account" {
 description = "The name of the AWS account"
  type        = string
  default     = "123456789012"
}

variable "eks_id" {
  description = "The EKS cluster ID"
  type        = string
  default     = "51975DC143C06C1BF3406C2C2F39725E"
}
variable "ecr_name" {
  description = "The ECR name to be created"
  type        = string
  default     = ""
}
variable "team" {
  type = string
  default = "commercial"
}
variable "product" {
  type = string
  default = "revenueoptimization"
}
variable "project" {
  type = string
  default = "promomanager"
}
variable "environment_tag" {
  description = "tag of  current environment"
  type        = string
  default     = "Dev"
}