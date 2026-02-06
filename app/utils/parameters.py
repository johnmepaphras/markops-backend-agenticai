import os
import logging
from typing import List
from azure.identity import DefaultAzureCredential
from azure.keyvault.secrets import SecretClient
from fastapi import HTTPException

from app.utils.logging import setup_logging

logger = logging.getLogger(__name__)

# Helper function to set environment variables
def set_parameter(name: str, value: str):
    """set parameter"""
    if not value:
        msg = f'{name} is not defined'
        logging.error(msg)
        raise HTTPException(status_code=404, detail=msg)
    else:
        logger.warning('Loaded %s: %s', name, value[0:5])
        os.environ[name] = value


# Helper to initialize the Azure Key Vault client
def get_key_vault_client():
    """get key vault values"""
    try:
        key_vault_name = os.environ.get('AZURE_KEY_VAULT_NAME')
        if not key_vault_name:
            raise ValueError("Key Vault name is not defined in environment variables.")
        
        key_vault_url = f"https://{key_vault_name}.vault.azure.net/"
        credential = DefaultAzureCredential()  # Uses environment or managed identity
        client = SecretClient(vault_url=key_vault_url, credential=credential)
        return client
    except Exception as e:
        logging.error("Failed to create Key Vault client: %s", e)
        raise HTTPException(status_code=500, detail="Key Vault client initialization failed")


# Function to get a single secret from Azure Key Vault
def get_secret(secret_name: str):
    client = get_key_vault_client()
    
    try:
        secret = client.get_secret(secret_name)
        name = secret.name
        value = secret.value
        set_parameter(name=name, value=value)
        
        return value
    except Exception as e:
        logging.error(f"Error getting secret '{secret_name}': {e}")
        raise HTTPException(status_code=404, detail=f"Secret '{secret_name}' not found")


# Function to get multiple secrets from Azure Key Vault
def get_secrets(secret_names: List[str]):
    client = get_key_vault_client()
    
    for secret_name in secret_names:
        try:
            secret = client.get_secret(secret_name)
            name = secret.name
            value = secret.value
            set_parameter(name=name, value=value)
        except Exception as e:
            logging.error(f"Error getting secret '{secret_name}': {e}")
            raise HTTPException(status_code=404, detail=f"Secret '{secret_name}' not found")


# Load all parameters from Azure Key Vault
def azure_load_parameters():
    if not logging.getLogger().hasHandlers():
        setup_logging(level=logging.WARN)  # init setup

    try:
        # Load environment variable from Azure Key Vault
        environment = get_secret('environment')

        # Reset logger for production
        if 'prod' in os.environ['environment']:
            if not logging.getLogger().hasHandlers():
                setup_logging(level=logging.WARN)
        else:
            if not logging.getLogger().hasHandlers():
                setup_logging(level=logging.ERROR)


        # Load secrets for DB URI, queues, etc.
        parameters = [
            f'{environment}-storage-container-name',
            f'{environment}-storage-connection-string',
            f'{environment}-storage-account-name',
            f'{environment}-storage-account-key',
        ]

        get_secrets(parameters)
    
    except Exception as e:
        logging.error(f"Error loading parameters: %s", e)
        raise HTTPException(status_code=500, detail={"msg":f"Failed to load Azure parameters {e}"})
