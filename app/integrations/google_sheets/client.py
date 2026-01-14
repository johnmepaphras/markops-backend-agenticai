"""Google Sheets API client."""

from typing import Any

import gspread
from google.oauth2.service_account import Credentials

from app.config import get_settings
from app.integrations.base import BaseIntegration
from app.logging_config import get_logger

logger = get_logger(__name__)
settings = get_settings()


class GoogleSheetsClient(BaseIntegration):
    """Client for Google Sheets API integration."""

    def __init__(self):
        """Initialize Google Sheets client."""
        super().__init__()
        self.client: gspread.Client | None = None

    async def authenticate(self) -> bool:
        """
        Initialize Google Sheets API client.
        
        Returns:
            True if authentication successful
        """
        try:
            creds = Credentials.from_service_account_file(
                settings.google_sheets_credentials_file,
                scopes=settings.google_sheets_scopes_list,
            )
            self.client = gspread.authorize(creds)
            logger.info("google_sheets_authentication_successful")
            return True
        except Exception as e:
            logger.error("google_sheets_authentication_failed", error=str(e))
            return False

    async def fetch_data(self, **kwargs) -> dict[str, Any]:
        """
        Fetch data from Google Sheets.
        
        Args:
            **kwargs: Google Sheets-specific parameters
            
        Returns:
            Fetched data
        """
        spreadsheet_id = kwargs.get("spreadsheet_id")
        worksheet_name = kwargs.get("worksheet_name", "Sheet1")
        
        if not spreadsheet_id:
            raise ValueError("spreadsheet_id is required")

        return await self.read_sheet(spreadsheet_id, worksheet_name)

    async def read_sheet(
        self, spreadsheet_id: str, worksheet_name: str = "Sheet1"
    ) -> list[dict[str, Any]]:
        """
        Read data from a Google Sheet.
        
        Args:
            spreadsheet_id: Spreadsheet ID
            worksheet_name: Worksheet name
            
        Returns:
            List of rows as dictionaries
        """
        if not self.client:
            await self.authenticate()

        try:
            spreadsheet = self.client.open_by_key(spreadsheet_id)
            worksheet = spreadsheet.worksheet(worksheet_name)
            
            # Get all records as list of dictionaries
            records = worksheet.get_all_records()
            
            logger.info(
                "google_sheets_read_successful",
                spreadsheet_id=spreadsheet_id,
                worksheet=worksheet_name,
                rows_count=len(records),
            )
            
            return records
        except Exception as e:
            logger.error(
                "google_sheets_read_failed",
                spreadsheet_id=spreadsheet_id,
                worksheet=worksheet_name,
                error=str(e),
            )
            raise

    async def write_sheet(
        self,
        spreadsheet_id: str,
        data: list[dict[str, Any]],
        worksheet_name: str = "Sheet1",
        clear_first: bool = False,
    ) -> None:
        """
        Write data to a Google Sheet.
        
        Args:
            spreadsheet_id: Spreadsheet ID
            data: List of dictionaries to write
            worksheet_name: Worksheet name
            clear_first: Whether to clear existing data first
        """
        if not self.client:
            await self.authenticate()

        try:
            spreadsheet = self.client.open_by_key(spreadsheet_id)
            
            try:
                worksheet = spreadsheet.worksheet(worksheet_name)
            except gspread.WorksheetNotFound:
                worksheet = spreadsheet.add_worksheet(
                    title=worksheet_name, rows=1000, cols=20
                )

            if clear_first:
                worksheet.clear()

            if not data:
                return

            # Get headers from first row
            headers = list(data[0].keys())
            
            # Prepare rows
            rows = [headers]
            for item in data:
                rows.append([item.get(header, "") for header in headers])

            # Update sheet
            worksheet.update(rows, "A1")
            
            logger.info(
                "google_sheets_write_successful",
                spreadsheet_id=spreadsheet_id,
                worksheet=worksheet_name,
                rows_count=len(data),
            )
        except Exception as e:
            logger.error(
                "google_sheets_write_failed",
                spreadsheet_id=spreadsheet_id,
                worksheet=worksheet_name,
                error=str(e),
            )
            raise

    async def append_rows(
        self, spreadsheet_id: str, data: list[dict[str, Any]], worksheet_name: str = "Sheet1"
    ) -> None:
        """
        Append rows to a Google Sheet.
        
        Args:
            spreadsheet_id: Spreadsheet ID
            data: List of dictionaries to append
            worksheet_name: Worksheet name
        """
        if not self.client:
            await self.authenticate()

        try:
            spreadsheet = self.client.open_by_key(spreadsheet_id)
            worksheet = spreadsheet.worksheet(worksheet_name)

            if not data:
                return

            # Get existing headers
            headers = worksheet.row_values(1)
            
            # Prepare rows
            rows = []
            for item in data:
                rows.append([item.get(header, "") for header in headers])

            # Append rows
            worksheet.append_rows(rows)
            
            logger.info(
                "google_sheets_append_successful",
                spreadsheet_id=spreadsheet_id,
                worksheet=worksheet_name,
                rows_count=len(data),
            )
        except Exception as e:
            logger.error(
                "google_sheets_append_failed",
                spreadsheet_id=spreadsheet_id,
                worksheet=worksheet_name,
                error=str(e),
            )
            raise

    async def sync(self, **kwargs) -> None:
        """
        Sync data to/from Google Sheets.
        
        Args:
            **kwargs: Sync parameters
        """
        operation = kwargs.get("operation", "read")  # read or write
        spreadsheet_id = kwargs.get("spreadsheet_id")
        
        if not spreadsheet_id:
            raise ValueError("spreadsheet_id is required")

        logger.info(
            "google_sheets_sync_started",
            operation=operation,
            spreadsheet_id=spreadsheet_id,
        )

        try:
            if operation == "read":
                data = await self.read_sheet(
                    spreadsheet_id, kwargs.get("worksheet_name", "Sheet1")
                )
                # TODO: Store data in database
            elif operation == "write":
                # TODO: Fetch data from database
                # await self.write_sheet(spreadsheet_id, data, ...)
                pass

            logger.info("google_sheets_sync_completed", spreadsheet_id=spreadsheet_id)
        except Exception as e:
            logger.error(
                "google_sheets_sync_failed", spreadsheet_id=spreadsheet_id, error=str(e)
            )
            raise
