variable "project_id" {
  description = "ID del proyecto de Google Cloud."
  type        = string
}

variable "region" {
  description = "Región única del proyecto (ADR-12: la capa gratuita de Cloud Storage aplica en us-central1)."
  type        = string
  default     = "us-central1"
}

variable "crear_presupuesto" {
  description = "Crear el presupuesto con alertas. Requiere permisos sobre la cuenta de facturación; si no los tienen, se crea desde la consola."
  type        = bool
  default     = false
}

variable "billing_account_id" {
  description = "ID de la cuenta de facturación (formato XXXXXX-XXXXXX-XXXXXX). Solo si crear_presupuesto = true."
  type        = string
  default     = ""
}

variable "presupuesto" {
  description = "Monto mensual del presupuesto, en la moneda de la cuenta de facturación."
  type        = number
  default     = 10
}

variable "moneda" {
  description = "Moneda de la cuenta de facturación (USD o COP). Debe coincidir con la de la cuenta."
  type        = string
  default     = "USD"
}

variable "imagen" {
  description = "Imagen de los componentes (Artifact Registry). Vacía = aún no se despliegan los servicios."
  type        = string
  default     = ""
}

variable "telegram_habilitado" {
  description = "true cuando el secreto telegram-token ya tenga una versión con el token del bot."
  type        = bool
  default     = false
}

variable "telegram_chat_id" {
  description = "Chat o canal de Telegram que recibe las alertas."
  type        = string
  default     = ""
}

variable "firebase_api_key" {
  description = "Clave de API web de Firebase (pública por diseño: la usa la página web para iniciar sesión)."
  type        = string
  default     = ""
}

variable "correo_alertas" {
  description = "Correo que recibe las alertas de monitoreo. Vacío = sin canal de notificación."
  type        = string
  default     = ""
}

variable "cuenta_build" {
  description = "Correo de la cuenta con la que corre Cloud Build. Vacío = cuenta predeterminada de Compute Engine."
  type        = string
  default     = ""
}
