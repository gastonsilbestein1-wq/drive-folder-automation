import json
import boto3
import os
import logging
from typing import Dict, Any, List
import io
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

def lambda_handler(event: Dict[str, Any], context: Any) -> Dict[str, Any]:
    """
    Lambda function to sync template files from Google Drive to S3.
    When any change occurs in the templates folder, completely replaces
    S3 sample/ folder with current Drive templates folder contents.
    
    Args:
        event: API Gateway event from Google Drive webhook
        context: Lambda context object
        
    Returns:
        API Gateway response
    """
    try:
        logger.info(f"Received template sync webhook: {json.dumps(event)}")
        
        # Parse webhook data
        webhook_data = parse_webhook_event(event)
        
        if not webhook_data:
            logger.warning("No valid webhook data found")
            return create_response(200, "No action needed")
        
        # Always perform complete sync when webhook is received
        logger.info("Webhook received - performing complete templates sync")
        
        # Perform complete sync: clear S3 and copy all files from Drive
        sync_result = sync_all_templates()
        
        return create_response(200, f"Complete sync completed: {sync_result['message']}")
        
    except Exception as e:
        logger.error(f"Error processing template sync webhook: {str(e)}")
        return create_response(500, f"Error: {str(e)}")

def parse_webhook_event(event: Dict[str, Any]) -> Dict[str, Any]:
    """
    Parse the incoming webhook event from Google Drive.
    For this sync function, we always return the event to trigger sync.
    
    Args:
        event: Raw API Gateway event
        
    Returns:
        Parsed webhook data (always returns the event)
    """
    try:
        # Check if it's a Google Drive webhook by looking for specific headers
        headers = event.get('headers', {})
        if 'X-Goog-Channel-ID' in headers:
            logger.info(f"Google Drive webhook detected: Channel ID {headers['X-Goog-Channel-ID']}")
            logger.info(f"Resource State: {headers.get('X-Goog-Resource-State', 'unknown')}")
            return {'source': 'google_drive_webhook', 'channel_id': headers['X-Goog-Channel-ID']}
        
        # Handle other event formats
        if 'body' in event:
            if isinstance(event['body'], str) and event['body']:
                body = json.loads(event['body'])
            else:
                body = event['body'] or {}
        else:
            body = event
        
        # Always return something to trigger sync
        logger.info(f"Parsed webhook event: {json.dumps(body)}")
        return body or {'source': 'unknown_webhook'}
        
    except (json.JSONDecodeError, KeyError) as e:
        logger.error(f"Failed to parse webhook event: {str(e)}")
        # Even if parsing fails, return something to trigger sync
        return {'source': 'parse_error', 'error': str(e)}



def sync_all_templates() -> Dict[str, Any]:
    """
    Perform complete sync: clear S3 sample/ folder and copy all files from Drive templates folder.
    
    Returns:
        Sync operation result
    """
    try:
        from common.config import get_templates_folder_id, get_s3_bucket_name
        from common.google_drive_client import GoogleDriveClient
        
        templates_folder_id = get_templates_folder_id()
        bucket_name = get_s3_bucket_name()
        
        logger.info(f"Starting complete sync from Drive folder {templates_folder_id} to S3 {bucket_name}/sample/")
        
        # Step 1: Clear all files from S3 sample/ folder
        clear_s3_sample_folder(bucket_name)
        
        # Step 2: Get all files from Drive templates folder
        drive_client = GoogleDriveClient()
        template_files = drive_client.list_files_in_folder(templates_folder_id)
        
        logger.info(f"Found {len(template_files)} files in Drive templates folder")
        
        # Step 3: Copy each file from Drive to S3
        synced_files = []
        for file_info in template_files:
            try:
                file_id = file_info['id']
                file_name = file_info['name']
                mime_type = file_info.get('mimeType', 'application/octet-stream')
                
                logger.info(f"Syncing file: {file_name} (ID: {file_id})")
                
                # Download from Drive
                file_content = drive_client.download_file(file_id)
                
                # Upload to S3
                s3_key = f"sample/{file_name}"
                upload_file_to_s3(file_content, s3_key, mime_type)
                
                synced_files.append({
                    'file_id': file_id,
                    'file_name': file_name,
                    's3_key': s3_key,
                    'size': len(file_content)
                })
                
                logger.info(f"Successfully synced {file_name} to S3")
                
            except Exception as e:
                logger.error(f"Failed to sync file {file_info.get('name', 'unknown')}: {str(e)}")
                continue
        
        result = {
            'status': 'success',
            'message': f"Synced {len(synced_files)} files from Drive to S3",
            'synced_files': synced_files,
            'total_files_found': len(template_files)
        }
        
        logger.info(f"Complete sync finished: {result['message']}")
        return result
        
    except Exception as e:
        logger.error(f"Error in complete sync: {str(e)}")
        raise

