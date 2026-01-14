#!/bin/bash

# Production deployment script for MarkOps

set -e

echo "🚀 Starting MarkOps deployment..."

# Check if .env file exists
if [ ! -f .env ]; then
    echo "❌ Error: .env file not found"
    echo "Please copy .env.production to .env and configure it"
    exit 1
fi

# Check for required environment variables
required_vars=("SECRET_KEY" "DATABASE_URL" "OPENAI_API_KEY")
for var in "${required_vars[@]}"; do
    if ! grep -q "^${var}=" .env || grep -q "^${var}=.*CHANGE" .env; then
        echo "❌ Error: ${var} not configured in .env"
        exit 1
    fi
done

echo "✅ Environment configuration validated"

# Build Docker images
echo "🔨 Building Docker images..."
docker-compose build

# Start database and redis
echo "🗄️  Starting database and Redis..."
docker-compose up -d postgres redis

# Wait for database to be ready
echo "⏳ Waiting for database..."
sleep 5

# Run database migrations
echo "📊 Running database migrations..."
docker-compose run --rm api alembic upgrade head

# Initialize database with default data
echo "🔧 Initializing database..."
docker-compose run --rm api python scripts/init_db.py

# Start all services
echo "🚀 Starting all services..."
docker-compose up -d

# Wait for services to be healthy
echo "⏳ Waiting for services to be healthy..."
sleep 10

# Check service health
echo "🏥 Checking service health..."
if curl -f http://localhost:8000/health > /dev/null 2>&1; then
    echo "✅ API is healthy"
else
    echo "❌ API health check failed"
    docker-compose logs api
    exit 1
fi

echo ""
echo "✅ Deployment completed successfully!"
echo ""
echo "📝 Service URLs:"
echo "  - API: http://localhost:8000"
echo "  - API Docs: http://localhost:8000/docs"
echo "  - Flower (Celery): http://localhost:5555"
echo "  - Metrics: http://localhost:8000/metrics"
echo ""
echo "🔐 Default admin credentials:"
echo "  - Email: admin@markops.com"
echo "  - Password: admin123"
echo "  ⚠️  CHANGE THE PASSWORD IMMEDIATELY!"
echo ""
echo "📊 To view logs:"
echo "  docker-compose logs -f api"
echo ""
echo "🛑 To stop services:"
echo "  docker-compose down"
