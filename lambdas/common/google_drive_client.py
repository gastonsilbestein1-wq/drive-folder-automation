import json
import boto3
import os
import logging
from typing import Dict, Any, List, Optional
from google.oauth2 import service_account
from googleapiclient.discovery import build
from googleapiclient.http import MediaIoBaseDownload, MediaIoBaseUpload
import io

logger = logging.getLogger(__name__)

class GoogleDriveClient:
    """Google Drive API client with AWS Secrets Manager integration."""
    
    def __init__(self):
        self.service = None
        self.credentials = None
        self._initialize_client()
    
    def _initialize_client(self):
        """Initialize Google Drive API client with service account credentials."""
        try:
            # Get credentials from AWS Secrets Manager
            secret_name = os.environ['GOOGLE_SERVICE_ACCOUNT_SECRET']
            secrets_client = boto3.client('secretsmanager')
            
            response = secrets_client.get_secret_value(SecretId=secret_name)
            credentials_json = json.loads(response['SecretString'])
            
            # Create credentials from service account info
            self.credentials = service_account.Credentials.from_service_account_info(
                credentials_json,
                scopes=['https://www.googleapis.com/auth/drive']
            )
            
            # Build Drive API service
            self.service = build('drive', 'v3', credentials=self.credentials)
            logger.info("Google Drive API client initialized successfully")
            
        except Exception as e:
            logger.error(f"Failed to initialize Google Drive client: {str(e)}")
            raise
    
    def list_files_in_folder(self, folder_id: str, page_size: int = 100) -> List[Dict[str, Any]]:
        """
        List files in a Google Drive folder.
        
        Args:
            folder_id: Google Drive folder ID
            page_size: Number of files to return per page
            
        Returns:
            List of file metadata
        """
        try:
            query = f"'{folder_id}' in parents and trashed=false"
            
            results = self.service.files().list(
                q=query,
                pageSize=page_size,
                fields="nextPageToken, files(id, name, mimeType, parents, modifiedTime, size)",
                supportsAllDrives=True,
                includeItemsFromAllDrives=True
            ).execute()
            
            files = results.get('files', [])
            logger.info(f"Found {len(files)} files in folder {folder_id}")
            
            return files
            
        except Exception as e:
            logger.error(f"Error listing files in folder {folder_id}: {str(e)}")
            raise
    
    def download_file(self, file_id: str) -> bytes:
        """
        Download file content from Google Drive.
        
        Args:
            file_id: Google Drive file ID
            
        Returns:
            File content as bytes
        """
        try:
            # Get file metadata first
            file_metadata = self.service.files().get(
                fileId=file_id,
                supportsAllDrives=True
            ).execute()
            mime_type = file_metadata.get('mimeType')
            
            # Handle Google Workspace files (docs, sheets, etc.)
            if mime_type.startswith('application/vnd.google-apps'):
                # Export Google Workspace files
                export_mime_type = self._get_export_mime_type(mime_type)
                request = self.service.files().export_media(fileId=file_id, mimeType=export_mime_type)
            else:
                # Download regular files
                request = self.service.files().get_media(fileId=file_id)
            
            file_io = io.BytesIO()
            downloader = MediaIoBaseDownload(file_io, request)
            
            done = False
            while done is False:
                status, done = downloader.next_chunk()
                logger.debug(f"Download progress: {int(status.progress() * 100)}%")
            
            file_content = file_io.getvalue()
            logger.info(f"Downloaded file {file_id}: {len(file_content)} bytes")
            
            return file_content
            
        except Exception as e:
            logger.error(f"Error downloading file {file_id}: {str(e)}")
            raise
    
    def upload_file(self, file_content: bytes, filename: str, parent_folder_id: str, 
                   mime_type: str = 'application/octet-stream') -> str:
        """
        Upload file to Google Drive folder.
        
        Args:
            file_content: File content as bytes
            filename: Name for the file
            parent_folder_id: Parent folder ID
            mime_type: MIME type of the file
            
        Returns:
            Created file ID
        """
        try:
            file_metadata = {
                'name': filename,
                'parents': [parent_folder_id]
            }
            
            media = MediaIoBaseUpload(
                io.BytesIO(file_content),
                mimetype=mime_type,
                resumable=True
            )
            
            file = self.service.files().create(
                body=file_metadata,
                media_body=media,
                fields='id',
                supportsAllDrives=True
            ).execute()
            
            file_id = file.get('id')
            logger.info(f"Uploaded file {filename} to folder {parent_folder_id}: {file_id}")
            
            return file_id
            
        except Exception as e:
            logger.error(f"Error uploading file {filename}: {str(e)}")
            raise
    
    def setup_webhook(self, folder_id: str, webhook_url: str, webhook_id: str) -> Dict[str, Any]:
        """
        Set up Google Drive webhook for folder changes.
        
        Args:
            folder_id: Folder ID to monitor
            webhook_url: Webhook endpoint URL
            webhook_id: Unique webhook identifier
            
        Returns:
            Webhook response data
        """
        try:
            body = {
                'id': webhook_id,
                'type': 'web_hook',
                'address': webhook_url,
                'payload': True
            }
            
            response = self.service.files().watch(
                fileId=folder_id,
                body=body,
                supportsAllDrives=True
            ).execute()
            
            logger.info(f"Set up webhook for folder {folder_id}: {response}")
            return response
            
        except Exception as e:
            logger.error(f"Error setting up webhook for folder {folder_id}: {str(e)}")
            raise
    
    def _get_export_mime_type(self, google_mime_type: str) -> str:
        """
        Get appropriate export MIME type for Google Workspace files.
        
        Args:
            google_mime_type: Google Workspace MIME type
            
        Returns:
            Export MIME type
        """
        export_map = {
            'application/vnd.google-apps.document': 'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
            'application/vnd.google-apps.spreadsheet': 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
            'application/vnd.google-apps.presentation': 'application/vnd.openxmlformats-officedocument.presentationml.presentation',
            'application/vnd.google-apps.drawing': 'image/png',
            'application/vnd.google-apps.script': 'application/vnd.google-apps.script+json'
        }
        
        return export_map.get(google_mime_type, 'application/pdf')