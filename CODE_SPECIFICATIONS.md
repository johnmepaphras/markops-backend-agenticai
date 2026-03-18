# MarkOps Backend Code Specifications & Review

## 1. Project Overview
MarkOps is a Marketing Operations Platform designed to provide AI-driven insights and analytics for digital marketing campaigns. The backend is built with FastAPI, PostgreSQL (SQLAlchemy/Alembic), Redis (for caching and task queue), and Celery (for background tasks).

## 2. Architecture & Core Components

### 2.1 Technology Stack
- **Framework**: FastAPI (Asynchronous Python)
- **Database**: PostgreSQL with `asyncpg`
- **ORM**: SQLAlchemy 2.0 (Mapped classes)
- **Migrations**: Alembic
- **Task Queue**: Celery with Redis broker
- **Caching**: `cachetools` (In-memory) and Redis
- **AI/LLM**: Agno (formerly Phidata) with Azure OpenAI
- **Data Processing**: Polars (High-performance) and Pandas
- **Logging**: Structlog (Structured logging)

### 2.2 Directory Structure
- `app/`: Main application package
  - `auth/`: Authentication, Roles, Permissions, Client & Profile management
  - `analytics/`: Core analytics logic, data ingestion, processing, and reporting
  - `ai/`: AI agents, LangGraph workflows, and chat functionality
  - `integrations/`: Third-party API clients (Facebook Ads, Google Ads, SEMrush)
  - `tasks/`: Celery task definitions
  - `utils/`: Shared utilities (Blob storage, configuration)
- `alembic/`: Database migration scripts
- `scripts/`: Maintenance and deployment scripts

## 3. Module Specifications

### 3.1 Authentication & RBAC (`app/auth/`)
- **Multi-tenancy**: Implemented through `Client` and `Profile` models.
- **Models**:
  - `User`: Handles authentication, associated with a `Client`.
  - `Client`: Top-level organization/tenant.
  - `Profile`: Holds specific integration credentials and sync status for a client.
  - `Role` & `Permission`: Fine-grained RBAC.
- **Security**: JWT-based authentication with access and refresh tokens. Password hashing using Bcrypt.

### 3.2 Analytics & Reporting (`app/analytics/`)
- **Models**:
  - `MarketingMetric`: Partitioned table (by date) for raw metric storage.
  - `CampaignAnalytics`: Processed campaign-level data including metrics and graphs.
  - `AnalyticsRequest`: Tracks asynchronous computation requests.
- **Processing**: Uses Polars for high-performance metric aggregation and period-over-period comparisons.
- **Data Sources**: Supports File uploads (Excel), Google Ads, and Facebook Ads.

### 3.3 AI Intelligence (`app/ai/`)
- **Agents**: Uses Agno `Agent` with specialized instructions for performance marketing analysis.
- **Workflow**: Implements a LangGraph-based state machine for complex query processing (Understanding -> Retrieval -> Calculation -> Analysis -> Response).
- **Functionality**:
  - Automated business summaries of campaign performance.
  - Anomaly detection and alert generation based on configured thresholds (e.g., >20% change in ROAS).
  - Conversational interface for querying marketing data.

### 3.4 Integrations (`app/integrations/`)
- **Base Client**: Provides standardized error handling, retries (Tenacity), and rate-limiting logic.
- **Facebook Ads**: Uses the Facebook Business SDK.
- **Google Ads**: Uses the Google Ads Python SDK.
- **SEMrush**: Standard REST API integration.

## 4. Technical Review & Recommendations

### 4.1 Identified Strengths
- **Performance-Oriented**: Use of Polars for data processing and `asyncpg` for database operations.
- **Structured Architecture**: Good separation of concerns between services, routers, and models.
- **Robust Ingestion**: Sophisticated historical backfill logic in `cron_service.py` with error isolation per month/profile.
- **Extensible AI**: The LangGraph approach allows for complex, multi-step reasoning.

### 4.2 Critical Issues & Observations
- **Model Redundancy**: `app/auth/models.py` has a duplicate `client` relationship in the `Profile` model.
- **Mixed Data Libraries**: Uses both Polars and Pandas. While Polars is used for performance, some utility functions still rely on Pandas, leading to unnecessary conversions.
- **Hardcoded Logic**: Some business logic (like alert thresholds) is hardcoded in agent instructions rather than being configurable.
- **In-Memory Caching**: `analytics_cache` uses `TTLCache` (in-memory), which won't share state across multiple worker processes in production. Recommend moving to Redis.
- **Synchronous Blocks**: Some file operations and heavy calculations are run within `asyncio.to_thread`. While this prevents blocking the event loop, it adds overhead compared to fully native async implementations where possible.

### 4.3 Security Considerations
- **Credential Storage**: Integration credentials (API keys, tokens) are stored in the `Profile.credentials` JSON field. Recommend encrypting this data at rest (e.g., using Fernet).
- **Superuser Power**: Superusers bypass all RBAC checks, which is standard but requires strict auditing.

## 5. Deployment & Operations
- **Containerization**: Full Docker support with `docker-compose.yml`.
- **Process Management**: Uses `supervisord` to manage multiple processes (API, Celery workers, Beat).
- **Monitoring**: Integrated Prometheus metrics endpoint (`/metrics`).
- **CI/CD**: `Makefile` provided for common tasks (setup, test, deploy).

---
*End of Document*
