import logging
import os
from io import BytesIO
from azure.storage.blob import BlobServiceClient
from dotenv import load_dotenv
load_dotenv()
from app.utils.parameters import azure_load_parameters
azure_load_parameters()

STORAGECONTAINER= os.getenv(f'{os.getenv("environment")}-storage-container-name')
ACCOUNTCONNECTIONSTRING= os.getenv(f'{os.getenv("environment")}-storage-connection-string')
BLOBACCOUNT= os.getenv(f'{os.getenv("environment")}-storage-account-name')

print(STORAGECONTAINER)
def get_file_from_blob(blob_url):
    # Define your project directory for temporary files
    TEMP_FILES_DIR = "temporary-files"

    # Create the temporary directory if it doesn't exist
    if not os.path.exists(TEMP_FILES_DIR):
        os.makedirs(TEMP_FILES_DIR)
    try:
        blob_service_client = BlobServiceClient.from_connection_string(ACCOUNTCONNECTIONSTRING)
        container_name = STORAGECONTAINER
        blob_name = blob_url.split(container_name + "/")[1]
        blob_client = blob_service_client.get_blob_client(container=container_name, blob=blob_name)
        #download direct file
        download_stream = blob_client.download_blob()
        file_data = BytesIO()
        download_stream.readinto(file_data)
        file_data.seek(0)

        subdirectories_path = os.path.join(TEMP_FILES_DIR, os.path.dirname(blob_name))
        if not os.path.exists(subdirectories_path):
            os.makedirs(subdirectories_path)  # Create the subdirectories
        
        # Define the full file path within the temporary folder
        temp_file_path = os.path.join(subdirectories_path, os.path.basename(blob_name))
        
        # Save the file temporarily
        with open(temp_file_path, 'wb') as temp_file:
            temp_file.write(file_data.read())
        
        return temp_file_path, subdirectories_path
    except Exception as e:
        logging.error(f"Error in fetching file from blob storage: {str(e)}")
        raise 

def upload_file_to_blob(local_file_path, clientId):
    try:
        blob_service_client = BlobServiceClient.from_connection_string(ACCOUNTCONNECTIONSTRING)
        container_name = STORAGECONTAINER
        account = BLOBACCOUNT
        file_name = os.path.basename(local_file_path)
        key = f'Markops/{clientId}/{file_name}'
        # Create a ContainerClient
        container_client = blob_service_client.get_container_client(container_name)
        # Create a BlobClient for the file you want to upload
        blob_client = container_client.get_blob_client(key)
        # Upload the file to Azure Blob Storage
        with open(local_file_path, "rb") as data:
            blob_client.upload_blob(data, overwrite=True)
        blob_url = f'https://{account}.blob.core.windows.net/{container_name}/{key}'
        # Delete the local file after upload
        os.remove(local_file_path)
        return blob_url
    except Exception as e:
        logging.error(f"Error in fetching file from blob storage: {str(e)}")
        raise 