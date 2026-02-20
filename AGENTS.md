# MarkOps Backend - Agent Documentation

> Comprehensive documentation for AI agents and developers working with the MarkOps backend service.

## Table of Contents

1. [Project Overview](#project-overview)
2. [Architecture](#architecture)
3. [Tech Stack](#tech-stack)
4. [Project Structure](#project-structure)
5. [API Modules](#api-modules)
   - [Authentication & Authorization](#authentication--authorization)
   - [Analytics](#analytics)
   - [AI Intelligence](#ai-intelligence)
   - [Integrations](#integrations)
   - [Background Tasks](#background-tasks)
6. [Database Models](#database-models)
7. [API Endpoints](#api-endpoints)
8. [Configuration](#configuration)
9. [Development Guide](#development-guide)
10. [Deployment](#deployment)

---

## Project Overview

**MarkOps** (Marketing Operations Platform) is a comprehensive FastAPI-based backend service designed for marketing analytics, third-party integrations, and AI-powered insights. It enables marketing teams to:

- Manage multiple client organizations with role-based access control
- Aggregate marketing data from multiple platforms (Facebook Ads, Google Ads, SEMrush)
- Process and analyze marketing metrics using Polars/Pandas
- Generate AI-powered insights through conversational interfaces
- Schedule automated data synchronization via Celery

---

## Architecture

### High-Level Design

```
┌─────────────────────────────────────────────────────────────────┐
│                        Client Applications                      │
│                    (Web, Mobile, External APIs)                  │
└─────────────────────────────────────────────────────────────────┘
                              │
                              ▼
┌─────────────────────────────────────────────────────────────────┐
│                     FastAPI Application                         │
│  ┌─────────────┐  ┌─────────────┐  ┌─────────────────────────┐│
│  │  Auth API   │  │Analytics API│  │      AI API             ││
│  │  /auth     │  │/analytics   │  │      /ai               ││
│  └─────────────┘  └─────────────┘  └─────────────────────────┘│
│         │                │                      │              │
│  ┌──────┴────────────────┴──────────────────────┴───────────┐ │
│  │                   Middleware Layer                        │ │
│  │    CORS │ Rate Limiting │ Authentication │ Logging       │ │
│  └───────────────────────────────────────────────────────────┘ │
└─────────────────────────────────────────────────────────────────┘
                              │
          ┌───────────────────┼───────────────────┐
          ▼                   ▼                   ▼
┌─────────────────┐  ┌──────────────┐  ┌────────────────┐
│  PostgreSQL     │  │    Redis     │  │  Celery Workers│
│  (Database)     │  │ (Cache/Queue)│  │ (Background)   │
└─────────────────┘  └──────────────┘  └────────────────┘
```

### Data Flow

1. **API Requests** → FastAPI processes incoming HTTP requests
2. **Authentication** → JWT tokens validated, RBAC permissions checked
3. **Business Logic** → Route handlers call service layer
4. **Data Processing** → Analytics engine processes data with Polars/Pandas
5. **Integrations** → External APIs fetched via integration clients
6. **Storage** → Results stored in PostgreSQL
7. **Background Jobs** → Celery handles long-running sync tasks

---

## Tech Stack

| Category | Technology | Version |
|----------|------------|---------|
| **Framework** | FastAPI | ≥0.109.0 |
| **Server** | Uvicorn | ≥0.27.0 |
| **Database** | PostgreSQL | - |
| **ORM** | SQLAlchemy (async) | ≥2.0.25 |
| **Migrations** | Alembic | ≥1.13.1 |
| **Cache/Queue** | Redis | - |
| **Task Queue** | Celery | ≥5.3.4 |
| **Analytics** | Polars, Pandas | ≥0.20.3, ≥2.1.4 |
| **AI** | LangGraph, LangChain | ≥0.0.20, ≥0.1.0 |
| **LLM** | OpenAI GPT-4 | - |
| **Container** | Docker | - |
| **Monitoring** | Prometheus | - |

---

## Project Structure

```
markops-backend/
├── app/                          # Main application package
│   ├── __init__.py
│   ├── main.py                   # FastAPI app entry point
│   ├── config.py                 # Settings management (Pydantic)
│   ├── database.py               # SQLAlchemy async engine
│   ├── dependencies.py           # FastAPI dependency injection
│   ├── logging_config.py         # Structured logging setup
│   │
│   ├── auth/                     # Authentication & Authorization
│   │   ├── __init__.py
│   │   ├── models.py             # User, Role, Permission, Client, Profile models
│   │   ├── router.py              # Auth API endpoints
│   │   ├── schemas.py             # Pydantic request/response schemas
│   │   ├── service.py             # Business logic
│   │   ├── jwt.py                 # JWT token handling
│   │   └── permissions.py         # RBAC decorators & dependencies
│   │
│   ├── analytics/                # Analytics & Reporting
│   │   ├── __init__.py
│   │   ├── models.py              # MarketingMetric, Report, Dashboard models
│   │   ├── router.py              # Analytics API endpoints
│   │   ├── schemas.py              # Request/response schemas
│   │   ├── service.py             # AnalyticsService (core logic)
│   │   ├── cleaning.py            # Data cleaning utilities
│   │   ├── cron_service.py        # Scheduled analytics fetching
│   │   ├── excel_utils.py         # Excel file processing
│   │   ├── metric_registry.py     # Metric definitions
│   │   ├── validators.py         # Data validation
│   │   └── processors/
│   │       ├── __init__.py
│   │       └── metrics.py         # Metrics calculation
│   │
│   ├── ai/                       # AI & Machine Learning
│   │   ├── __init__.py
│   │   ├── models.py              # Conversation, Message models
│   │   ├── router.py              # AI chat endpoints
│   │   └── graph/                 # LangGraph workflows
│   │       ├── __init__.py
│   │       ├── nodes.py           # Graph nodes (query understanding, data retrieval, etc.)
│   │       ├── state.py           # GraphState type definition
│   │       └── workflows.py       # Workflow compilation & query processing
│   │
│   ├── integrations/             # Third-party integrations
│   │   ├── __init__.py
│   │   ├── base.py               # BaseIntegration abstract class
│   │   ├── google_ads/
│   │   │   ├── __init__.py
│   │   │   └── client.py         # Google Ads API client
│   │   ├── facebook_ads/
│   │   │   ├── __init__.py
│   │   │   └── client.py         # Facebook Ads API client
│   │   ├── google_sheets/
│   │   │   ├── __init__.py
│   │   │   └── client.py         # Google Sheets API client
│   │   └── semrush/
│   │       ├── __init__.py
│   │       └── client.py         # SEMrush API client
│   │
│   ├── tasks/                    # Celery background tasks
│   │   ├── __init__.py
│   │   ├── celery_app.py         # Celery configuration
│   │   ├── sync_tasks.py         # Data synchronization tasks
│   │   ├── report_tasks.py       # Report generation tasks
│   │   └── analytics_source.py   # Analytics data sources
│   │
│   ├── middleware/               # Custom middleware
│   │   ├── __init__.py
│   │   └── rate_limit.py         # Rate limiting middleware
│   │
│   └── utils/                    # Utility modules
│       ├── __init__.py
│       ├── blob_storage.py       # Azure Blob storage
│       ├── config.py             # Additional config helpers
│       ├── logging.py            # Logging utilities
│       └── parameters.py         # Parameter handling
│
├── alembic/                      # Database migrations
│   ├── env.py
│   ├── script.py.mako
│   └── versions/                 # Migration files
│
├── tests/                        # Test suite
│   ├── conftest.py
│   ├── test_auth/
│   ├── test_ai/
│   ├── test_analytics/
│   └── analytics/
│
├── scripts/                      # Utility scripts
│   ├── setup.sh
│   ├── deploy.sh
│   ├── deploy-standalone.sh
│   ├── init_db.py
│   ├── verify_analytics.py
│   └── verify_client_mgmt.py
│
├── docker-compose.yml            # Docker Compose configuration
├── Dockerfile                    # API container
├── Dockerfile.celery            # Celery worker container
├── requirements.txt              # Python dependencies
├── pyproject.toml               # Project metadata
├── alembic.ini                  # Alembic configuration
└── README.md                    # User documentation
```

---

## API Modules

### Authentication & Authorization

**Module:** `app.auth`

The authentication system implements JWT-based authentication with Role-Based Access Control (RBAC).

#### Key Components

| Component | File | Description |
|-----------|------|-------------|
| **User Model** | `models.py` | User entity with email, password, roles |
| **Client Model** | `models.py` | Multi-tenant client organization |
| **Role Model** | `models.py` | Roles (admin, user, analyst, viewer, etc.) |
| **Permission Model** | `models.py` | Fine-grained permissions |
| **Profile Model** | `models.py` | Client profiles with access config & credentials |
| **JWT Handler** | `jwt.py` | Token creation/validation |
| **Permissions** | `permissions.py` | FastAPI dependencies for RBAC |
| **Service** | `service.py` | User registration, login, role assignment |

#### Database Schema

```python
# Key relationships
Client (1) ──── (*) User
User (M) ──── (M) Role
Role (M) ──── (M) Permission
Client (1) ──── (M) Profile
Profile (M) ──── (M) User
```

#### Default Roles

- **superadmin**: Full system access across all clients
- **clientadmin**: Full access within a specific client
- **admin**: Administrative access within client
- **analyst**: Analytics access (read/write)
- **user**: Standard user access
- **viewer**: Read-only access

#### Key Functions

```python
# From service.py
AuthService.register_user(db, user_data, client_id)     # Create new user
AuthService.authenticate_user(db, login_data)          # Login & return JWT
AuthService.refresh_access_token(db, refresh_token)    # Refresh JWT
AuthService.assign_roles(db, user_id, role_ids)       # Assign roles to user

# From permissions.py
get_current_user()          # Dependency to get authenticated user
require_role(*roles)       # Dependency to check role membership
CurrentUser                # Type alias for authenticated user
CurrentSuperuser           # Dependency for superuser-only endpoints
```

---

### Analytics

**Module:** `app.analytics`

The analytics engine processes marketing data from multiple sources using Polars and Pandas.

#### Key Components

| Component | File | Description |
|-----------|------|-------------|
| **MarketingMetric** | `models.py` | Time-series marketing metrics |
| **Report** | `models.py` | Saved report configurations |
| **Dashboard** | `models.py` | Dashboard widget configurations |
| **AnalyticsService** | `service.py` | Core analytics processing |
| **Cron Service** | `cron_service.py` | Scheduled data fetching |
| **Excel Utils** | `excel_utils.py` | Excel file processing |
| **Metric Registry** | `metric_registry.py` | Metric definitions |

#### Data Processing Pipeline

```
1. Data Source (File/API)
       │
       ▼
2. Data Cleaning (cleaning.py)
       │
       ▼
3. Column Normalization (excel_utils.py)
       │
       ▼
4. Filtering (service.py)
       │
       ▼
5. Metrics Calculation (processors/metrics.py)
       │
       ▼
6. Graph Generation (service.py)
       │
       ▼
7. Storage (PostgreSQL)
```

#### Key Functions

```python
# From service.py
AnalyticsService.get_dashboard(client_id, source_type, dates)    # Dashboard metrics
AnalyticsService.get_campaign_list(client_id)                  # Campaign performance
AnalyticsService.get_platform_performance(dates)                # Platform aggregation
AnalyticsService.upload_excel_report(file, client_id)           # File upload
AnalyticsService.apply_filters(df, filters)                     # Apply data filters
AnalyticsService.compute_metrics(df, metrics)                  # Calculate metrics
AnalyticsService.generate_graphs(df, metrics)                   # Generate charts
```

---

### AI Intelligence

**Module:** `app.ai`

AI-powered conversational interface using LangGraph for marketing insights.

#### Key Components

| Component | File | Description |
|-----------|------|-------------|
| **Conversation** | `models.py` | Chat conversation entity |
| **Message** | `models.py` | Individual messages |
| **Graph Nodes** | `graph/nodes.py` | Query understanding, data retrieval, analysis |
| **Graph State** | `graph/state.py` | State definition for LangGraph |
| **Workflows** | `graph/workflows.py` | Workflow compilation |

#### LangGraph Workflow

```
User Query
    │
    ▼
┌─────────────────┐
│  Understand     │  → Extract intent & entities
│  Query Node     │
└─────────────────┘
    │
    ▼
┌─────────────────┐
│  Retrieve       │  → Fetch relevant data
│  Data Node      │
└─────────────────┘
    │
    ▼
┌─────────────────┐
│  Calculate      │  → Compute metrics
│  Metrics Node  │
└─────────────────┘
    │
    ▼
┌─────────────────┐
│  Analyze       │  → Generate insights
│  Node          │
└─────────────────┘
    │
    ▼
┌─────────────────┐
│  Generate       │  → Create response
│  Response Node │
└─────────────────┘
    │
    ▼
   Response
```

#### Key Functions

```python
# From workflows.py
process_query(query, context)    # Main entry point for AI chat
create_workflow()                 # Creates LangGraph StateGraph

# From nodes.py (example nodes)
query_understanding_node(state)    # Extract intent from query
data_retrieval_node(state)        # Fetch relevant data
calculation_node(state)           # Perform calculations
analysis_node(state)              # Generate insights
response_generation_node(state)   # Create natural language response
```

---

### Integrations

**Module:** `app.integrations`

Third-party marketing platform integrations with common base class.

#### Base Integration

All integrations inherit from `BaseIntegration` which provides:

- HTTP client management
- Retry logic with exponential backoff
- Rate limiting handling
- Error handling

```python
# From base.py
class BaseIntegration(ABC):
    async def authenticate(self) -> bool       # Authenticate with API
    async def fetch_data(**kwargs) -> dict     # Fetch data from API
    async def sync(**kwargs) -> None           # Sync data to database
    
    # Internal methods
    async def _make_request(...)              # HTTP request with retry
    async def connect()                        # Initialize HTTP client
    async def disconnect()                     # Close HTTP client
```

#### Integration Clients

| Integration | File | Features |
|-------------|------|----------|
| **Google Ads** | `google_ads/client.py` | Campaigns, Ad Groups, Keywords, Performance Metrics |
| **Facebook Ads** | `facebook_ads/client.py` | Ad Accounts, Campaigns, Ad Sets, Insights |
| **Google Sheets** | `google_sheets/client.py` | Read/Write spreadsheets |
| **SEMrush** | `semrush/client.py` | SEO data, keywords, rankings |

#### Google Ads API Methods

```python
GoogleAdsClient:
    await authenticate()                           # Initialize client
    await get_campaigns()                         # List all campaigns
    await get_ad_groups()                         # List ad groups
    await get_keywords()                          # List keywords
    await get_performance_metrics(date_from, date_to)  # Performance data
    await sync(date_from, date_to)                # Full sync to database
```

#### Facebook Ads API Methods

```python
FacebookAdsClient:
    await authenticate()                  # Initialize with access token
    await get_ad_accounts()               # Get ad accounts
    await get_campaigns(account_id)      # Get campaigns
    await get_insights(account_id, date_range)  # Get insights
    await sync(account_id, date_from, date_to)  # Full sync
```

---

### Background Tasks

**Module:** `app.tasks`

Celery-based background task processing for long-running operations.

#### Celery Configuration

```python
# From celery_app.py
celery_app.conf.beat_schedule = {
    "sync-semrush-daily": {
        "task": "app.tasks.sync_tasks.sync_semrush_data",
        "schedule": crontab(hour=2, minute=0),
    },
    "sync-facebook-ads": {
        "task": "app.tasks.sync_tasks.sync_facebook_ads_data",
        "schedule": crontab(minute=0, hour="*/6"),
    },
    "sync-google-ads": {
        "task": "app.tasks.sync_tasks.sync_google_ads_data",
        "schedule": crontab(minute=0, hour="*/6"),
    },
}
```

#### Task Types

| Task | File | Description |
|------|------|-------------|
| **sync_semrush_data** | `sync_tasks.py` | Sync SEMrush SEO data |
| **sync_facebook_ads_data** | `sync_tasks.py` | Sync Facebook Ads data |
| **sync_google_ads_data** | `sync_tasks.py` | Sync Google Ads data |
| **sync_google_sheets_data** | `sync_tasks.py` | Sync Google Sheets data |
| **sync_all_integrations** | `sync_tasks.py` | Sync all integrations |
| **run_analytics_task** | `sync_tasks.py` | Process analytics request |
| **generate_report** | `report_tasks.py` | Generate reports |

#### Scheduled Analytics

APScheduler is also used within FastAPI for in-process scheduled tasks:

```python
# From main.py
scheduler.add_job(
    fetch_google_analytics_data,
    CronTrigger(hour=0, minute=0, timezone="Asia/Kolkata"),  # Midnight
    id="ga_midnight_job",
)
scheduler.add_job(
    fetch_facebook_analytics_data,
    CronTrigger(hour=2, minute=0, timezone="Asia/Kolkata"),  # 2 AM
    id="fa_midnight_job",
)
```

---

## Database Models

### Core Models

#### User (`app.auth.models.User`)

```python
class User(Base):
    __tablename__ = "users"
    
    id: UUID                      # Primary key
    email: str                    # Unique email
    hashed_password: str          # Bcrypt hashed
    full_name: str                # Display name
    is_active: bool               # Account status
    is_superuser: bool            # Superuser flag
    profile_file: JSON            # Profile image data
    client_id: UUID               # Foreign key to Client
    roles: list[Role]             # Many-to-many relationship
    profiles: list[Profile]       # Many-to-many relationship
```

#### Client (`app.auth.models.Client`)

```python
class Client(Base):
    __tablename__ = "clients"
    
    id: UUID              # Primary key
    name: str             # Client name
    slug: str             # URL-friendly identifier (unique)
    is_active: bool       # Client status
    users: list[User]     # Related users
    profiles: list[Profile]  # Related profiles
```

#### Profile (`app.auth.models.Profile`)

```python
class Profile(Base):
    __tablename__ = "profiles"
    
    id: UUID              # Primary key
    name: str             # Profile name
    access_config: JSON   # Permissions/scopes/feature flags
    credentials: JSON    # Platform credentials (encrypted)
    is_active: bool       # Profile status
    client_id: UUID      # Foreign key to Client
    users: list[User]    # Assigned users
```

#### MarketingMetric (`app.analytics.models.MarketingMetric`)

```python
class MarketingMetric(Base):
    __tablename__ = "marketing_metrics"
    __table_args__ = {"postgresql_partition_by": "RANGE (date)"}
    
    id: UUID              # Primary key
    source: str           # facebook_ads, google_ads, etc.
    metric_type: str      # impressions, clicks, etc.
    value: float          # Metric value
    dimensions: JSONB     # campaign_id, ad_id, etc.
    date: date            # Partition key
```

#### AnalyticsRequest (`app.analytics.models.AnalyticsRequest`)

```python
class AnalyticsRequest(Base):
    __tablename__ = "analytics_requests"
    
    id: UUID              # Primary key
    source_type: str      # file, google_analytics, facebook_ads
    source_id: int       # Reference to source
    account_id: str      # GA/FB account ID
    metrics: list[str]    # Requested metrics
    filters: JSON        # Filter parameters
    status: str          # PENDING, RUNNING, COMPLETED, FAILED
    error_message: str   # Error details if failed
    created_at: datetime
    completed_at: datetime
```

#### Conversation (`app.ai.models.Conversation`)

```python
class Conversation(Base):
    __tablename__ = "conversations"
    
    id: UUID              # Primary key
    user_id: UUID         # Foreign key to User
    title: str            # Conversation title
    messages: list[Message]  # Related messages
    created_at: datetime
    updated_at: datetime
```

---

## API Endpoints

### Authentication API (`/api/v1/auth`)

| Method | Endpoint | Description | Auth Required |
|--------|----------|-------------|---------------|
| POST | `/register` | Register new client & admin | Superadmin |
| POST | `/login` | Login & get JWT tokens | Public |
| POST | `/refresh` | Refresh access token | JWT |
| GET | `/me` | Get current user info | JWT |
| PUT | `/me` | Update current user | JWT |
| POST | `/clients` | Create new client | Superadmin |
| GET | `/clients` | List all clients | Superadmin |
| GET | `/clients/{id}` | Get client details | Superadmin |
| PUT | `/clients/{id}` | Update client | Superadmin |
| DELETE | `/clients/{id}` | Delete client | Superadmin |
| GET | `/users` | List users | ClientAdmin/Superadmin |
| POST | `/users` | Create user | ClientAdmin/Superadmin |
| GET | `/users/{id}` | Get user | ClientAdmin/Superadmin |
| PUT | `/users/{id}` | Update user | ClientAdmin/Superadmin |
| DELETE | `/users/{id}` | Delete user | ClientAdmin/Superadmin |
| POST | `/users/{id}/roles` | Assign roles to user | ClientAdmin/Superadmin |
| GET | `/roles` | List all roles | JWT |
| POST | `/roles` | Create role | Superadmin |
| GET | `/permissions` | List all permissions | JWT |
| POST | `/permissions` | Create permission | ClientAdmin/Superadmin |
| POST | `/users/{id}/profile-image` | Upload profile image | JWT |
| GET | `/users/{id}/profile` | Get user profile | JWT |
| POST | `/profile` | Create client profile | ClientAdmin/Superadmin |
| GET | `/profiles` | List client profiles | ClientAdmin/Superadmin |

### Analytics API (`/api/v1/analytics`)

| Method | Endpoint | Description | Auth Required |
|--------|----------|-------------|---------------|
| GET | `/dashboard` | Get dashboard metrics | JWT |
| GET | `/trend` | Get trend data | Analyst |
| GET | `/campaigns` | List campaign performance | JWT |
| GET | `/campaign/{id}/{start}/{end}` | Get campaign details | JWT |
| GET | `/platforms` | Get platform performance | Analyst |
| GET | `/filters` | Get available filters | JWT |
| POST | `/upload` | Upload Excel report | Analyst+ |
| GET | `/reports` | List uploaded reports | JWT |
| GET | `/reports/{id}` | Get report data | JWT |
| DELETE | `/reports/{id}` | Delete report | ClientAdmin+ |
| POST | `/compute` | Compute analytics | Analyst+ |
| GET | `/data/{request_id}` | Get analytics result | JWT |

### AI API (`/api/v1/ai`)

| Method | Endpoint | Description | Auth Required |
|--------|----------|-------------|---------------|
| POST | `/chat` | Send message to AI | JWT |
| GET | `/conversations` | List conversations | JWT |
| GET | `/conversations/{id}` | Get conversation details | JWT |
| DELETE | `/conversations/{id}` | Delete conversation | JWT |

---

## Configuration

### Environment Variables

| Variable | Description | Default |
|----------|-------------|---------|
| **APP_NAME** | Application name | `MarkOps` |
| **APP_VERSION** | Application version | `0.1.0` |
| **DEBUG** | Debug mode | `False` |
| **ENVIRONMENT** | Environment | `dev` |
| **HOST** | Server host | `0.0.0.0` |
| **PORT** | Server port | `8000` |
| **DATABASE_URL** | PostgreSQL connection | `postgresql+asyncpg://...` |
| **REDIS_URL** | Redis connection | `redis://localhost:6379/0` |
| **SECRET_KEY** | JWT secret key | *(required)* |
| **ALGORITHM** | JWT algorithm | `HS256` |
| **ACCESS_TOKEN_EXPIRE_MINUTES** | Token expiry | `15` |
| **REFRESH_TOKEN_EXPIRE_DAYS** | Refresh token expiry | `7` |
| **CORS_ORIGINS** | Allowed origins | *(comma-separated)* |
| **RATE_LIMIT_PER_MINUTE** | Rate limit | `60` |

### Integration API Keys

| Variable | Description |
|----------|-------------|
| **SEMRUSH_API_KEY** | SEMrush API key |
| **FACEBOOK_APP_ID** | Facebook App ID |
| **FACEBOOK_APP_SECRET** | Facebook App Secret |
| **FACEBOOK_ACCESS_TOKEN** | Facebook Access Token |
| **GOOGLE_ADS_CLIENT_ID** | Google Ads Client ID |
| **GOOGLE_ADS_CLIENT_SECRET** | Google Ads Client Secret |
| **GOOGLE_ADS_DEVELOPER_TOKEN** | Google Ads Developer Token |
| **GOOGLE_ADS_REFRESH_TOKEN** | Google Ads Refresh Token |
| **GOOGLE_ADS_CUSTOMER_ID** | Google Ads Customer ID |
| **OPENAI_API_KEY** | OpenAI API key |
| **ANTHROPIC_API_KEY** | Anthropic API key |

### LLM Configuration

| Variable | Description | Default |
|----------|-------------|---------|
| **LLM_PROVIDER** | Provider (openai/anthropic/ollama) | `openai` |
| **OPENAI_MODEL** | OpenAI model | `gpt-4-turbo-preview` |
| **ANTHROPIC_MODEL** | Anthropic model | `claude-3-opus-20240229` |
| **OLLAMA_BASE_URL** | Ollama server URL | `http://localhost:11434` |
| **OLLAMA_MODEL** | Ollama model | `llama2` |

---

## Development Guide

### Running Locally

```bash
# Start PostgreSQL and Redis
docker-compose up -d postgres redis

# Install dependencies
pip install -r requirements.txt

# Run database migrations
alembic upgrade head

# Initialize database
python scripts/init_db.py

# Start the API server
uv run uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload

# Start Celery worker (separate terminal)
celery -A app.tasks.celery_app.celery_app worker --pool=solo --loglevel=info
```

### Running Tests

```bash
# Run all tests
pytest tests/ -v

# Run with coverage
pytest tests/ -v --cov=app --cov-report=html

# Run specific test file
pytest tests/test_auth/test_router.py -v
```

### Database Migrations

```bash
# Create new migration
alembic revision --autogenerate -m "Description of changes"

# Apply migrations
alembic upgrade head

# Rollback one migration
alembic downgrade -1
```

### Code Style

The project uses:
- **Black** for code formatting
- **Ruff** for linting
- **MyPy** for type checking

```bash
# Format code
black app/ tests/

# Lint
ruff check app/ tests/

# Type check
mypy app/
```

---

## Deployment

### Docker Compose

```bash
# Start all services
docker-compose up -d

# View logs
docker-compose logs -f api
```

### Standalone Deployment

For environments with existing PostgreSQL and Redis:

```bash
# Configure .env
cp .env.example .env
# Edit .env with database credentials

# Deploy
./scripts/deploy-standalone.sh
```

### Production Considerations

1. **Security**
   - Use strong `SECRET_KEY` in production
   - Enable HTTPS with reverse proxy (nginx/Traefik)
   - Configure proper CORS origins
   - Use secrets management for API keys

2. **Performance**
   - Adjust database pool size (`DATABASE_POOL_SIZE`)
   - Configure Redis caching
   - Enable rate limiting in production

3. **Monitoring**
   - Prometheus metrics at `/metrics`
   - Health check at `/health`
   - Structured JSON logging

4. **Backups**
   - Set up automated PostgreSQL backups
   - Configure Redis persistence

---

## API Documentation

Once running, access:

- **Swagger UI**: `http://localhost:8000/docs`
- **ReDoc**: `http://localhost:8000/redoc`
- **OpenAPI JSON**: `http://localhost:8000/api/v1/openapi.json`

---

## Default Credentials

After initial setup:
- **Email**: `admin@markops.com`
- **Password**: `admin123`

⚠️ **Change the admin password immediately in production!**

---

## Key Patterns

### Service Layer Pattern

Business logic is encapsulated in service classes:

```python
class AnalyticsService:
    def __init__(self, session: AsyncSession):
        self.session = session
    
    async def get_dashboard(self, client_id: str, ...):
        # Business logic here
        pass
```

### Dependency Injection

FastAPI dependencies for database and auth:

```python
async def get_analytics_service(
    session: Annotated[AsyncSession, Depends(get_db)]
) -> AnalyticsService:
    return AnalyticsService(session=session)
```

### Async Context Managers

Integration clients use async context managers:

```python
async with GoogleAdsClient() as client:
    await client.authenticate()
    campaigns = await client.get_campaigns()
```

---

*Last Updated: February 2026*
*Version: 0.1.0*
