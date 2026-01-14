# MarkOps - Quick Start Guide

Get your marketing operations platform running in 5 minutes!

## Prerequisites

- Docker and Docker Compose installed
- OpenAI API key (for AI features)

## Installation

### Step 1: Setup

```bash
cd /home/abhi/Desktop/markops
./scripts/setup.sh
```

This will:
- Create `.env` file with secure `SECRET_KEY`
- Start PostgreSQL and Redis
- Run database migrations
- Create default admin user and roles

### Step 2: Configure API Keys

Edit the `.env` file and add your API keys:

```bash
# Required for AI features
OPENAI_API_KEY=sk-your-openai-api-key-here

# Optional - Add as needed
SEMRUSH_API_KEY=your-semrush-key
FACEBOOK_APP_ID=your-facebook-app-id
FACEBOOK_APP_SECRET=your-facebook-secret
GOOGLE_ADS_CLIENT_ID=your-google-ads-client-id
```

### Step 3: Start the Platform

```bash
make start
```

Or:

```bash
docker-compose up -d
```

## Access the Platform

- **API Documentation**: http://localhost:8000/docs
- **Alternative Docs**: http://localhost:8000/redoc
- **Celery Monitor**: http://localhost:5555
- **Health Check**: http://localhost:8000/health

## Default Login

```
Email: admin@markops.com
Password: admin123
```

⚠️ **Change this password immediately after first login!**

## First Steps

### 1. Login and Get Token

```bash
curl -X POST http://localhost:8000/api/v1/auth/login \
  -H "Content-Type: application/json" \
  -d '{
    "email": "admin@markops.com",
    "password": "admin123"
  }'
```

Save the `access_token` from the response.

### 2. Test AI Chat

```bash
curl -X POST http://localhost:8000/api/v1/ai/chat \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer YOUR_ACCESS_TOKEN" \
  -d '{
    "message": "What marketing metrics can you help me analyze?"
  }'
```

### 3. Create a New User

```bash
curl -X POST http://localhost:8000/api/v1/auth/register \
  -H "Content-Type: application/json" \
  -d '{
    "email": "analyst@example.com",
    "full_name": "Marketing Analyst",
    "password": "securepassword123"
  }'
```

### 4. View Available Roles

```bash
curl -X GET http://localhost:8000/api/v1/auth/roles \
  -H "Authorization: Bearer YOUR_ACCESS_TOKEN"
```

## Using the Interactive API Docs

1. Open http://localhost:8000/docs
2. Click "Authorize" button (top right)
3. Enter: `Bearer YOUR_ACCESS_TOKEN`
4. Click "Authorize"
5. Now you can test all endpoints interactively!

## Running Tests

```bash
# All tests
make test

# With coverage report
make test-cov

# View coverage report
open htmlcov/index.html
```

## Common Commands

```bash
# View logs
make logs

# Restart services
make restart

# Stop services
make stop

# Database backup
make backup-db

# Clean everything
make clean
```

## Monitoring

### Check Service Health

```bash
curl http://localhost:8000/health
```

### View Prometheus Metrics

```bash
curl http://localhost:8000/metrics
```

### Monitor Celery Tasks

Open http://localhost:5555 in your browser to see:
- Active tasks
- Task history
- Worker status
- Queue lengths

## Troubleshooting

### Services won't start

```bash
# Check Docker is running
docker ps

# View logs
docker-compose logs

# Restart services
docker-compose restart
```

### Database connection errors

```bash
# Check PostgreSQL is running
docker-compose ps postgres

# Check PostgreSQL logs
docker-compose logs postgres

# Restart PostgreSQL
docker-compose restart postgres
```

### Can't access API

```bash
# Check API is running
docker-compose ps api

# Check API logs
docker-compose logs api

# Check health endpoint
curl http://localhost:8000/health
```

## Next Steps

1. **Change Admin Password**: Login and update password immediately
2. **Configure Integrations**: Add API keys for SEMrush, Facebook Ads, Google Ads
3. **Create Users**: Add team members with appropriate roles
4. **Test AI Chat**: Try asking questions about marketing metrics
5. **Explore API**: Use the interactive docs at `/docs`
6. **Set Up Monitoring**: Configure alerts and monitoring tools
7. **Schedule Backups**: Set up automated database backups

## Production Deployment

For production deployment, see [DEPLOYMENT.md](DEPLOYMENT.md)

Key steps:
1. Copy `.env.production` to `.env`
2. Update all production values
3. Run `./scripts/deploy.sh`
4. Set up HTTPS with reverse proxy
5. Configure monitoring and backups

## Getting Help

- **Documentation**: Check README.md and DEPLOYMENT.md
- **API Docs**: http://localhost:8000/docs
- **Logs**: `make logs` or `docker-compose logs -f`
- **Health Check**: http://localhost:8000/health

## What's Included

✅ JWT Authentication with RBAC  
✅ SEMrush, Facebook Ads, Google Ads integrations  
✅ Google Sheets integration  
✅ High-performance analytics with Polars  
✅ AI chat with LangGraph  
✅ Background task processing with Celery  
✅ Comprehensive test suite  
✅ Production-ready deployment  

Happy analyzing! 🚀
