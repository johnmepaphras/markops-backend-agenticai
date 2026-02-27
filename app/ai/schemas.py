from datetime import date
from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, Field

class ReportRequest(BaseModel):
    # query: str
    campaign_id: str
    start_date: str
    end_date: str

class Filters(BaseModel):
    start_date: date
    end_date: date

class CampaignReport(BaseModel):
    # client_id: str
    # campaign_id: str
    campaign_name: str
    source_type: str
    metrics: Dict[str, Any]
    graphs: List[Dict[str, Any]]
    filters: Filters

    def to_markdown(self) -> str:
        md = f"# Campaign Performance Report\n\n"
        md += f"## Campaign Info\n"
        # md += f"- **Client ID:** {self.client_id}\n"
        # md += f"- **Campaign ID:** {self.campaign_id}\n"
        md += f"- **Campaign Name:** {self.campaign_name}\n"
        md += f"- **Source Type:** {self.source_type}\n\n"

        md += "## Filters\n"
        md += f"- **Start Date:** {self.filters.start_date}\n"
        md += f"- **End Date:** {self.filters.end_date}\n\n"

        md += "## Metrics\n"
        for key, value in self.metrics.items():
            md += f"- **{key}:** {value}\n"

        return md

class AlertItem(BaseModel):
    title: str = Field(..., description="Short alert headline")
    description: str = Field(..., description="Why this alert was triggered")
    severity: str = Field(..., description="low | medium | high | critical")
    metric: Optional[str] = Field(None, description="Related metric name")
    current_value: Optional[float] = None
    previous_value: Optional[float] = None
    change_percentage: Optional[float] = None
    # suggested_action: Optional[str] = None


class CampaignSummaryResponse(BaseModel):
    summary: str = Field(..., description="Business level campaign summary")
    alerts: List[AlertItem] = Field(default_factory=list)