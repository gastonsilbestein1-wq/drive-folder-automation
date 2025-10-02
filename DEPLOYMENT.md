# Guía de Despliegue - Drive Folder Automation

## 📋 Prerrequisitos

### 1. AWS CLI Configurado
```bash
aws configure
# Configurar Access Key, Secret Key, Region (us-east-1), Output format (json)
```

### 2. Google Cloud Service Account
1. Crear proyecto en Google Cloud Console
2. Habilitar Google Drive API
3. Crear Service Account con permisos de Drive
4. Descargar archivo JSON de credenciales
5. Compartir carpetas de Google Drive con el email del Service Account

### 3. Carpetas de Google Drive
- **Carpeta Monitoreada**: Donde se crearán nuevas subcarpetas
- **Carpeta Templates**: Donde se almacenan los archivos template

## 🚀 Despliegue Paso a Paso

### 1. Clonar Repositorio
```bash
git clone <repository-url>
cd drive-folder-automation
```

### 2. Configurar Variables (Opcional)
```bash
export GOOGLE_DRIVE_FOLDER_ID="tu_folder_id_monitoreado"
export GOOGLE_TEMPLATES_FOLDER_ID="tu_templates_folder_id"
```

### 3. Desplegar Infraestructura
```bash
chmod +x deploy.sh
./deploy.sh
```

### 4. Configurar Credenciales de Google
```bash
# Actualizar el secreto con las credenciales reales
aws secretsmanager update-secret \
  --secret-id drive-folder-automation-google-service-account \
  --secret-string file://path/to/your/service-account.json
```

### 5. Desplegar Código de Lambda Functions
```bash
# Para cada función lambda, crear package y actualizar
cd lambdas/watch_drive
zip -r watch-drive.zip . -x "*.pyc" "__pycache__/*"
aws lambda update-function-code \
  --function-name drive-folder-automation-watch-drive \
  --zip-file fileb://watch-drive.zip

cd ../create_files_in_folder
pip install -r requirements.txt -t .
cp -r ../common .
zip -r create-files.zip . -x "*.pyc" "__pycache__/*"
aws lambda update-function-code \
  --function-name drive-folder-automation-create-files-in-folder \
  --zip-file fileb://create-files.zip

cd ../sync_samples_to_s3
pip install -r requirements.txt -t .
cp -r ../common .
zip -r sync-samples.zip . -x "*.pyc" "__pycache__/*"
aws lambda update-function-code \
  --function-name drive-folder-automation-sync-samples-to-s3 \
  --zip-file fileb://sync-samples.zip
```

### 6. Configurar Webhooks de Google Drive
```python
# Usar el script de configuración de webhooks
python3 -c "
import boto3, json, uuid
from google.oauth2 import service_account
from googleapiclient.discovery import build

# Obtener credenciales
secrets = boto3.client('secretsmanager')
creds = json.loads(secrets.get_secret_value(
    SecretId='drive-folder-automation-google-service-account'
)['SecretString'])

# Configurar cliente
credentials = service_account.Credentials.from_service_account_info(
    creds, scopes=['https://www.googleapis.com/auth/drive']
)
service = build('drive', 'v3', credentials=credentials)

# Obtener URLs de webhook
cf = boto3.client('cloudformation')
outputs = cf.describe_stacks(StackName='drive-folder-automation')['Stacks'][0]['Outputs']
api_url = next(o['OutputValue'] for o in outputs if o['OutputKey'] == 'WebhookAPIUrl')

# Configurar webhooks
folders = {
    'GOOGLE_DRIVE_FOLDER_ID': 'watch-drive',
    'GOOGLE_TEMPLATES_FOLDER_ID': 'sync-samples'
}

for env_var, endpoint in folders.items():
    folder_id = 'TU_FOLDER_ID'  # Reemplazar con ID real
    webhook_url = f'{api_url}/{endpoint}'
    webhook_id = f'{endpoint}-{uuid.uuid4().hex[:8]}'
    
    response = service.files().watch(
        fileId=folder_id,
        body={
            'id': webhook_id,
            'type': 'web_hook',
            'address': webhook_url,
            'payload': True
        },
        supportsAllDrives=True
    ).execute()
    
    print(f'Webhook {endpoint}: {response}')
"
```

## 🧪 Validación

### 1. Ejecutar Validación Completa
```bash
python3 validate_complete_system.py
```

### 2. Pruebas Manuales
```bash
# Probar sincronización
echo '{"source": "manual_test"}' | base64 | tr -d '\n' | \
xargs -I {} aws lambda invoke \
  --function-name drive-folder-automation-sync-samples-to-s3 \
  --payload {} response.json && cat response.json

# Monitorear logs
aws logs tail /aws/lambda/drive-folder-automation-watch-drive --follow
```

## 📊 Monitoreo

### CloudWatch Logs
- `/aws/lambda/drive-folder-automation-watch-drive`
- `/aws/lambda/drive-folder-automation-create-files-in-folder`
- `/aws/lambda/drive-folder-automation-sync-samples-to-s3`

### Métricas Clave
- Invocaciones de Lambda
- Errores de Lambda
- Mensajes en SQS Queue
- Mensajes en Dead Letter Queue

## 🔧 Troubleshooting

### Problemas Comunes

1. **Webhooks no funcionan**
   - Verificar que las carpetas estén compartidas con el Service Account
   - Revisar que los webhooks estén activos en Google Drive
   - Verificar logs de API Gateway

2. **Archivos no se copian**
   - Verificar permisos del Service Account
   - Revisar logs de create-files-in-folder Lambda
   - Verificar que los templates estén en S3

3. **Templates no se sincronizan**
   - Verificar webhook de templates folder
   - Revisar logs de sync-samples-to-s3 Lambda
   - Verificar permisos de S3

## 🗑️ Limpieza

```bash
# Eliminar stack completo
aws cloudformation delete-stack --stack-name drive-folder-automation

# Limpiar bucket S3 manualmente si es necesario
aws s3 rm s3://bucket-name --recursive
```