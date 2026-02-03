from abc import ABC, abstractmethod
import asyncio
import pandas as pd
import os

from app.utils.blob_storage import get_file_from_blob


class AnalyticsSource(ABC):

    @abstractmethod
    async def load_dataframe(self) -> pd.DataFrame:
        pass
    

class FileAnalyticsSource:

    def __init__(self, blob_url: str):
        self.blob_url = blob_url

    async def load_dataframe(self) -> pd.DataFrame:
        temp_file_path, base_dir = await FileAnalyticsSource.async_get_file_from_blob(self.blob_url)

        try:
            df = pd.read_excel(temp_file_path)
            return df
        finally:
            # Cleanup
            if os.path.exists(temp_file_path):
                os.remove(temp_file_path)

    
    async def async_get_file_from_blob(blob_url: str):
        loop = asyncio.get_running_loop()
        return await loop.run_in_executor(
            None,
            get_file_from_blob,
            blob_url,
        )


