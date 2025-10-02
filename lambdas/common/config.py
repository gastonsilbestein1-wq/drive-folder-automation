"""
Configuración compartida para las funciones Lambda
Centraliza el acceso a variables de entorno y configuración
"""

import os
import logging

# Configurar logging
logger = logging.getLogger(__name__)

class DriveConfig:
    """Configuración centralizada para Google Drive y AWS"""
    
    def __init__(self):
        """Inicializar configuración desde variables de entorno"""
        # IDs de carpetas de Google Drive
        self.monitored_folder_id = os.environ.get('GOOGLE_DRIVE_FOLDER_ID')
        self.templates_folder_id = os.environ.get('GOOGLE_TEMPLATES_FOLDER_ID')
        
        # Recursos AWS
        self.s3_bucket_name = os.environ.get('S3_BUCKET_NAME')
        self.sns_topic_arn = os.environ.get('SNS_TOPIC_ARN')
        self.google_service_account_secret = os.environ.get('GOOGLE_SERVICE_ACCOUNT_SECRET')
        
        # Validar configuración requerida
        self._validate_config()
    
    def _validate_config(self):
        """Validar que todas las variables requeridas estén configuradas"""
        required_vars = {
            'GOOGLE_DRIVE_FOLDER_ID': self.monitored_folder_id,
            'GOOGLE_TEMPLATES_FOLDER_ID': self.templates_folder_id,
            'S3_BUCKET_NAME': self.s3_bucket_name,
            'SNS_TOPIC_ARN': self.sns_topic_arn,
            'GOOGLE_SERVICE_ACCOUNT_SECRET': self.google_service_account_secret
        }
        
        missing_vars = [var for var, value in required_vars.items() if not value]
        
        if missing_vars:
            error_msg = f"Variables de entorno faltantes: {', '.join(missing_vars)}"
            logger.error(error_msg)
            raise ValueError(error_msg)
        
        logger.info("Configuración validada correctamente")
        logger.info(f"Carpeta monitoreada: {self.monitored_folder_id}")
        logger.info(f"Carpeta templates: {self.templates_folder_id}")
        logger.info(f"S3 Bucket: {self.s3_bucket_name}")
    
    def get_monitored_folder_url(self) -> str:
        """Obtener URL de la carpeta monitoreada"""
        return f"https://drive.google.com/drive/folders/{self.monitored_folder_id}"
    
    def get_templates_folder_url(self) -> str:
        """Obtener URL de la carpeta de templates"""
        return f"https://drive.google.com/drive/folders/{self.templates_folder_id}"
    
    def log_config(self):
        """Registrar configuración actual en logs"""
        logger.info("=== Configuración Drive Folder Automation ===")
        logger.info(f"Carpeta Monitoreada: {self.monitored_folder_id}")
        logger.info(f"  URL: {self.get_monitored_folder_url()}")
        logger.info(f"Carpeta Templates: {self.templates_folder_id}")
        logger.info(f"  URL: {self.get_templates_folder_url()}")
        logger.info(f"S3 Bucket: {self.s3_bucket_name}")
        logger.info(f"SNS Topic: {self.sns_topic_arn}")
        logger.info("=" * 50)

# Instancia global de configuración
config = DriveConfig()

# Funciones de conveniencia para acceso rápido
def get_monitored_folder_id() -> str:
    """Obtener ID de la carpeta monitoreada"""
    return config.monitored_folder_id

def get_templates_folder_id() -> str:
    """Obtener ID de la carpeta de templates"""
    return config.templates_folder_id

def get_s3_bucket_name() -> str:
    """Obtener nombre del bucket S3"""
    return config.s3_bucket_name

def get_sns_topic_arn() -> str:
    """Obtener ARN del topic SNS"""
    return config.sns_topic_arn

def get_google_service_account_secret() -> str:
    """Obtener nombre del secret de Google Service Account"""
    return config.google_service_account_secret

def log_current_config():
    """Registrar configuración actual en logs"""
    config.log_config()