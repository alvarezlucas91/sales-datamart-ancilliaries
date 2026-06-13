variable "account" {
 description = "The name of the AWS account"
  type        = string
  default     = "123456789012"
}
variable "eks_namespace" {
  description = "The name of the EKS namespace where service account is"
  type        = string
  default     = "api-commercial"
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
variable "service_account" {
  type = string
  default = ""
}