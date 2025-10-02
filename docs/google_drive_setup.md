# Google Drive Setup Guide

Esta guía te ayudará a configurar Google Drive API y los webhooks necesarios para el sistema de automatización.

## 📋 Prerrequisitos

- Cuenta de Google Cloud Platform
- Acceso a Google Drive con las carpetas que quieres automatizar
- AWS CLI configurado
- Proyecto desplegado en AWS

## 🔧 Paso 1: Configurar Google Cloud Project

### 1.1 Crear o seleccionar proyecto
```bash
# Crear nuevo proyecto
gcloud projects create drive-automation-project --name="Drive Automation"

# O seleccionar proyecto existente
gcloud config set project YOUR_PROJECT_ID
```

### 1.2 Habilitar Google Drive API
```bash
# Habilitar Drive API
gcloud services enable drive.googleapis.com

# Verificar que esté habilitada
gcloud services list --enabled | grep drive
```

## 🔑 Paso 2: Crear Service Account

### 2.1 Crear Service Account
```bash
# Crear service account
gcloud iam service-accounts create drive-automation \
    --display-name="Drive Automation Service Account" \
    --description="Service account for automated Drive operations"

# Obtener email del service account
gcloud iam service-accounts list
```

### 2.2 Generar credenciales JSON
```bash
# Generar y descargar credenciales
gcloud iam service-accounts keys create ~/drive-automation-credentials.json \
    --iam-account=drive-automation@YOUR_PROJECT_ID.iam.gserviceaccount.com
```

### 2.3 Compartir carpetas de Google Drive
1. **Abrir Google Drive** en el navegador
2. **Navegar a las carpetas**:
   - Carpeta monitoreada: `1hCAt1Pzzy993vAohNx3I_vjahfPaghLX`
   - Carpeta de templates: `1uARvJbE8yE9UsManK8NAKY8FvGzYz_fg`
3. **Compartir con Service Account**:
   - Click derecho → "Compartir"
   - Agregar email: `drive-automation@YOUR_PROJECT_ID.iam.gserviceaccount.com`
   - Permisos: **Editor** (para crear/modificar archivos)

## 🔐 Paso 3: Configurar AWS Secrets Manager

### 3.1 Actualizar credenciales en AWS
```bash
# Leer el archivo de credenciales
cat ~/drive-automation-credentials.json

# Actualizar el secret en AWS (reemplazar con tu JSON real)
aws secretsmanager update-secret \
    --secret-id drive-folder-automation-google-service-account \
    --secret-string file://~/drive-automation-credentials.json
```

### 3.2 Verificar configuración
```bash
# Verificar que el secret esté configurado
aws secretsmanager get-secret-value \
    --secret-id drive-folder-automation-google-service-account \
    --query SecretString --output text | jq .
```

## 🔗 Paso 4: Configurar Webhooks de Google Drive

### 4.1 Obtener URLs de webhook
```bash
# Obtener URLs del stack desplegado
aws cloudformation describe-stacks \
    --stack-name drive-folder-automation \
    --query 'Stacks[0].Outputs[?OutputKey==`WatchDriveWebhookUrl`].OutputValue' \
    --output text

aws cloudformation describe-stacks \
    --stack-name drive-folder-automation \
    --query 'Stacks[0].Outputs[?OutputKey==`SyncSamplesWebhookUrl`].OutputValue' \
    --output text
```

### 4.2 Configurar webhooks usando Google Drive API

Crear script para configurar webhooks:

```python
# setup_webhooks.py
import json
from google.oauth2 import service_account
from googleapiclient.discovery import build

# Cargar credenciales
with open('drive-automation-credentials.json', 'r') as f:
    credentials_info = json.load(f)

credentials = service_account.Credentials.from_service_account_info(
    credentials_info,
    scopes=['https://www.googleapis.com/auth/drive']
)

service = build('drive', 'v3', credentials=credentials)

# URLs de webhook (reemplazar con las URLs reales)
WATCH_DRIVE_WEBHOOK = "https://YOUR_API_ID.execute-api.us-east-1.amazonaws.com/prod/watch-drive"
SYNC_SAMPLES_WEBHOOK = "https://YOUR_API_ID.execute-api.us-east-1.amazonaws.com/prod/sync-samples"

# Configurar webhook para carpeta monitoreada
watch_response = service.files().watch(
    fileId='1hCAt1Pzzy993vAohNx3I_vjahfPaghLX',
    body={
        'id': 'watch-drive-webhook-001',
        'type': 'web_hook',
        'address': WATCH_DRIVE_WEBHOOK,
        'payload': True
    }
).execute()

print("Watch Drive Webhook:", watch_response)

# Configurar webhook para carpeta de templates
sync_response = service.files().watch(
    fileId='1uARvJbE8yE9UsManK8NAKY8FvGzYz_fg',
    body={
        'id': 'sync-samples-webhook-001',
        'type': 'web_hook',
        'address': SYNC_SAMPLES_WEBHOOK,
        'payload': True
    }
).execute()

print("Sync Samples Webhook:", sync_response)
```

### 4.3 Ejecutar configuración de webhooks
```bash
# Instalar dependencias
pip install google-api-python-client google-auth

# Ejecutar script
python setup_webhooks.py
```

## 🧪 Paso 5: Testing

### 5.1 Subir templates iniciales
1. **Navegar a la carpeta de templates**: https://drive.google.com/drive/folders/1uARvJbE8yE9UsManK8NAKY8FvGzYz_fg
2. **Subir archivos template** (docs, sheets, etc.)
3. **Verificar sincronización** en CloudWatch Logs

### 5.2 Probar automatización
1. **Crear nueva carpeta** en: https://drive.google.com/drive/folders/1hCAt1Pzzy993vAohNx3I_vjahfPaghLX
2. **Verificar que se copien los templates** automáticamente
3. **Revisar logs** en CloudWatch

### 5.3 Verificar logs
```bash
# Ver logs de WatchDrive Lambda
aws logs tail /aws/lambda/drive-folder-automation-watch-drive --follow

# Ver logs de CreateFilesInFolder Lambda
aws logs tail /aws/lambda/drive-folder-automation-create-files-in-folder --follow

# Ver logs de SyncSamplesToS3 Lambda
aws logs tail /aws/lambda/drive-folder-automation-sync-samples-to-s3 --follow
```

## 🔧 Troubleshooting

### Error: "Access denied"
- Verificar que el Service Account tenga permisos de **Editor** en ambas carpetas
- Confirmar que las carpetas estén compartidas correctamente

### Error: "Webhook not receiving events"
- Verificar que las URLs de webhook sean correctas y accesibles
- Confirmar que los webhooks estén configurados en Google Drive
- Revisar logs de API Gateway

### Error: "Credentials not found"
- Verificar que el secret esté configurado en AWS Secrets Manager
- Confirmar que el JSON de credenciales sea válido
- Verificar permisos IAM para acceder al secret

## 📚 Referencias

- [Google Drive API Documentation](https://developers.google.com/drive/api/v3/about-sdk)
- [Google Drive Push Notifications](https://developers.google.com/drive/api/v3/push)
- [AWS Secrets Manager](https://docs.aws.amazon.com/secretsmanager/)
- [AWS Lambda Environment Variables](https://docs.aws.amazon.com/lambda/latest/dg/configuration-envvars.html)