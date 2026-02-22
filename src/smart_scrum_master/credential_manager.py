"""
Credential Manager for secure storage and retrieval of JIRA credentials.

This module provides encryption/decryption of API tokens and manages credential
lifecycle with fallback to environment variables.
"""

import base64
import hashlib
import os
import json
import logging
from pathlib import Path
from typing import Optional
from datetime import datetime
from cryptography.fernet import Fernet
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC


from .models import StoredCredentials, CredentialValidationResult

logger = logging.getLogger(__name__)


class CredentialManager:
    """
    Manages secure storage and retrieval of JIRA credentials.
    
    Features:
    - Encrypts API tokens using Fernet (AES-128)
    - Stores credentials in encrypted JSON file
    - Provides fallback to environment variables
    - Validates credentials against JIRA API
    """
    
    def __init__(self, storage_path: str = ".credentials"):
        """
        Initialize CredentialManager with storage path.
        
        Args:
            storage_path: Directory path for storing encrypted credentials
        """
        self.storage_path = Path(storage_path)
        self.storage_path.mkdir(exist_ok=True)
        self.credentials_file = self.storage_path / "credentials.enc"
        self.key_file = self.storage_path / ".key"
        
        # Generate or load encryption key
        self._cipher = self._get_or_create_cipher()
        
        logger.info(f"CredentialManager initialized with storage path: {self.storage_path}")
    
    def _get_or_create_cipher(self) -> Fernet:
        """
        Get or create Fernet cipher for encryption/decryption.
        
        Returns:
            Fernet cipher instance
        """
        if self.key_file.exists():
            # Load existing key
            with open(self.key_file, 'rb') as f:
                key = f.read()
            logger.debug("Loaded existing encryption key")
        else:
            # Generate new key from system-specific data
            key = self._generate_encryption_key()
            with open(self.key_file, 'wb') as f:
                f.write(key)
            # Set restrictive permissions on key file
            os.chmod(self.key_file, 0o600)
            logger.info("Generated new encryption key")
            
        password = "my-secret-key-smart-scrum-master"
        key = base64.urlsafe_b64encode(hashlib.sha256(password.encode()).digest())
        
        return Fernet(key)
    
    def _generate_encryption_key(self) -> bytes:
        """
        Generate encryption key using PBKDF2.
        
        Uses system-specific data as password and a fixed salt.
        In production, consider using a user-provided password or system keyring.
        
        Returns:
            Base64-encoded encryption key
        """
        # Use system-specific data as password
        # In production, consider using user password or system keyring
        password = "gAAAAABpC7eRJBjJu4GwSZy7_DxNDoDkhNZr74Ue3KNY6QnRi2G3ZFLu7bViJsFyAQeYpyPXKZerBbFGMsG1hko8b9BhxVK1YlDsXItdxCX4GfW0ikX_or1AwOeIIgtzDAyZhu9peKay".encode()
        salt = b"smart_scrum_master_salt_v1"  # Fixed salt for consistency
        
        kdf = PBKDF2HMAC(
            algorithm=hashes.SHA256(),
            length=32,
            salt=salt,
            iterations=100000,
        )
        key = base64.urlsafe_b64encode(kdf.derive(password))
        return key
    
    def save_credentials(self, base_url: str, email: str, api_token: str, project_key: str) -> None:
        """
        Encrypt and save JIRA credentials.
        
        Args:
            base_url: JIRA base URL
            email: User email
            api_token: JIRA API token (will be encrypted)
            project_key: Default JIRA project key
        """
        try:
            # Encrypt the API token
            encrypted_token = self._cipher.encrypt(api_token.encode()).decode()
            
            # Create credentials object
            credentials = StoredCredentials(
                base_url=base_url,
                email=email,
                encrypted_token=encrypted_token,
                project_key=project_key,
                created_at=datetime.now(),
                updated_at=datetime.now()
            )
            
            # Save to file
            with open(self.credentials_file, 'w') as f:
                json.dump(credentials.model_dump(mode='json'), f, indent=2, default=str)
            
            # Set restrictive permissions
            os.chmod(self.credentials_file, 0o600)
            
            logger.info(f"Credentials saved successfully for {email}")
        except Exception as e:
            logger.error(f"Failed to save credentials: {e}")
            raise
    
    def load_credentials(self) -> Optional[dict]:
        """
        Load and decrypt stored credentials.
        
        Returns:
            Dictionary with decrypted credentials or None if not found
        """
        if not self.credentials_file.exists():
            logger.debug("No stored credentials found")
            return None
        
        try:
            with open(self.credentials_file, 'r') as f:
                data = json.load(f)
            
            # Decrypt the API token
            encrypted_token = data['encrypted_token']
            decrypted_token = self._cipher.decrypt(encrypted_token.encode()).decode()
            
            credentials = {
                'base_url': data['base_url'],
                'email': data['email'],
                'api_token': decrypted_token,
                'project_key': data['project_key']
            }
            
            logger.info(f"Credentials loaded successfully for {data['email']}")
            return credentials
        except Exception as e:
            logger.error(f"Failed to load credentials: {e}")
            return None
    
    def clear_credentials(self) -> None:
        """
        Securely delete stored credentials.
        
        Removes both the credentials file and encryption key.
        """
        try:
            if self.credentials_file.exists():
                # Overwrite file with random data before deletion (basic secure delete)
                file_size = self.credentials_file.stat().st_size
                with open(self.credentials_file, 'wb') as f:
                    f.write(os.urandom(file_size))
                self.credentials_file.unlink()
                logger.info("Credentials file securely deleted")
            
            if self.key_file.exists():
                self.key_file.unlink()
                logger.info("Encryption key deleted")
            
            logger.info("Credentials cleared successfully")
        except Exception as e:
            logger.error(f"Failed to clear credentials: {e}")
            raise
    
    def get_active_credentials(self) -> Optional[dict]:
        """
        Get active credentials with fallback to environment variables.
        
        Priority:
        1. Stored credentials (if available)
        2. Environment variables (JIRA_BASE_URL, JIRA_EMAIL, JIRA_API_TOKEN, JIRA_PROJECT_KEY)
        
        Returns:
            Dictionary with credentials or None if not available
        """
        # Try stored credentials first
        credentials = self.load_credentials()
        if credentials:
            logger.debug("Using stored credentials")
            return credentials
        
        # Fallback to environment variables
        env_base_url = os.getenv('JIRA_BASE_URL')
        env_email = os.getenv('JIRA_EMAIL')
        env_token = os.getenv('JIRA_API_TOKEN')
        env_project = os.getenv('JIRA_PROJECT_KEY')
        
        if all([env_base_url, env_email, env_token, env_project]):
            logger.debug("Using environment variable credentials")
            return {
                'base_url': env_base_url,
                'email': env_email,
                'api_token': env_token,
                'project_key': env_project
            }
        
        logger.warning("No credentials available (neither stored nor environment variables)")
        return None
    
    def validate_credentials(self, base_url: str, email: str, api_token: str) -> CredentialValidationResult:
        """
        Validate JIRA credentials by making a test API call.
        
        Makes a call to /rest/api/2/myself to verify authentication using Bearer token.
        
        Args:
            base_url: JIRA base URL
            email: User email
            api_token: JIRA API token (Bearer token)
        
        Returns:
            CredentialValidationResult with validation status
        """
        import requests
        
        try:
            # Normalize base URL
            base_url = base_url.rstrip('/')
            
            # Test API call to /rest/api/2/myself
            # Atlassian Cloud requires Basic auth: base64(email:api_token)
            url = f"{base_url}/rest/api/2/myself"
            token = base64.b64encode(f"{email}:{api_token}".encode()).decode()
            headers = {
                "Accept": "application/json",
                "Authorization": f"Basic {token}"
            }
            
            logger.info(f"Validating credentials for {email} at {base_url}")
            
            response = requests.get(url, headers=headers, timeout=10)
            
            if response.status_code == 200:
                user_data = response.json()
                
                # Get available projects
                projects_url = f"{base_url}/rest/api/2/project"
                projects_response = requests.get(projects_url, headers=headers, timeout=10)  # same Basic auth headers
                
                available_projects = []
                if projects_response.status_code == 200:
                    projects = projects_response.json()
                    available_projects = [p['key'] for p in projects]
                
                logger.info(f"Credentials validated successfully for {email}")
                return CredentialValidationResult(
                    is_valid=True,
                    jira_user=user_data.get('emailAddress') or user_data.get('name'),
                    available_projects=available_projects
                )
            
            elif response.status_code == 401:
                logger.warning(f"Authentication failed for {email}: Invalid credentials")
                return CredentialValidationResult(
                    is_valid=False,
                    error_message="Invalid email or API token. Please check your credentials."
                )
            
            elif response.status_code == 403:
                logger.warning(f"Authorization failed for {email}: Insufficient permissions")
                return CredentialValidationResult(
                    is_valid=False,
                    error_message="Access forbidden. Please check your JIRA permissions."
                )
            
            else:
                logger.error(f"Unexpected response status {response.status_code}")
                return CredentialValidationResult(
                    is_valid=False,
                    error_message=f"Unexpected error: {response.status_code} - {response.text}"
                )
        
        except requests.exceptions.ConnectionError as e:
            logger.error(f"Connection error: {e}")
            return CredentialValidationResult(
                is_valid=False,
                error_message="Cannot connect to JIRA. Please check the base URL and your network connection."
            )
        
        except requests.exceptions.Timeout as e:
            logger.error(f"Request timeout: {e}")
            return CredentialValidationResult(
                is_valid=False,
                error_message="Request timed out. Please try again."
            )
        
        except Exception as e:
            logger.error(f"Validation error: {e}")
            return CredentialValidationResult(
                is_valid=False,
                error_message=f"Validation failed: {str(e)}"
            )
