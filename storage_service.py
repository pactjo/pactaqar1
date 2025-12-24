"""
Object Storage Service for PACT Platform
Provides file upload, download, and management using Replit Object Storage
"""
import os
import uuid
import json
import requests
from datetime import datetime, timedelta
from typing import Optional, Dict, Any, Tuple
from flask import Response, stream_with_context

REPLIT_SIDECAR_ENDPOINT = "http://127.0.0.1:1106"


class ObjectStorageError(Exception):
    """Base exception for object storage errors"""
    pass


class ObjectNotFoundError(ObjectStorageError):
    """Raised when an object is not found"""
    pass


class StorageService:
    """Service for interacting with Replit Object Storage"""
    
    def __init__(self):
        self.public_paths = self._get_public_object_paths()
        self.private_dir = self._get_private_object_dir()
    
    def _get_public_object_paths(self) -> list:
        """Get configured public object search paths"""
        paths_str = os.environ.get("PUBLIC_OBJECT_SEARCH_PATHS", "")
        paths = [p.strip() for p in paths_str.split(",") if p.strip()]
        return paths
    
    def _get_private_object_dir(self) -> str:
        """Get configured private object directory"""
        return os.environ.get("PRIVATE_OBJECT_DIR", "")
    
    def _sign_url(self, bucket_name: str, object_name: str, method: str = "PUT", ttl_sec: int = 900) -> str:
        """Generate a signed URL for object storage operations"""
        request_data = {
            "bucket_name": bucket_name,
            "object_name": object_name,
            "method": method,
            "expires_at": (datetime.utcnow() + timedelta(seconds=ttl_sec)).isoformat() + "Z"
        }
        
        try:
            response = requests.post(
                f"{REPLIT_SIDECAR_ENDPOINT}/object-storage/signed-object-url",
                json=request_data,
                headers={"Content-Type": "application/json"}
            )
            
            if response.status_code == 200:
                return response.json().get("signed_url", "")
            else:
                raise ObjectStorageError(f"Failed to sign URL: {response.status_code}")
        except requests.RequestException as e:
            raise ObjectStorageError(f"Network error signing URL: {str(e)}")
    
    def _parse_object_path(self, path: str) -> Tuple[str, str]:
        """Parse object path into bucket name and object name"""
        if not path.startswith("/"):
            path = "/" + path
        
        parts = path.split("/")
        if len(parts) < 3:
            raise ObjectStorageError("Invalid path: must contain bucket name")
        
        bucket_name = parts[1]
        object_name = "/".join(parts[2:])
        
        return bucket_name, object_name
    
    def get_upload_url(self, file_type: str = "document") -> Dict[str, str]:
        """
        Generate a presigned URL for uploading a file
        
        Returns:
            Dict with 'upload_url' and 'object_path' keys
        """
        if not self.private_dir:
            raise ObjectStorageError("PRIVATE_OBJECT_DIR not configured")
        
        object_id = str(uuid.uuid4())
        timestamp = datetime.utcnow().strftime("%Y%m%d")
        object_path = f"{self.private_dir}/uploads/{file_type}/{timestamp}/{object_id}"
        
        bucket_name, object_name = self._parse_object_path(object_path)
        signed_url = self._sign_url(bucket_name, object_name, "PUT")
        
        return {
            "upload_url": signed_url,
            "object_path": f"/objects/{file_type}/{timestamp}/{object_id}",
            "object_id": object_id
        }
    
    def get_download_url(self, object_path: str, ttl_sec: int = 3600) -> str:
        """Generate a presigned URL for downloading a file"""
        if object_path.startswith("/objects/"):
            entity_path = object_path[len("/objects/"):]
            full_path = f"{self.private_dir}/uploads/{entity_path}"
        else:
            full_path = object_path
        
        bucket_name, object_name = self._parse_object_path(full_path)
        return self._sign_url(bucket_name, object_name, "GET", ttl_sec)
    
    def delete_object(self, object_path: str) -> bool:
        """Delete an object from storage"""
        try:
            if object_path.startswith("/objects/"):
                entity_path = object_path[len("/objects/"):]
                full_path = f"{self.private_dir}/uploads/{entity_path}"
            else:
                full_path = object_path
            
            bucket_name, object_name = self._parse_object_path(full_path)
            delete_url = self._sign_url(bucket_name, object_name, "DELETE")
            
            response = requests.delete(delete_url)
            return response.status_code in [200, 204]
        except Exception as e:
            print(f"Error deleting object: {e}")
            return False


class DocumentStorageService:
    """High-level service for storing platform documents"""
    
    def __init__(self):
        self.storage = StorageService()
    
    def upload_kyc_document(self, user_id: str, doc_type: str) -> Dict[str, str]:
        """Get upload URL for KYC document"""
        upload_info = self.storage.get_upload_url(f"kyc/{user_id}/{doc_type}")
        return upload_info
    
    def upload_property_document(self, property_id: str) -> Dict[str, str]:
        """Get upload URL for property document"""
        upload_info = self.storage.get_upload_url(f"properties/{property_id}")
        return upload_info
    
    def upload_contract(self, investment_id: str) -> Dict[str, str]:
        """Get upload URL for investment contract"""
        upload_info = self.storage.get_upload_url(f"contracts/{investment_id}")
        return upload_info
    
    def upload_certificate(self, shareholder_id: str) -> Dict[str, str]:
        """Get upload URL for share certificate"""
        upload_info = self.storage.get_upload_url(f"certificates/{shareholder_id}")
        return upload_info
    
    def get_document_url(self, document_path: str) -> str:
        """Get download URL for a document"""
        return self.storage.get_download_url(document_path)


def init_storage_routes(app):
    """Initialize storage-related routes for the Flask app"""
    from flask import request, jsonify
    from functools import wraps
    
    def login_required(f):
        @wraps(f)
        def decorated(*args, **kwargs):
            from flask import session
            if 'user_id' not in session:
                return jsonify({'error': 'Authentication required'}), 401
            return f(*args, **kwargs)
        return decorated
    
    @app.route('/api/storage/upload-url', methods=['POST'])
    @login_required
    def get_upload_url():
        """Get a presigned URL for file upload"""
        data = request.get_json()
        file_type = data.get('file_type', 'document')
        entity_id = data.get('entity_id', '')
        
        try:
            doc_storage = DocumentStorageService()
            
            if file_type == 'kyc':
                from flask import session
                result = doc_storage.upload_kyc_document(session['user_id'], entity_id)
            elif file_type == 'property':
                result = doc_storage.upload_property_document(entity_id)
            elif file_type == 'contract':
                result = doc_storage.upload_contract(entity_id)
            elif file_type == 'certificate':
                result = doc_storage.upload_certificate(entity_id)
            else:
                storage = StorageService()
                result = storage.get_upload_url(file_type)
            
            return jsonify(result)
        except ObjectStorageError as e:
            return jsonify({'error': str(e)}), 500
    
    @app.route('/api/storage/download-url', methods=['POST'])
    @login_required
    def get_download_url():
        """Get a presigned URL for file download"""
        data = request.get_json()
        object_path = data.get('object_path', '')
        
        if not object_path:
            return jsonify({'error': 'object_path is required'}), 400
        
        try:
            storage = StorageService()
            url = storage.get_download_url(object_path)
            return jsonify({'download_url': url})
        except ObjectStorageError as e:
            return jsonify({'error': str(e)}), 500
    
    return app
