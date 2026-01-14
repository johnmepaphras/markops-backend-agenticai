# Quick Deployment with Existing Databases

Follow these steps to deploy MarkOps with your existing PostgreSQL and Redis databases.

## Step 1: Configure Environment

Edit `.env` file:

```bash
# Your existing PostgreSQL database
DATABASE_URL=postgresql+asyncpg://your_user:your_password@your_host:5432/your_database

# Your existing Redis instance
REDIS_URL=redis://your_redis_host:6379/0
CELERY_BROKER_URL=redis://your_redis_host:6379/1
CELERY_RESULT_BACKEND=redis://your_redis_host:6379/2

# Generate a secure secret key
SECRET_KEY=$(openssl rand -hex 32)

# Your OpenAI API key
OPENAI_API_KEY=your-openai-api-key
```

## Step 2: Deploy

```bash
./scripts/deploy-standalone.sh
```

## Step 3: Verify

```bash
# Check health
curl http://localhost:8000/health

# View API docs
open http://localhost:8000/docs
```

## Step 4: Login

- Email: `admin@markops.com`
- Password: `admin123`

⚠️ Change password immediately!

## Management Commands

```bash
# View logs
docker logs -f markops-api

# Restart
docker restart markops-api

# Stop
docker stop markops-api markops-celery-worker markops-celery-beat

# Update
git pull
docker build -t markops:latest .
./scripts/deploy-standalone.sh
```

## Troubleshooting

### Can't connect to database

Check your `DATABASE_URL` format:
```
postgresql+asyncpg://user:password@host:port/database
```

### Can't connect to Redis

Check your `REDIS_URL` format:
```
redis://host:port/db_number
```

### Port already in use

Change port in deployment script:
```bash
PORT=8080 ./scripts/deploy-standalone.sh
```

For detailed documentation, see [DEPLOYMENT_STANDALONE.md](DEPLOYMENT_STANDALONE.md)
