# MarkOps Backend: Best System Design Practices

This document outlines the architectural principles and system design best practices adopted (or recommended) for the MarkOps Backend. It serves as a guide for maintaining high code quality, scalability, and maintainability.

## 1. System Architecture

### 1.1 Modular Monolith
The project follows a **Modular Monolith** architecture. Code is organized by domain (feature) rather than by technical layer.
*   **Structure**: `app/analytics`, `app/ai`, `app/auth`.
*   **Best Practice**:
    *   **Encapsulation**: Each module should expose a public interface (Service/Router) and keep internal implementation details private.
    *   **Low Coupling**: Modules should interact via defined interfaces, not by directly importing internal models/functions of other modules where possible.
    *   **High Cohesion**: Related logic (models, schemas, services) stays together in the same directory.

### 1.2 Dependency Injection (DI)
The project leverages **FastAPI's Dependency Injection** system (`app/dependencies.py`).
*   **Best Practice**:
    *   **Inversion of Control**: Components (routes) ask for dependencies (DB session, current user) rather than creating them.
    *   **Testability**: Dependencies can be easily overridden during testing (e.g., swapping a real DB session with a mock).
    *   **Scope Management**: Dependencies handle lifecycle management (e.g., opening/closing DB connections automatically).

## 2. API Design & Standards

### 2.1 RESTful Principles
*   **Resource Naming**: Use nouns for resources (`/campaigns`, `/reports`) and HTTP methods for actions (`GET`, `POST`, `DELETE`).
*   **Status Codes**: Return appropriate HTTP status codes:
    *   `200 OK`: Success (GET/PUT).
    *   `201 Created`: Resource created (POST).
    *   `204 No Content`: Successful deletion.
    *   `400 Bad Request`: Validation error.
    *   `401/403`: Auth errors.
    *   `404 Not Found`: Resource missing.
    *   `429 Too Many Requests`: Rate limit exceeded.

### 2.2 Schema Validation
*   **Pydantic Models**: Use Pydantic schemas (`schemas.py`) for **all** request bodies and response models.
*   **Strict Typing**: Define strict types (`str`, `int`, `UUID`, `EmailStr`) to enforce data integrity at the edge.
*   **Validation Logic**: Place complex validation logic (e.g., "end_date must be after start_date") within Pydantic validators (`@field_validator`) or service layer, not in the controller/router.

### 2.3 API Versioning
*   **Recommendation**: Prefix all API routes with a version identifier (e.g., `/api/v1/...`).
*   **Evolution**: This allows introducing breaking changes in `/api/v2` without disrupting existing clients.

## 3. Database & Data Modeling

### 3.1 Async ORM (SQLAlchemy)
*   **Async/Await**: Use `AsyncSession` to prevent blocking the event loop during I/O operations.
*   **N+1 Problem**: Use `selectinload` or `joinedload` options to eagerly load related data when needed, preventing the N+1 query problem.
*   **Transactions**: Ensure service methods manage transactions explicitly (commit/rollback) or rely on dependency injection to commit on success.

### 3.2 Migrations (Alembic)
*   **Version Control**: Database schema changes **must** be versioned using Alembic migrations.
*   **Idempotency**: Migrations should be reversible (provide a `downgrade` method) where possible.
*   **No Manual Changes**: Never modify the database schema manually in production; always use a migration script.

## 4. Security & Authentication

### 4.1 Authentication (JWT)
*   **Stateless**: Use short-lived JWT access tokens and long-lived refresh tokens.
*   **Secure Storage**: Clients should store tokens securely (e.g., HttpOnly cookies for web).
*   **Algorithm**: Use strong signing algorithms (HS256 or RS256).

### 4.2 Role-Based Access Control (RBAC)
*   **Granular Permissions**: Define permissions (scopes) rather than just roles. Assign permissions to roles, and check permissions in the API.
*   **Middleware/Dependencies**: Use `get_current_active_user` with scopes to protect routes.

### 4.3 Secrets Management
*   **Environment Variables**: Never hardcode secrets. Load them from `.env` files via `pydantic-settings`.
*   **Encryption**: Encrypt sensitive data at rest (e.g., API keys for third-party integrations) using symmetric encryption (Fernet).

## 5. Asynchronous Processing

### 5.1 Background Tasks (Celery)
*   **Offloading**: Move heavy operations (report generation, data sync, email sending) to background workers.
*   **Idempotency**: Tasks should be designed to be idempotent (safe to retry). If a task runs twice, it shouldn't corrupt data.
*   **Retries**: Configure automatic retries with exponential backoff for tasks that depend on external services (APIs).

### 5.2 Event-Driven Architecture (Recommended)
*   **Decoupling**: Instead of direct service calls (e.g., `UserService` calling `EmailService`), emit events (e.g., `UserRegistered`).
*   **Message Broker**: Use RabbitMQ or Redis as the message broker to distribute events to interested consumers.

## 6. Observability & Quality Assurance

### 6.1 Structured Logging
*   **Format**: Use JSON-structured logs (`structlog`) in production. This allows log aggregation systems (ELK, Datadog) to parse and index log fields (`client_id`, `request_id`, `error`).
*   **Context**: Include context in every log (trace ID, user ID) to trace a request across the system.

### 6.2 Testing Strategy
*   **Unit Tests**: Test individual functions and classes in isolation (mock dependencies). Focus on business logic.
*   **Integration Tests**: Test the interaction between components (API -> DB). Use a test database that is reset between tests.
*   **CI/CD**: Run tests automatically on every Pull Request. Enforce high code coverage.

### 6.3 Code Quality Tools
*   **Linting**: Use `ruff` or `flake8` to enforce style guidelines.
*   **Formatting**: Use `black` or `ruff format` for consistent code formatting.
*   **Type Checking**: Use `mypy` for static type checking to catch type-related errors early.
