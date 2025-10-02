import json
import boto3
import os
import logging
from typing import Dict, Any, List
import io
import time
from botocore.exceptions import ClientError

# Importar configuración centralizada
try:
    from common.config import log_current_config
    log_current_config()
except ImportError:
    # Fallback si no está disponible durante desarrollo
    pass

# Configure logging
logger = logging.getLogger()
logger.setLevel(logging.INFO)

# Initialize AWS clients
s3_client = boto3.client('s3')

# Cache para evitar procesamiento duplicado
processing_cache = {}

def lambda_handler(event: Dict[str, Any], context: Any) -> Dict[str, Any]:
    """
    Lambda function to create template files in new Google Drive folders.
    Triggered by SQS messages from folder creation events.
    
    Args:
        event: SQS event containing folder creation data
        context: Lambda context object
        
    Returns:
        Processing results
    """
    try:
        logger.info(f"Processing SQS event: {json.dumps(event)}")
        
        results = []
        
        # Process each SQS record
        for record in event.get('Records', []):
            try:
                result = process_folder_creation(record)
                results.append(result)
                
            except Exception as e:
                logger.error(f"Failed to process record {record.get('messageId', 'unknown')}: {str(e)}")
                results.append({
                    'messageId': record.get('messageId', 'unknown'),
                    'status': 'failed',
                    'error': str(e)
                })
        
        # Check if any processing failed
        failed_count = sum(1 for r in results if r['status'] == 'failed')
        
        if failed_count > 0:
            logger.warning(f"{failed_count} out of {len(results)} records failed processing")
            # SQS will retry failed messages based on redrive policy
        
        return {
            'statusCode': 200,
            'body': json.dumps({
                'processed': len(results),
                'failed': failed_count,
                'results': results
            })
        }
        
    except Exception as e:
        logger.error(f"Error in lambda handler: {str(e)}")
        raise

def process_folder_creation(record: Dict[str, Any]) -> Dict[str, Any]:
    """
    Process a single folder creation record.
    
    Args:
        record: SQS record containing SNS message
        
    Returns:
        Processing result
    """
    try:
        # Parse SNS message from SQS record
        sns_message = json.loads(record['body'])
        folder_data = json.loads(sns_message['Message'])
        
        folder_id = folder_data['folder_id']
        message_id = record.get('messageId', 'unknown')
        
        logger.info(f"Processing folder creation: {folder_id}")
        
        # Verificar si ya se procesó recientemente
        if is_recently_processed(folder_id, message_id):
            logger.info(f"Folder {folder_id} (message {message_id}) was recently processed, skipping to avoid duplicates")
            return {
                'messageId': message_id,
                'status': 'skipped',
                'reason': 'recently_processed',
                'folder_id': folder_id
            }
        
        # Marcar como en procesamiento
        mark_as_processing(folder_id, message_id)
        
        # Get template files from S3
        template_files = get_template_files_from_s3()
        
        if not template_files:
            logger.warning("No template files found in S3")
            return {
                'messageId': record.get('messageId'),
                'status': 'success',
                'message': 'No templates to copy'
            }
        
        # Copy each template file to the new Drive folder
        copied_files = []
        for template_file in template_files:
            try:
                result = copy_template_to_drive_folder(template_file, folder_data)
                copied_files.append(result)
                
            except Exception as e:
                logger.error(f"Failed to copy template {template_file['key']}: {str(e)}")
                # Continue with other files even if one fails
                copied_files.append({
                    'template': template_file['key'],
                    'status': 'failed',
                    'error': str(e)
                })
        
        return {
            'messageId': record.get('messageId'),
            'status': 'success',
            'folder_id': folder_id,
            'copied_files': copied_files
        }
        
    except Exception as e:
        logger.error(f"Error processing folder creation: {str(e)}")
        raise

def get_template_files_from_s3() -> List[Dict[str, Any]]:
    """
    Retrieve list of template files from S3 bucket.
    
    Returns:
        List of template file information
    """
    try:
        # Usar configuración centralizada
        from common.config import get_s3_bucket_name
        bucket_name = get_s3_bucket_name()
        template_prefix = 'sample/'  # Templates stored in sample/ folder
        
        logger.info(f"Listing templates from S3 bucket: {bucket_name}/{template_prefix}")
        
        response = s3_client.list_objects_v2(
            Bucket=bucket_name,
            Prefix=template_prefix
        )
        
        template_files = []
        
        for obj in response.get('Contents', []):
            # Skip folder markers
            if obj['Key'].endswith('/'):
                continue
                
            template_files.append({
                'key': obj['Key'],
                'size': obj['Size'],
                'last_modified': obj['LastModified'].isoformat(),
                'filename': obj['Key'].split('/')[-1]  # Extract filename
            })
        
        logger.info(f"Found {len(template_files)} template files in S3")
        return template_files
        
    except ClientError as e:
        logger.error(f"Error listing S3 objects: {str(e)}")
        raise
    except Exception as e:
        logger.error(f"Unexpected error getting template files: {str(e)}")
        raise

