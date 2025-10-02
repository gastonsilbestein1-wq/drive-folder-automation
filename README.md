# Drive Folder Automation

Aplicación serverless que automatiza la creación de archivos template en nuevas carpetas de Google Drive.

## 🏗️ Arquitectura

![Architecture Diagram](generated-diagrams/architecture_diagram_complete.png.png)

El sistema está compuesto por 3 Lambda functions que trabajan en conjunto:

### 1. **WatchDrive Lambda** (Escucha Google Drive)
- Se integra con Google Drive API usando webhooks (Drive Push Notifications)
- Detecta la creación de nuevas carpetas en la carpeta monitoreada
- Publica eventos en SNS Topic para disparar el siguiente proceso

### 2. **CreateFilesInFolder Lambda** (Replica desde S3 a Drive)
- Recibe eventos de nuevas carpetas vía SQS
- Busca archivos template en S3 bucket (`sample/` folder)
- Replica cada archivo template a la nueva carpeta en Google Drive
- Implementa retry automático en caso de fallos

### 3. **SyncSamplesToS3 Lambda** (Mantiene S3 actualizado)
- Escucha cambios en la carpeta "Templates" de Google Drive
- Sincroniza automáticamente los templates actualizados con S3
- Mantiene la fuente de verdad de templates siempre actualizada

## 🔄 Flujo de Datos

```
Drive Webhook → WatchDrive Lambda → SNS Topic → SQS Queue → CreateFilesInFolder Lambda
                                                                        ↓
                                                                Google Drive API
                                                                        
Templates Drive → SyncSamplesToS3 Lambda → S3 Bucket (sample/)
```

## ✅ Estado del Despliegue

**🎉 SISTEMA COMPLETAMENTE OPERATIVO**

### Recursos AWS Creados
- **Stack**: `drive-folder-automation` en `us-east-1`
- **Cuenta AWS**: `805472282641`
- **S3 Bucket**: `drive-folder-automation-templatesbucket-ytlt05vogfvg`
- **API Gateway**: `https://bd713ja6c3.execute-api.us-east-1.amazonaws.com/prod`
- **CloudFront**: Distribución configurada con SSL

### Endpoints de Webhook (Activos)
- **WatchDrive**: `https://bd713ja6c3.execute-api.us-east-1.amazonaws.com/prod/watch-drive` ✅
- **SyncSamples**: `https://bd713ja6c3.execute-api.us-east-1.amazonaws.com/prod/sync-samples` ✅
- **Google Drive Webhooks**: Configurados y funcionando automáticamente ✅

### Configuración de Timeouts
- **Lambda Functions**: 300 segundos (5 minutos)
- **SQS Queues**: 900 segundos VisibilityTimeout (15 minutos)
- **Dead Letter Queue**: 900 segundos VisibilityTimeout
- **Message Retention**: 14 días para ambas colas

### Google Drive Configurado ✅
- **Carpeta Monitoreada**: `1hCAt1Pzzy993vAohNx3I_vjahfPaghLX` (Carpeta donde se crearán nuevas subcarpetas)
- **Carpeta Templates**: `1uARvJbE8yE9UsManK8NAKY8FvGzYz_fg` (Carpeta que contiene los archivos template)
- **Service Account**: Configurado con permisos de acceso
- **Webhooks Automáticos**: Activos y monitoreando cambios en tiempo real
- **Webhook IDs**: `templates-auto-9d2c223c` (Templates), `watch-drive-webhook` (Carpeta monitoreada)

## 🚀 Sistema Listo para Uso

### ✅ Funcionalidades Activas
1. **Creación Automática de Carpetas**: Al crear una carpeta en Drive, automáticamente se copian los templates
2. **Sincronización de Templates**: Al modificar archivos en la carpeta Templates, se actualizan automáticamente en S3
3. **Monitoreo en Tiempo Real**: Webhooks configurados para ambas carpetas

### 🧪 Testing del Sistema
```bash
# Ver logs en tiempo real
aws logs tail /aws/lambda/drive-folder-automation-watch-drive --follow
aws logs tail /aws/lambda/drive-folder-automation-sync-samples-to-s3 --follow
```

## 📋 Características

- **Tipos de archivo**: Documentos de Google (docs, sheets, etc.)
- **Estructura**: Archivos se copian directamente a la nueva carpeta (sin subcarpetas)
- **Versionado**: Sin versionado - siempre la última versión de templates
- **Tolerancia a fallos**: Retry automático con Dead Letter Queue

## 📁 Estructura del Proyecto

