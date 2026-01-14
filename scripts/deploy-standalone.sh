#!/bin/bash

# Standalone deployment script for MarkOps (without docker-compose)
# Use this when you have existing PostgreSQL and Redis databases

set -e

echo "🚀 Deploying MarkOps..."

# Configuration
IMAGE_NAME="markops"
IMAGE_TAG="${1:-latest}"
CONTAINER_NAME="markops-api"
CELERY_WORKER_NAME="markops-celery-worker"
CELERY_BEAT_NAME="markops-celery-beat"
PORT="${PORT:-8000}"

# Check if .env file exists
if [ ! -f .env ]; then
    echo "❌ Error: .env file not found"
    echo "Please create .env file with your configuration"
    exit 1
fi

# Load environment variables
export $(cat .env | grep -v '^#' | xargs)

# Check required environment variables
required_vars=("SECRET_KEY" "DATABASE_URL" "REDIS_URL")
for var in "${required_vars[@]}"; do
    if [ -z "${!var}" ]; then
        echo "❌ Error: ${var} not set in .env"
        exit 1
    fi
done

echo "✅ Environment configuration validated"

# Build Docker image
echo "🔨 Building Docker image..."
docker build -t ${IMAGE_NAME}:${IMAGE_TAG} -f Dockerfile .

echo "✅ Docker image built: ${IMAGE_NAME}:${IMAGE_TAG}"

# Stop and remove existing containers
echo "🛑 Stopping existing containers..."
docker stop ${CONTAINER_NAME} 2>/dev/null || true
docker rm ${CONTAINER_NAME} 2>/dev/null || true
docker stop ${CELERY_WORKER_NAME} 2>/dev/null || true
docker rm ${CELERY_WORKER_NAME} 2>/dev/null || true
docker stop ${CELERY_BEAT_NAME} 2>/dev/null || true
docker rm ${CELERY_BEAT_NAME} 2>/dev/null || true

# Run database migrations
echo "📊 Running database migrations..."
docker run --rm \
    --env-file .env \
    --network host \
    ${IMAGE_NAME}:${IMAGE_TAG} \
    alembic upgrade head

# Initialize database (if needed)
echo "🔧 Initializing database..."
docker run --rm \
    --env-file .env \
    --network host \
    ${IMAGE_NAME}:${IMAGE_TAG} \
    python scripts/init_db.py || echo "⚠️  Database already initialized"

# Start API container
echo "🚀 Starting API container..."
docker run -d \
    --name ${CONTAINER_NAME} \
    --env-file .env \
    --network host \
    -p ${PORT}:8000 \
    --restart unless-stopped \
    ${IMAGE_NAME}:${IMAGE_TAG}

# Start Celery worker
echo "⚙️  Starting Celery worker..."
docker run -d \
    --name ${CELERY_WORKER_NAME} \
    --env-file .env \
    --network host \
    --restart unless-stopped \
    ${IMAGE_NAME}:${IMAGE_TAG} \
    celery -A app.tasks.celery_app worker --loglevel=info

# Start Celery beat (scheduler)
echo "⏰ Starting Celery beat..."
docker run -d \
    --name ${CELERY_BEAT_NAME} \
    --env-file .env \
    --network host \
    --restart unless-stopped \
    ${IMAGE_NAME}:${IMAGE_TAG} \
    celery -A app.tasks.celery_app beat --loglevel=info

# Wait for API to be healthy
echo "⏳ Waiting for API to be healthy..."
sleep 5

# Check health
if curl -f http://localhost:${PORT}/health > /dev/null 2>&1; then
    echo "✅ API is healthy"
else
    echo "❌ API health check failed"
    echo "Checking logs..."
    docker logs ${CONTAINER_NAME}
    exit 1
fi

echo ""
echo "✅ Deployment completed successfully!"
echo ""
echo "📝 Service Information:"
echo "  - API: http://localhost:${PORT}"
echo "  - API Docs: http://localhost:${PORT}/docs"
echo "  - Health: http://localhost:${PORT}/health"
echo ""
echo "🔐 Default admin credentials:"
echo "  - Email: admin@markops.com"
echo "  - Password: admin123"
echo "  ⚠️  CHANGE THE PASSWORD IMMEDIATELY!"
echo ""
echo "📊 Container Status:"
docker ps --filter "name=markops"
echo ""
echo "📝 View logs:"
echo "  docker logs -f ${CONTAINER_NAME}"
echo "  docker logs -f ${CELERY_WORKER_NAME}"
echo ""
echo "🛑 To stop:"
echo "  docker stop ${CONTAINER_NAME} ${CELERY_WORKER_NAME} ${CELERY_BEAT_NAME}"
