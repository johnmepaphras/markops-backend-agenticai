# Production Deployment Guide

## Prerequisites

- Docker and Docker Compose installed
- Domain name configured (for production)
- SSL certificates (for HTTPS)
- API keys for integrations

## Quick Start

1. **Clone and Configure**
```bash
cd /home/abhi/Desktop/markops
cp .env.production .env
```

2. **Edit .env file** - Update these critical values:
   - `SECRET_KEY` - Generate with: `openssl rand -hex 32`
   - `DATABASE_URL` - Update password
   - `OPENAI_API_KEY` - Your OpenAI API key
   - `CORS_ORIGINS` - Your frontend domain(s)
   - Integration API keys (SEMrush, Facebook, Google)

3. **Deploy**
```bash
./scripts/deploy.sh
```

## Manual Deployment Steps

If you prefer manual deployment:

```bash
# 1. Build images
docker-compose build

# 2. Start database and Redis
docker-compose up -d postgres redis

# 3. Wait for database
sleep 5

# 4. Run migrations
docker-compose run --rm api alembic upgrade head

# 5. Initialize database
docker-compose run --rm api python scripts/init_db.py

# 6. Start all services
docker-compose up -d

# 7. Check health
curl http://localhost:8000/health
```

## Security Checklist

- [ ] Change `SECRET_KEY` to a secure random string
- [ ] Change admin password immediately after first login
- [ ] Update `DATABASE_URL` with strong password
- [ ] Configure HTTPS with reverse proxy (nginx/Traefik)
- [ ] Set up firewall rules
- [ ] Enable database backups
- [ ] Configure log rotation
- [ ] Set up monitoring and alerting
- [ ] Use secrets management (Vault, AWS Secrets Manager)
- [ ] Enable rate limiting (already configured)
- [ ] Review CORS origins

## Reverse Proxy (nginx)

Example nginx configuration:

```nginx
server {
    listen 80;
    server_name api.yourdomain.com;
    return 301 https://$server_name$request_uri;
}

server {
    listen 443 ssl http2;
    server_name api.yourdomain.com;

    ssl_certificate /etc/ssl/certs/yourdomain.crt;
    ssl_certificate_key /etc/ssl/private/yourdomain.key;

    location / {
        proxy_pass http://localhost:8000;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }
}
```

## Monitoring

### Prometheus Metrics

Metrics are exposed at `/metrics`:
- Request counts
- Response times
- Error rates
- Database connection pool stats

### Celery Monitoring

Access Flower UI at `http://localhost:5555`:
- Task execution status
- Worker health
- Queue lengths

### Logs

View logs:
```bash
# All services
docker-compose logs -f

# Specific service
docker-compose logs -f api
docker-compose logs -f celery-worker
```

## Database Backups

### Automated Backups

Add to crontab:
```bash
0 2 * * * docker exec markops-postgres pg_dump -U markops markops > /backups/markops_$(date +\%Y\%m\%d).sql
```

### Manual Backup

```bash
docker exec markops-postgres pg_dump -U markops markops > backup.sql
```

### Restore

```bash
docker exec -i markops-postgres psql -U markops markops < backup.sql
```

## Scaling

### Horizontal Scaling

1. **API Servers**: Run multiple API containers behind load balancer
2. **Celery Workers**: Scale workers based on queue length
```bash
docker-compose up -d --scale celery-worker=3
```

### Vertical Scaling

Update resource limits in `docker-compose.yml`:
```yaml
services:
  api:
    deploy:
      resources:
        limits:
          cpus: '2'
          memory: 4G
```

## Troubleshooting

### Database Connection Issues

```bash
# Check database logs
docker-compose logs postgres

# Test connection
docker exec markops-postgres psql -U markops -c "SELECT 1"
```

### Celery Tasks Not Running

```bash
# Check worker logs
docker-compose logs celery-worker

# Check Flower UI
open http://localhost:5555
```

### High Memory Usage

```bash
# Check container stats
docker stats

# Restart services
docker-compose restart
```

## Maintenance

### Update Application

```bash
# Pull latest code
git pull

# Rebuild and restart
docker-compose build
docker-compose up -d

# Run migrations
docker-compose run --rm api alembic upgrade head
```

### Database Migrations

```bash
# Create migration
docker-compose run --rm api alembic revision --autogenerate -m "Description"

# Apply migration
docker-compose run --rm api alembic upgrade head

# Rollback
docker-compose run --rm api alembic downgrade -1
```

## Performance Tuning

### Database

- Enable connection pooling (already configured)
- Add indexes for frequently queried columns
- Partition large tables (metrics table already partitioned)

### Redis

- Configure maxmemory policy
- Enable persistence if needed

### Application

- Enable response caching
- Use async operations
- Optimize database queries

## Support

For issues or questions:
- Check logs: `docker-compose logs -f`
- Review health endpoint: `curl http://localhost:8000/health`
- Check metrics: `curl http://localhost:8000/metrics`