```
├── README.md
├── deploy.sh                        # Script de despliegue automatizado
├── validate_complete_system.py      # Script de validación del sistema
├── generated-diagrams/              # Diagramas de arquitectura
│   └── architecture_diagram_complete.png.png
├── infrastructure/
│   └── cloudformation.yaml          # Template CloudFormation completo
├── lambdas/
│   ├── common/
│   │   ├── config.py                # Configuración centralizada
│   │   └── google_drive_client.py   # Cliente Google Drive API compartido
│   ├── watch_drive/
│   │   ├── lambda_function.py        # Maneja webhooks de Google Drive
│   │   └── requirements.txt          # Dependencias Python
│   ├── create_files_in_folder/
│   │   ├── lambda_function.py        # Copia templates desde S3 a Drive
│   │   └── requirements.txt          # Dependencias Python
│   └── sync_samples_to_s3/
│       ├── lambda_function.py        # Sincroniza templates Drive → S3
│       └── requirements.txt          # Dependencias Python
└── docs/
    └── google_drive_setup.md         # Guía de configuración Google Drive
```

## 🔧 Comandos de Despliegue

```bash
# Despliegue simple (usa IDs por defecto)
./deploy.sh

# Despliegue con IDs personalizados
export GOOGLE_DRIVE_FOLDER_ID=tu_folder_id
export GOOGLE_TEMPLATES_FOLDER_ID=tu_templates_folder_id
./deploy.sh

# Validar configuración
python3 validate_complete_system.py

# Eliminar stack
aws cloudformation delete-stack --stack-name drive-folder-automation
```

## 🧪 Testing y Validación

### Validación Completa del Sistema
```bash
# Ejecutar validación completa
python3 validate_complete_system.py
```

### Monitoreo en Tiempo Real
```bash
# Ver logs de creación de carpetas
aws logs tail /aws/lambda/drive-folder-automation-watch-drive --follow

# Ver logs de sincronización de templates
aws logs tail /aws/lambda/drive-folder-automation-sync-samples-to-s3 --follow

# Ver logs de copia de archivos
aws logs tail /aws/lambda/drive-folder-automation-create-files-in-folder --follow
```

### Pruebas Manuales
```bash
# Probar sincronización manual
echo '{"source": "manual_test"}' | base64 | tr -d '\n' | xargs -I {} aws lambda invoke --function-name drive-folder-automation-sync-samples-to-s3 --payload {} response.json
```

## 📊 Monitoreo

- **CloudWatch Logs**: Monitor Lambda function execution
- **SQS Dead Letter Queue**: Check for failed message processing
- **SNS Topic**: Monitor message publishing
- **SQS Metrics**: Monitor queue depth and processing times

## 🎆 Estado de Implementación

### ✅ Sistema Completamente Implementado
- [x] Arquitectura y diseño del sistema
- [x] Template CloudFormation completo con auto-configuración
- [x] **Despliegue exitoso en AWS** ✨
- [x] **Configuración de timeouts optimizada** (SQS: 900s, Lambda: 300s) ✨
- [x] **Dead Letter Queue configurada** ✨
- [x] **IDs de Google Drive configurados** ✨
- [x] **Configuración centralizada en lambdas** ✨
- [x] **Service Account y webhooks configurados y activos** ✨
- [x] **Webhooks automáticos funcionando** ✨
- [x] **Sincronización completa de templates** ✨
- [x] Estructura completa de las 3 Lambda functions
- [x] Configuración de SNS, SQS y Dead Letter Queue
- [x] IAM Roles y políticas de seguridad
- [x] Event Source Mapping para SQS → Lambda
- [x] API Gateway para endpoints de webhook
- [x] AWS Secrets Manager para credenciales Google
- [x] **Diagrama de arquitectura actualizado** ✨
- [x] **Documentación completa y actualizada** ✨

### ✅ Funcionalidades Operativas
- [x] **Service Account configurado** en Google Cloud Console ✨
- [x] **Credenciales actualizadas** en AWS Secrets Manager ✨
- [x] **Webhooks automáticos activos** monitoreando ambas carpetas ✨
- [x] **Lambda functions desplegadas** con código completo ✨
- [x] **API Gateway y CloudFront** configurados ✨
- [x] **Templates sincronizados** automáticamente ✨
- [x] **Sistema end-to-end validado** ✨

---

*🎉 Sistema completamente operativo - Webhooks automáticos funcionando* ✅

## 🔄 Flujo Automático Activo

### Creación de Carpetas:
1. Usuario crea carpeta en Drive → Webhook automático → Templates copiados

### Actualización de Templates:
1. Usuario modifica templates → Webhook automático → S3 sincronizado → Próximas carpetas usan nuevos templates

**¡El sistema está completamente automatizado!** 🚀