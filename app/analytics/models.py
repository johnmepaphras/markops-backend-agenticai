"""Database models for analytics and reporting."""

import uuid
from datetime import date, datetime
from typing import TYPE_CHECKING

from sqlalchemy import ARRAY, JSON, Column, Date, DateTime, Float, ForeignKey, Integer, String, Text, func
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.auth.models import User

if TYPE_CHECKING:
    from app.auth.models import User


class MarketingMetric(Base):
    """Model for storing marketing metrics from various sources."""

    __tablename__ = "marketing_metrics"
    __table_args__ = {"postgresql_partition_by": "RANGE (date)"}

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    source: Mapped[str] = mapped_column(
        String(50), nullable=False, index=True
    )  # facebook_ads, google_ads, etc.
    metric_type: Mapped[str] = mapped_column(
        String(50), nullable=False, index=True
    )  # impressions, clicks, etc.
    value: Mapped[float] = mapped_column(Float, nullable=False)
    dimensions: Mapped[dict] = mapped_column(
        JSONB, nullable=False, default=dict
    )  # campaign_id, ad_id, etc.
    date: Mapped[date] = mapped_column(Date, nullable=False, index=True, primary_key=True)
    created_at: Mapped[datetime] = mapped_column(
        default=datetime.utcnow, nullable=False
    )

    def __repr__(self) -> str:
        return f"<MarketingMetric {self.source}:{self.metric_type} on {self.date}>"


class Report(Base):
    """Model for saved reports."""

    __tablename__ = "reports"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=True)
    report_type: Mapped[str] = mapped_column(
        String(50), nullable=False
    )  # performance, roi, attribution
    config: Mapped[dict] = mapped_column(
        JSONB, nullable=False, default=dict
    )  # report configuration
    created_by_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id"), nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        default=datetime.utcnow, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False
    )

    # Relationships
    created_by: Mapped["User"] = relationship("User", lazy="selectin")

    def __repr__(self) -> str:
        return f"<Report {self.name}>"


class Dashboard(Base):
    """Model for dashboards."""

    __tablename__ = "dashboards"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    widgets: Mapped[dict] = mapped_column(
        JSONB, nullable=False, default=dict
    )  # widget configurations
    owner_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id"), nullable=False
    )
    is_public: Mapped[bool] = mapped_column(default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        default=datetime.utcnow, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False
    )

    # Relationships
    owner: Mapped["User"] = relationship("User", lazy="selectin")

    def __repr__(self) -> str:
        return f"<Dashboard {self.name}>"
    

class ReportUpload(Base):
    __tablename__ = "report_uploads"

    id = Column(Integer, primary_key=True, index=True)
    report_type = Column(String, index=True)
    filename = Column(String)
    row_data = Column(JSON)      # stores entire row as JSON
    uploaded_at = Column(DateTime, default=datetime.utcnow)

class AnalyticsRequest(Base):
    __tablename__ = "analytics_requests"

    id = Column(UUID(as_uuid=True), primary_key=True)
    source_type = Column(String, nullable=False)
    source_id = Column(Integer, nullable=True)  # file_id
    account_id = Column(String, nullable=True)  # GA / FB
    profile_id = Column(String, nullable=True)
    metrics = Column(ARRAY(String), nullable=False)
    filters = Column(JSON)
    status = Column(String, default="PENDING")
    error_message = Column(Text)
    created_at = Column(DateTime, default=func.now())
    completed_at = Column(DateTime)


class AnalyticsResult(Base):
    __tablename__ = "analytics_results"

    id = Column(UUID(as_uuid=True), primary_key=True)
    analytics_request_id = Column(
        UUID(as_uuid=True),
        ForeignKey("analytics_requests.id", ondelete="CASCADE"),
    )
    metric_name = Column(String, nullable=False)
    metric_value = Column(Float)
    computed_at = Column(DateTime, default=func.now())

class AnalyticsGraph(Base):
    __tablename__ = "analytics_graphs"

    id = Column(UUID(as_uuid=True), primary_key=True)
    analytics_request_id = Column(
        UUID(as_uuid=True),
        ForeignKey("analytics_requests.id", ondelete="CASCADE"),
    )
    graph_type = Column(String, nullable=False)
    metric_name = Column(String, nullable=False)
    graph_data = Column(JSONB, nullable=False)
    created_at = Column(DateTime, default=func.now())

class CampaignAnalytics(Base):
    __tablename__ = "campaign_analytics"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)

    analytics_request_id = Column(
        UUID(as_uuid=True),
        ForeignKey("analytics_requests.id", ondelete="CASCADE"),
    )
    profile_id = Column(String, nullable=True)
    client_id = Column(String, nullable=False)
    campaign_id = Column(String, nullable=False)
    campaign_name = Column(String, nullable=True)
    source_type = Column(String, nullable=True)
    metrics = Column(JSONB, nullable=True)
    graphs = Column(JSONB, nullable=True)
    filters = Column(JSONB, nullable=True)
    file_info = Column(JSONB, nullable=True)
    raw_data = Column(JSONB, nullable=True)
    created_at = Column(DateTime, default=func.now())

class AnalyticsRetryLog(Base):
    __tablename__ = "analytics_retry_logs"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    request_id = Column(UUID(as_uuid=True), ForeignKey("analytics_requests.id"))
    attempt_number = Column(Integer)
    error_message = Column(Text)
    created_at = Column(DateTime, default=datetime.utcnow)

class AIReport(Base):
    __tablename__ = "ai_reports"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    campaign_id = Column(String, nullable=True)
    client_id = Column(String, nullable=True)
    profile_id = Column(String, nullable=True)
    date = Column(DateTime, default=datetime.utcnow)
    alert = Column(JSON, nullable=True)
    alert_action = Column(String, default="open")
    report = Column(JSON, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)