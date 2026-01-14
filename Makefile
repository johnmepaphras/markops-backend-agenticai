# Makefile for MarkOps

.PHONY: help setup start stop restart logs test clean deploy

help:
	@echo "MarkOps - Marketing Operations Platform"
	@echo ""
	@echo "Available commands:"
	@echo "  make setup      - Initial setup (create .env, start services, run migrations)"
	@echo "  make start      - Start all services"
	@echo "  make stop       - Stop all services"
	@echo "  make restart    - Restart all services"
	@echo "  make logs       - View logs from all services"
	@echo "  make test       - Run tests"
	@echo "  make test-cov   - Run tests with coverage"
	@echo "  make lint       - Run linters"
	@echo "  make migrate    - Run database migrations"
	@echo "  make shell      - Open Python shell in container"
	@echo "  make clean      - Clean up containers and volumes"
	@echo "  make deploy     - Deploy to production"

setup:
	@echo "🚀 Setting up MarkOps..."
	./scripts/setup.sh

start:
	@echo "▶️  Starting services..."
	docker-compose up -d
	@echo "✅ Services started"
	@echo "API: http://localhost:8000"
	@echo "Docs: http://localhost:8000/docs"
	@echo "Flower: http://localhost:5555"

stop:
	@echo "⏹️  Stopping services..."
	docker-compose down

restart:
	@echo "🔄 Restarting services..."
	docker-compose restart

logs:
	docker-compose logs -f

test:
	@echo "🧪 Running tests..."
	docker-compose run --rm api pytest tests/ -v

test-cov:
	@echo "🧪 Running tests with coverage..."
	docker-compose run --rm api pytest tests/ -v --cov=app --cov-report=html --cov-report=term
	@echo "Coverage report: htmlcov/index.html"

lint:
	@echo "🔍 Running linters..."
	docker-compose run --rm api ruff check app/
	docker-compose run --rm api black --check app/

format:
	@echo "✨ Formatting code..."
	docker-compose run --rm api black app/
	docker-compose run --rm api ruff check --fix app/

migrate:
	@echo "📊 Running database migrations..."
	docker-compose run --rm api alembic upgrade head

migrate-create:
	@echo "📝 Creating new migration..."
	@read -p "Migration message: " msg; \
	docker-compose run --rm api alembic revision --autogenerate -m "$$msg"

shell:
	@echo "🐚 Opening Python shell..."
	docker-compose run --rm api python

db-shell:
	@echo "🗄️  Opening database shell..."
	docker exec -it markops-postgres psql -U markops

clean:
	@echo "🧹 Cleaning up..."
	docker-compose down -v
	rm -rf htmlcov .pytest_cache .coverage
	find . -type d -name __pycache__ -exec rm -rf {} +
	find . -type f -name "*.pyc" -delete

deploy:
	@echo "🚀 Deploying to production..."
	./scripts/deploy.sh

backup-db:
	@echo "💾 Backing up database..."
	docker exec markops-postgres pg_dump -U markops markops > backup_$(shell date +%Y%m%d_%H%M%S).sql
	@echo "✅ Backup created"

restore-db:
	@echo "⚠️  This will restore the database from backup"
	@read -p "Backup file: " file; \
	docker exec -i markops-postgres psql -U markops markops < $$file
	@echo "✅ Database restored"