def clear_s3_sample_folder(bucket_name: str) -> None:
    """
    Delete all files from the S3 sample/ folder.
    
    Args:
        bucket_name: S3 bucket name
    """
    try:
        logger.info(f"Clearing S3 sample/ folder in bucket {bucket_name}")
        
        # List all objects in sample/ folder
        response = s3_client.list_objects_v2(
            Bucket=bucket_name,
            Prefix='sample/'
        )
        
        objects = response.get('Contents', [])
        
        if not objects:
            logger.info("No files found in S3 sample/ folder")
            return
        
        # Delete all objects
        delete_keys = [{'Key': obj['Key']} for obj in objects]
        
        s3_client.delete_objects(
            Bucket=bucket_name,
            Delete={'Objects': delete_keys}
        )
        
        logger.info(f"Deleted {len(delete_keys)} files from S3 sample/ folder")
        
    except Exception as e:
        logger.error(f"Error clearing S3 sample/ folder: {str(e)}")
        raise



def upload_file_to_s3(file_content: bytes, s3_key: str, mime_type: str = None) -> None:
    """
    Upload file content to S3.
    
    Args:
        file_content: File content as bytes
        s3_key: S3 object key
        mime_type: MIME type of the file
    """
    try:
        # Usar configuración centralizada
        from common.config import get_s3_bucket_name
        bucket_name = get_s3_bucket_name()
        
        logger.info(f"Uploading to S3: {bucket_name}/{s3_key}")
        
        extra_args = {}
        if mime_type:
            extra_args['ContentType'] = mime_type
        
        s3_client.put_object(
            Bucket=bucket_name,
            Key=s3_key,
            Body=file_content,
            **extra_args
        )
        
        logger.info(f"Successfully uploaded to S3: {s3_key}")
        
    except ClientError as e:
        logger.error(f"Error uploading to S3: {str(e)}")
        raise

def delete_file_from_s3(s3_key: str) -> None:
    """
    Delete file from S3.
    
    Args:
        s3_key: S3 object key to delete
    """
    try:
        # Usar configuración centralizada
        from common.config import get_s3_bucket_name
        bucket_name = get_s3_bucket_name()
        
        logger.info(f"Deleting from S3: {bucket_name}/{s3_key}")
        
        s3_client.delete_object(
            Bucket=bucket_name,
            Key=s3_key
        )
        
        logger.info(f"Successfully deleted from S3: {s3_key}")
        
    except ClientError as e:
        if e.response['Error']['Code'] == 'NoSuchKey':
            logger.warning(f"File not found in S3: {s3_key}")
        else:
            logger.error(f"Error deleting from S3: {str(e)}")
            raise



def create_response(status_code: int, message: str) -> Dict[str, Any]:
    """
    Create API Gateway response.
    
    Args:
        status_code: HTTP status code
        message: Response message
        
    Returns:
        API Gateway response format
    """
    return {
        'statusCode': status_code,
        'headers': {
            'Content-Type': 'application/json',
            'Access-Control-Allow-Origin': '*'
        },
        'body': json.dumps({
            'message': message,
            'timestamp': context.aws_request_id if 'context' in globals() else None
        })
    }