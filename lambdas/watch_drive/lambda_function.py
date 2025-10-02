import json
import boto3
import os
import logging
import hashlib
from typing import Dict, Any

# Import Google API libraries
try:
    from google.oauth2.service_account import Credentials
    from googleapiclient.discovery import build
except ImportError:
    logger.warning("Google API libraries not available - folder detection will be limited")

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
sns_client = boto3.client('sns')

def lambda_handler(event: Dict[str, Any], context: Any) -> Dict[str, Any]:
    """
    Lambda function to handle Google Drive webhook notifications.
    Detects new folder creation and publishes events to SNS.
    
    Args:
        event: API Gateway event from Google Drive webhook
        context: Lambda context object
        
    Returns:
        API Gateway response
    """
    try:
        logger.info(f"Received webhook event: {json.dumps(event)}")
        
        # Extract webhook data
        webhook_data = parse_webhook_event(event)
        
        if not webhook_data:
            logger.warning("No valid webhook data found")
            return create_response(200, "No action needed")
        
        # Check if it's a folder creation event
        if is_folder_creation_event(webhook_data):
            folder_info = extract_folder_info(webhook_data)
            
            # Publish to SNS topic
            publish_folder_creation_event(folder_info)
            
            logger.info(f"Successfully processed folder creation: {folder_info['folder_id']}")
            return create_response(200, "Folder creation event processed")
        
        logger.info("Event is not a folder creation, ignoring")
        return create_response(200, "Event ignored")
        
    except Exception as e:
        logger.error(f"Error processing webhook: {str(e)}")
        return create_response(500, f"Error: {str(e)}")

def parse_webhook_event(event: Dict[str, Any]) -> Dict[str, Any]:
    """
    Parse the incoming webhook event from Google Drive.
    
    Args:
        event: Raw API Gateway event
        
    Returns:
        Parsed webhook data or None if invalid
    """
    try:
        # Google Drive webhooks send data in headers, not body
        headers = event.get('headers', {})
        
        # Debug: log all headers
        logger.info(f"Received headers: {json.dumps(headers)}")
        
        # Convert headers to lowercase for case-insensitive lookup
        headers_lower = {k.lower(): v for k, v in headers.items()}
        
        # Check for Google Drive webhook headers (case-insensitive)
        if 'x-goog-resource-state' in headers_lower:
            webhook_data = {
                'resource_state': headers_lower.get('x-goog-resource-state'),
                'resource_id': headers_lower.get('x-goog-resource-id'),
                'resource_uri': headers_lower.get('x-goog-resource-uri'),
                'channel_id': headers_lower.get('x-goog-channel-id'),
                'changed': headers_lower.get('x-goog-changed'),
                'message_number': headers_lower.get('x-goog-message-number'),
                'expiration': headers_lower.get('x-goog-channel-expiration')
            }
            logger.info(f"Parsed webhook data: {json.dumps(webhook_data)}")
            return webhook_data
            
        logger.warning("No Google Drive webhook headers found")
        return None
        
    except Exception as e:
        logger.error(f"Failed to parse webhook event: {str(e)}")
        return None

def is_folder_creation_event(webhook_data: Dict[str, Any]) -> bool:
    """
    Determine if the webhook event represents a folder creation.
    
    Args:
        webhook_data: Parsed webhook data
        
    Returns:
        True if it's a folder creation event
    """
    try:
        resource_state = webhook_data.get('resource_state')
        changed = webhook_data.get('changed')
        
        # Only process if it's a folder content change
        if resource_state == 'update' and changed == 'children':
            # Additional check: verify a new folder was actually created
            from common.config import get_monitored_folder_id
            monitored_folder_id = get_monitored_folder_id()
            
            # Check if there's a new folder created in the last minute
            new_folder = find_newest_folder_created_recently(monitored_folder_id)
            if new_folder:
                logger.info(f"Detected new folder creation: {new_folder['name']} ({new_folder['id']})")
                return True
            else:
                logger.info("Children changed but no new folder found - likely file creation")
                return False
            
        logger.info(f"Not a folder creation event: {resource_state}, {changed}")
        return False
        
    except Exception as e:
        logger.error(f"Error checking folder creation event: {str(e)}")
        return False

def extract_folder_info(webhook_data: Dict[str, Any]) -> Dict[str, Any]:
    """
    Extract folder information from webhook data and find the newly created folder.
    
    Args:
        webhook_data: Parsed webhook data
        
    Returns:
        Dictionary with folder information
    """
    from common.config import get_monitored_folder_id
    
    monitored_folder_id = get_monitored_folder_id()
    
    # Find the most recently created folder in the monitored directory
    new_folder_info = find_newest_folder_created_recently(monitored_folder_id)
    
    if new_folder_info:
        new_folder_id = new_folder_info['id']
        logger.info(f"Found new folder: {new_folder_info['name']} ({new_folder_id})")
    else:
        logger.warning("No recently created folder found - ignoring event")
        return None  # Don't process if no new folder found
    
    folder_info = {
        'folder_id': new_folder_id,
        'folder_name': new_folder_info['name'],
        'parent_folder_id': monitored_folder_id,  # The monitored folder is the parent
        'timestamp': new_folder_info['createdTime'],  # Use actual creation time for deduplication
        'channel_id': webhook_data.get('channel_id'),
        'resource_uri': webhook_data.get('resource_uri')
    }
    
    logger.info(f"Extracted folder info: new_folder_id={new_folder_id}, parent={monitored_folder_id}")
    return folder_info

