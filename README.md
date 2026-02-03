# MarkOps - Marketing Operations Platform

A comprehensive FastAPI-based platform for marketing analytics, integrations, and AI-powered insights.

## Features

- **Authentication & Authorization**: JWT-based authentication with role-based access control (RBAC)
- **Third-Party Integrations**: SEMrush, Facebook Ads, Google Ads, Google Sheets, Looker Studio
- **Analytics Engine**: High-performance data processing with Polars/Pandas
- **AI Intelligence**: LangGraph-powered conversational AI for marketing insights
- **Background Tasks**: Celery for scheduled data synchronization and report generation
- **API Documentation**: Auto-generated OpenAPI/Swagger documentation

## Tech Stack

- **Framework**: FastAPI
- **Database**: PostgreSQL with async SQLAlchemy
- **Cache & Queue**: Redis
- **Task Queue**: Celery
- **Analytics**: Polars, Pandas
- **AI**: LangGraph, LangChain, OpenAI
- **Containerization**: Docker, Docker Compose

## Quick Start

### Prerequisites

**Option 1: With Docker Compose (Includes PostgreSQL & Redis)**
- Docker and Docker Compose installed

**Option 2: Standalone (Use Your Existing Databases)**
- Docker installed
- Existing PostgreSQL database
- Existing Redis instance

### Installation

#### Automated Setup (Recommended)

```bash
cd /home/abhi/Desktop/markops
./scripts/setup.sh
```

This script will:
- Create `.env` file with generated `SECRET_KEY`
- Start PostgreSQL and Redis
- Run database migrations
- Initialize database with default roles and admin user

#### Manual Setup

1. Clone the repository:
```bash
git clone <repository-url>
cd markops
```

2. Copy environment file and configure:
```bash
cp .env.example .env
# Generate SECRET_KEY
openssl rand -hex 32
# Edit .env with your API keys and configuration
```

3. Start services with Docker Compose:
```bash
docker-compose up -d postgres redis
```

4. Run database migrations:
```bash
docker-compose run --rm api alembic upgrade head
```

5. Initialize database:
```bash
docker-compose run --rm api python scripts/init_db.py
```

6. Start all services:
```bash
docker-compose up -d
```

The API will be available at `http://localhost:8000`

#### Standalone Deployment (With Existing Databases)

If you already have PostgreSQL and Redis running:

1. **Configure .env file**:
```bash
cp .env.example .env
# Edit .env with your database credentials:
# DATABASE_URL=postgresql+asyncpg://user:pass@host:5432/db
# REDIS_URL=redis://host:6379/0
# Generate SECRET_KEY: openssl rand -hex 32
```

2. **Deploy**:
```bash
./scripts/deploy-standalone.sh
```

This will:
- Build Docker image
- Run database migrations
- Initialize database with default data
- Start API, Celery worker, and Celery beat containers

See [DEPLOY_QUICK.md](DEPLOY_QUICK.md) for detailed standalone deployment guide.

### Running Tests

```bash
# Run all tests
docker-compose run --rm api pytest tests/ -v

# Run with coverage
docker-compose run --rm api pytest tests/ -v --cov=app --cov-report=html

# Run specific test file
docker-compose run --rm api pytest tests/test_auth/test_router.py -v

# Run specific test
docker-compose run --rm api pytest tests/test_auth/test_router.py::test_register_user -v
```

### Default Credentials

After setup, you can login with:
- **Email**: `admin@markops.com`
- **Password**: `admin123`

⚠️ **IMPORTANT**: Change the admin password immediately after first login!

## API Documentation

- Swagger UI: `http://localhost:8000/docs`
- ReDoc: `http://localhost:8000/redoc`
- OpenAPI JSON: `http://localhost:8000/api/v1/openapi.json`

## Project Structure

```
markops/
├── app/
│   ├── auth/              # Authentication & RBAC
│   ├── integrations/      # Third-party API clients
│   ├── analytics/         # Analytics & reporting
│   ├── ai/                # AI chat & LangGraph workflows
│   ├── tasks/             # Celery background tasks
│   ├── config.py          # Configuration management
│   ├── database.py        # Database setup
│   └── main.py            # FastAPI application
├── alembic/               # Database migrations
├── tests/                 # Test suite
├── docker-compose.yml     # Docker services
├── requirements.txt       # Python dependencies
└── README.md
```

## Development

### Running Tests

```bash
pytest tests/ -v --cov=app
```

### Database Migrations

Create a new migration:
```bash
alembic revision --autogenerate -m "Description of changes"
```

Apply migrations:
```bash
alembic upgrade head
```

Rollback migration:
```bash
alembic downgrade -1
```

### Celery Workers

Start Celery worker:
```bash
celery -A app.tasks.celery_app worker --loglevel=info
```

Start Celery beat (scheduler):
```bash
celery -A app.tasks.celery_app beat --loglevel=info
```

Monitor with Flower:
```bash
celery -A app.tasks.celery_app flower
```
Access Flower UI at `http://localhost:5555`

## Configuration

Key environment variables:

- `SECRET_KEY`: JWT secret key
- `DATABASE_URL`: PostgreSQL connection string
- `REDIS_URL`: Redis connection string
- `OPENAI_API_KEY`: OpenAI API key for AI features
- `SEMRUSH_API_KEY`: SEMrush API key
- `FACEBOOK_APP_ID`, `FACEBOOK_APP_SECRET`: Facebook Ads credentials
- `GOOGLE_ADS_*`: Google Ads API credentials

See `.env.example` for complete configuration options.

## API Endpoints

### Authentication
- `POST /api/v1/auth/register` - Register new user
- `POST /api/v1/auth/login` - Login and get JWT tokens
- `GET /api/v1/auth/me` - Get current user info
- `GET /api/v1/auth/users` - List users (admin)
- `POST /api/v1/auth/roles` - Create role (admin)

### AI Chat
- `POST /api/v1/ai/chat` - Send message to AI
- `GET /api/v1/ai/conversations` - List conversations
- `GET /api/v1/ai/conversations/{id}` - Get conversation history

## Deployment

### Docker

Build and run with Docker Compose:
```bash
docker-compose up --build
```

### Production Considerations

- Use environment-specific `.env` files
- Enable HTTPS with reverse proxy (nginx, Traefik)
- Configure proper logging and monitoring
- Set up database backups
- Use secrets management for API keys
- Configure rate limiting
- Enable CORS for frontend domains

## License

[Your License]

## Contributing

[Contributing guidelines]

## Run the Project
uv run uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload

## Alembic Migration Steps
alembic revision --autogenerate -m "create analytics_requests table"
alembic upgrade head

## Virtual Environment
.venv\Scripts\activate

## Run celery
celery -A app.tasks.celery_app.celery_app worker --pool=solo --loglevel=info