def copy_template_to_drive_folder(template_file: Dict[str, Any], folder_data: Dict[str, Any]) -> Dict[str, Any]:
    """
    Copy a template file from S3 to Google Drive folder.
    
    Args:
        template_file: Template file information from S3
        folder_data: Target folder information
        
    Returns:
        Copy operation result
    """
    try:
        # Download file from S3
        file_content = download_file_from_s3(template_file['key'])
        
        # Upload to Google Drive
        drive_file_id = upload_file_to_drive(
            file_content=file_content,
            filename=template_file['filename'],
            parent_folder_id=folder_data['folder_id']
        )
        
        logger.info(f"Successfully copied {template_file['filename']} to Drive folder {folder_data['folder_id']}")
        
        return {
            'template': template_file['key'],
            'filename': template_file['filename'],
            'drive_file_id': drive_file_id,
            'status': 'success'
        }
        
    except Exception as e:
        logger.error(f"Error copying template to Drive: {str(e)}")
        raise

def download_file_from_s3(s3_key: str) -> bytes:
    """
    Download file content from S3.
    
    Args:
        s3_key: S3 object key
        
    Returns:
        File content as bytes
    """
    try:
        # Usar configuración centralizada
        from common.config import get_s3_bucket_name
        bucket_name = get_s3_bucket_name()
        
        logger.info(f"Downloading from S3: {bucket_name}/{s3_key}")
        
        response = s3_client.get_object(Bucket=bucket_name, Key=s3_key)
        return response['Body'].read()
        
    except ClientError as e:
        logger.error(f"Error downloading from S3: {str(e)}")
        raise

def upload_file_to_drive(file_content: bytes, filename: str, parent_folder_id: str) -> str:
    """
    Upload file to Google Drive folder.
    
    Args:
        file_content: File content as bytes
        filename: Name for the file in Drive
        parent_folder_id: Parent folder ID in Drive
        
    Returns:
        Created file ID in Drive
    """
    try:
        from common.google_drive_client import GoogleDriveClient
        
        logger.info(f"Uploading {filename} to Drive folder {parent_folder_id}")
        
        # Initialize Google Drive client
        drive_client = GoogleDriveClient()
        
        # Upload file to Google Drive
        file_id = drive_client.upload_file(
            file_content=file_content,
            filename=filename,
            parent_folder_id=parent_folder_id
        )
        
        logger.info(f"Successfully uploaded {filename}: {file_id}")
        return file_id
        
    except Exception as e:
        logger.error(f"Error uploading to Google Drive: {str(e)}")
        raise

def get_google_drive_service():
    """
    Initialize and return Google Drive API service.
    
    Returns:
        Google Drive API service object
    """
    # TODO: Implement Google Drive API service initialization
    # This would typically involve:
    # 1. Loading service account credentials from environment or AWS Secrets Manager
    # 2. Creating credentials object
    # 3. Building Drive API service
    
    pass

def is_recently_processed(folder_id: str, message_id: str, window_seconds: int = 60) -> bool:
    """
    Check if a folder was processed recently to avoid duplicates.
    
    Args:
        folder_id: Google Drive folder ID
        message_id: SQS message ID
        window_seconds: Time window in seconds to consider as "recent"
        
    Returns:
        True if folder was processed recently
    """
    current_time = time.time()
    
    # Limpiar entradas antiguas del cache
    cleanup_cache(current_time, window_seconds)
    
    # Crear clave única combinando folder_id y message_id
    cache_key = f"{folder_id}:{message_id}"
    
    # Verificar si ya se procesó este mensaje específico
    if cache_key in processing_cache:
        return True
    
    # Verificar si el folder_id fue procesado recientemente (ventana más corta)
    folder_entries = [k for k in processing_cache.keys() if k.startswith(f"{folder_id}:")]
    if folder_entries:
        # Si hay entradas recientes para este folder, verificar tiempo
        recent_entries = [
            k for k in folder_entries 
            if current_time - processing_cache[k] < 10  # Ventana de 10 segundos para mismo folder
        ]
        if recent_entries:
            logger.info(f"Folder {folder_id} has recent processing entries: {recent_entries}")
            return True
    
    return False

def mark_as_processing(folder_id: str, message_id: str) -> None:
    """
    Mark a folder as currently being processed.
    
    Args:
        folder_id: Google Drive folder ID
        message_id: SQS message ID
    """
    cache_key = f"{folder_id}:{message_id}"
    processing_cache[cache_key] = time.time()
    logger.info(f"Marked {cache_key} as processing at {time.time()}")

def cleanup_cache(current_time: float, window_seconds: int) -> None:
    """
    Remove old entries from the processing cache.
    
    Args:
        current_time: Current timestamp
        window_seconds: Time window to keep entries
    """
    expired_keys = [
        key for key, timestamp in processing_cache.items()
        if current_time - timestamp > window_seconds
    ]
    
    for key in expired_keys:
        del processing_cache[key]
    
    if expired_keys:
        logger.info(f"Cleaned up {len(expired_keys)} expired cache entries")