def find_newest_folder_created_recently(parent_folder_id: str) -> dict:
    """
    Find folders created in the last 5 minutes in the specified parent folder.
    
    Args:
        parent_folder_id: ID of the parent folder to search in
        
    Returns:
        Dict with folder info, or None if no recent folders found
    """
    try:
        from google.oauth2.service_account import Credentials
        from googleapiclient.discovery import build
        from datetime import datetime, timedelta
        import os
        
        # Get service account credentials from AWS Secrets Manager
        import boto3
        
        secret_name = os.environ.get('GOOGLE_SERVICE_ACCOUNT_SECRET')
        secrets_client = boto3.client('secretsmanager')
        response = secrets_client.get_secret_value(SecretId=secret_name)
        service_account_info = json.loads(response['SecretString'])
        
        credentials = Credentials.from_service_account_info(
            service_account_info,
            scopes=['https://www.googleapis.com/auth/drive']
        )
        
        drive_service = build('drive', 'v3', credentials=credentials)
        
        # Get current time minus 5 minutes in RFC3339 format
        five_minutes_ago = datetime.utcnow() - timedelta(minutes=5)
        time_filter = five_minutes_ago.strftime('%Y-%m-%dT%H:%M:%S.%fZ')
        
        logger.info(f"Searching for folders created after: {time_filter}")
        logger.info(f"Searching in parent folder: {parent_folder_id}")
        
        # Search for folders created in the last 5 minutes
        query = f"'{parent_folder_id}' in parents and mimeType='application/vnd.google-apps.folder' and trashed=false and createdTime > '{time_filter}'"
        logger.info(f"Drive API query: {query}")
        
        results = drive_service.files().list(
            q=query,
            orderBy='createdTime desc',
            pageSize=10,
            fields='files(id, name, createdTime, parents)',
            supportsAllDrives=True,
            includeItemsFromAllDrives=True
        ).execute()
        
        folders = results.get('files', [])
        logger.info(f"Found {len(folders)} folders matching criteria")
        
        # Log all found folders for debugging
        for i, folder in enumerate(folders):
            logger.info(f"Folder {i+1}: {folder['name']} (ID: {folder['id']}, Created: {folder['createdTime']})")
        
        if folders:
            newest_folder = folders[0]
            logger.info(f"Selected newest folder: {newest_folder['name']} (ID: {newest_folder['id']})")
            return newest_folder
        else:
            logger.info("No recently created folders found")
            
            # Also search for ALL folders to see what's there
            all_query = f"'{parent_folder_id}' in parents and mimeType='application/vnd.google-apps.folder' and trashed=false"
            logger.info(f"Checking all folders with query: {all_query}")
            
            all_results = drive_service.files().list(
                q=all_query,
                orderBy='createdTime desc',
                pageSize=5,
                fields='files(id, name, createdTime)',
                supportsAllDrives=True,
                includeItemsFromAllDrives=True
            ).execute()
            
            all_folders = all_results.get('files', [])
            logger.info(f"Total folders in parent: {len(all_folders)}")
            for i, folder in enumerate(all_folders):
                logger.info(f"Existing folder {i+1}: {folder['name']} (Created: {folder['createdTime']})")
            
            return None
            
    except Exception as e:
        logger.error(f"Error finding recent folders: {str(e)}")
        return None

def find_newest_folder(parent_folder_id: str) -> str:
    """
    Find the most recently created folder in the specified parent folder.
    
    Args:
        parent_folder_id: ID of the parent folder to search in
        
    Returns:
        ID of the newest folder, or None if no folders found
    """
    folder_info = find_newest_folder_created_recently(parent_folder_id)
    return folder_info['id'] if folder_info else None

def publish_folder_creation_event(folder_info: Dict[str, Any]) -> None:
    """
    Publish folder creation event to SNS topic.
    
    Args:
        folder_info: Dictionary with folder information
    """
    try:
        # Usar configuración centralizada
        from common.config import (
            get_sns_topic_arn, get_monitored_folder_id, 
            get_s3_bucket_name, get_templates_folder_id
        )
        
        sns_topic_arn = get_sns_topic_arn()
        monitored_folder_id = get_monitored_folder_id()
        s3_bucket_name = get_s3_bucket_name()
        templates_folder_id = get_templates_folder_id()
        
        logger.info(f"Using SNS Topic: {sns_topic_arn}")
        logger.info(f"Monitoring folder: {monitored_folder_id} (https://drive.google.com/drive/folders/{monitored_folder_id})")
        logger.info(f"Templates folder: {templates_folder_id} (https://drive.google.com/drive/folders/{templates_folder_id})")
        logger.info(f"S3 Bucket: {s3_bucket_name}")
        
        message = {
            'event_type': 'folder_created',
            'folder_id': folder_info['folder_id'],
            'folder_name': folder_info['folder_name'],
            'parent_folder_id': folder_info['parent_folder_id'],
            'timestamp': folder_info['timestamp'],
            'monitored_folder_id': monitored_folder_id,
            's3_bucket_name': s3_bucket_name,
            'templates_folder_id': templates_folder_id
        }
        
        # Create deduplication key based on folder ID and timestamp
        dedup_key = f"{folder_info['folder_id']}_{folder_info['timestamp']}"
        dedup_hash = hashlib.md5(dedup_key.encode()).hexdigest()[:8]
        
        logger.info(f"Deduplication key: {dedup_hash}")
        
        response = sns_client.publish(
            TopicArn=sns_topic_arn,
            Message=json.dumps(message),
            Subject='Drive Folder Created',
            MessageDeduplicationId=dedup_hash,
            MessageGroupId='drive-folder-events'
        )
        
        logger.info(f"Published SNS message with deduplication: {response['MessageId']}")
        
    except Exception as e:
        logger.error(f"Failed to publish SNS message: {str(e)}")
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