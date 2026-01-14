# Standalone Deployment Guide (Without Docker Compose)

This guide is for deploying MarkOps when you already have PostgreSQL and Redis databases running.

## Prerequisites

- Docker installed
- Existing PostgreSQL database
- Existing Redis instance
- Your database credentials

## Configuration

### 1. Update .env File

Edit your `.env` file with your existing database credentials:

```bash
# Database - Update with your PostgreSQL connection
DATABASE_URL=postgresql+asyncpg://your_user:your_password@your_host:5432/your_database

# Redis - Update with your Redis connection
REDIS_URL=redis://your_redis_host:6379/0

# Celery - Use different Redis databases
CELERY_BROKER_URL=redis://your_redis_host:6379/1
CELERY_RESULT_BACKEND=redis://your_redis_host:6379/2

# JWT Secret - Generate with: openssl rand -hex 32
SECRET_KEY=your-generated-secret-key

# OpenAI API Key (required for AI features)
OPENAI_API_KEY=your-openai-api-key

# Other configurations...
```

### 2. Generate SECRET_KEY

```bash
openssl rand -hex 32
```

Copy the output and paste it as your `SECRET_KEY` in `.env`

## Deployment

### Quick Deploy

```bash
./scripts/deploy-standalone.sh
```

This script will:
1. Build the Docker image
2. Run database migrations
3. Initialize database with default data
4. Start API container
5. Start Celery worker
6. Start Celery beat (scheduler)

### Manual Deployment

If you prefer manual control:

#### 1. Build Docker Image

```bash
docker build -t markops:latest .
```

#### 2. Run Database Migrations

```bash
docker run --rm \
    --env-file .env \
    --network host \
    markops:latest \
    alembic upgrade head
```

#### 3. Initialize Database

```bash
docker run --rm \
    --env-file .env \
    --network host \
    markops:latest \
    python scripts/init_db.py
```

#### 4. Start API Container

```bash
docker run -d \
    --name markops-api \
    --env-file .env \
    --network host \
    -p 8000:8000 \
    --restart unless-stopped \
    markops:latest
```

#### 5. Start Celery Worker

```bash
docker run -d \
    --name markops-celery-worker \
    --env-file .env \
    --network host \
    --restart unless-stopped \
    markops:latest \
    celery -A app.tasks.celery_app worker --loglevel=info
```

#### 6. Start Celery Beat (Scheduler)

```bash
docker run -d \
    --name markops-celery-beat \
    --env-file .env \
    --network host \
    --restart unless-stopped \
    markops:latest \
    celery -A app.tasks.celery_app beat --loglevel=info
```

## Verification

### Check API Health

```bash
curl http://localhost:8000/health
```

### View API Documentation

Open in browser: http://localhost:8000/docs

### Check Container Status

```bash
docker ps --filter "name=markops"
```

### View Logs

```bash
# API logs
docker logs -f markops-api

# Celery worker logs
docker logs -f markops-celery-worker

# Celery beat logs
docker logs -f markops-celery-beat
```

## Management

### Stop Services

```bash
docker stop markops-api markops-celery-worker markops-celery-beat
```

### Start Services

```bash
docker start markops-api markops-celery-worker markops-celery-beat
```

### Restart Services

```bash
docker restart markops-api markops-celery-worker markops-celery-beat
```

### Remove Containers

```bash
docker rm -f markops-api markops-celery-worker markops-celery-beat
```

### Update Application

```bash
# Pull latest code
git pull

# Rebuild image
docker build -t markops:latest .

# Stop old containers
docker stop markops-api markops-celery-worker markops-celery-beat
docker rm markops-api markops-celery-worker markops-celery-beat

# Run migrations
docker run --rm --env-file .env --network host markops:latest alembic upgrade head

# Restart services
./scripts/deploy-standalone.sh
```

## Database Migrations

### Create New Migration

```bash
docker run --rm \
    --env-file .env \
    --network host \
    markops:latest \
    alembic revision --autogenerate -m "Description of changes"
```

### Apply Migrations

```bash
docker run --rm \
    --env-file .env \
    --network host \
    markops:latest \
    alembic upgrade head
```

### Rollback Migration

```bash
docker run --rm \
    --env-file .env \
    --network host \
    markops:latest \
    alembic downgrade -1
```

## Troubleshooting

### Database Connection Issues

1. Check your `DATABASE_URL` in `.env`
2. Ensure PostgreSQL is accessible from Docker container
3. Test connection:
```bash
docker run --rm --env-file .env --network host markops:latest \
    python -c "from app.database import engine; import asyncio; asyncio.run(engine.connect())"
```

### Redis Connection Issues

1. Check your `REDIS_URL` in `.env`
2. Ensure Redis is accessible from Docker container
3. Test connection:
```bash
docker run --rm --env-file .env --network host markops:latest \
    python -c "import redis; from app.config import get_settings; r = redis.from_url(str(get_settings().redis_url)); print(r.ping())"
```

### Container Won't Start

```bash
# Check logs
docker logs markops-api

# Check if port is already in use
sudo lsof -i :8000

# Try running interactively
docker run --rm -it --env-file .env --network host markops:latest bash
```

## Production Considerations

### 1. Use Specific Image Tags

```bash
docker build -t markops:v1.0.0 .
```

### 2. Set Up Reverse Proxy (nginx)

```nginx
server {
    listen 80;
    server_name api.yourdomain.com;

    location / {
        proxy_pass http://localhost:8000;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
    }
}
```

### 3. Enable HTTPS

Use Let's Encrypt with certbot:
```bash
sudo certbot --nginx -d api.yourdomain.com
```

### 4. Set Up Monitoring

- Use Prometheus to scrape `/metrics` endpoint
- Set up alerts for health check failures
- Monitor container resource usage

### 5. Database Backups

```bash
# Backup
pg_dump -h your_host -U your_user your_database > backup.sql

# Restore
psql -h your_host -U your_user your_database < backup.sql
```

### 6. Log Management

Configure log rotation for Docker containers:

```json
{
  "log-driver": "json-file",
  "log-opts": {
    "max-size": "10m",
    "max-file": "3"
  }
}
```

## Environment Variables

Key environment variables to configure:

```bash
# Required
DATABASE_URL=postgresql+asyncpg://user:pass@host:5432/db
REDIS_URL=redis://host:6379/0
SECRET_KEY=your-secret-key
OPENAI_API_KEY=your-openai-key

# Optional
DEBUG=False
ENVIRONMENT=production
LOG_LEVEL=INFO
CORS_ORIGINS=https://yourdomain.com
```

## Default Credentials

After deployment:
- **Email**: admin@markops.com
- **Password**: admin123

⚠️ **CHANGE IMMEDIATELY** after first login!

## Support

For issues:
1. Check logs: `docker logs markops-api`
2. Verify health: `curl http://localhost:8000/health`
3. Test database connection
4. Test Redis connection
