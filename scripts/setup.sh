#!/bin/bash

# Setup script for MarkOps development environment

set -e

echo "🚀 Setting up MarkOps development environment..."

# Check if Docker is installed
if ! command -v docker &> /dev/null; then
    echo "❌ Docker is not installed. Please install Docker first."
    exit 1
fi

if ! command -v docker-compose &> /dev/null; then
    echo "❌ Docker Compose is not installed. Please install Docker Compose first."
    exit 1
fi

echo "✅ Docker and Docker Compose are installed"

# Create .env file if it doesn't exist
if [ ! -f .env ]; then
    echo "📝 Creating .env file from template..."
    cp .env.example .env
    
    # Generate a random SECRET_KEY
    SECRET_KEY=$(openssl rand -hex 32)
    
    # Update SECRET_KEY in .env (works on both Linux and macOS)
    if [[ "$OSTYPE" == "darwin"* ]]; then
        sed -i '' "s/SECRET_KEY=your-secret-key-change-this-in-production/SECRET_KEY=$SECRET_KEY/" .env
    else
        sed -i "s/SECRET_KEY=your-secret-key-change-this-in-production/SECRET_KEY=$SECRET_KEY/" .env
    fi
    
    echo "✅ .env file created with generated SECRET_KEY"
    echo "⚠️  Please update the API keys in .env before running the application"
else
    echo "✅ .env file already exists"
fi

# Create credentials directory
mkdir -p credentials
echo "✅ Created credentials directory"

# Create alembic versions directory
mkdir -p alembic/versions
echo "✅ Created alembic versions directory"

# Start Docker services
echo "🐳 Starting Docker services (PostgreSQL and Redis)..."
docker-compose up -d postgres redis

# Wait for PostgreSQL to be ready
echo "⏳ Waiting for PostgreSQL to be ready..."
sleep 10

# Check if PostgreSQL is ready
until docker exec markops-postgres pg_isready -U markops > /dev/null 2>&1; do
    echo "Waiting for PostgreSQL..."
    sleep 2
done

echo "✅ PostgreSQL is ready"

# Run database migrations
echo "📊 Running database migrations..."
docker-compose run --rm api alembic upgrade head || {
    echo "⚠️  Migration failed. This is expected on first run."
    echo "Creating initial migration..."
    docker-compose run --rm api alembic revision --autogenerate -m "Initial migration"
    docker-compose run --rm api alembic upgrade head
}

# Initialize database with default data
echo "🔧 Initializing database with default data..."
docker-compose run --rm api python scripts/init_db.py

echo ""
echo "✅ Setup completed successfully!"
echo ""
echo "📝 Next steps:"
echo "1. Update API keys in .env file:"
echo "   - OPENAI_API_KEY (required for AI features)"
echo "   - SEMRUSH_API_KEY (optional)"
echo "   - FACEBOOK_APP_ID, FACEBOOK_APP_SECRET (optional)"
echo "   - GOOGLE_ADS_* credentials (optional)"
echo ""
echo "2. Start the application:"
echo "   docker-compose up -d"
echo ""
echo "3. Access the application:"
echo "   - API: http://localhost:8000"
echo "   - API Docs: http://localhost:8000/docs"
echo "   - Flower (Celery): http://localhost:5555"
echo ""
echo "4. Default admin credentials:"
echo "   - Email: admin@markops.com"
echo "   - Password: admin123"
echo "   ⚠️  CHANGE THIS PASSWORD IMMEDIATELY!"
echo ""
echo "5. Run tests:"
echo "   docker-compose run --rm api pytest tests/ -v"
echo ""
