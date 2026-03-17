# Production Readiness Guide for B2B Scale

This document outlines the necessary steps and architectural changes to prepare the MarkOps Backend for production use at scale (100s of campaigns, B2B multi-tenancy).

## 1. Scalability & Performance

### 1.1 Parallel Data Synchronization
**Current State**: `sync_all_integrations` runs sequentially or attempts to fire-and-forget tasks without tracking.
**Recommendation**: Use **Celery Groups** or **Chords** to parallelize data fetching for multiple clients/accounts. This ensures that one slow API response doesn't block the entire sync process.

```python
# app/tasks/sync_tasks.py
from celery import group

@celery_app.task
def sync_all_integrations():
    # Fetch active integrations from DB
    integrations = get_active_integrations() 
    
    # Create a group of tasks to run in parallel
    job = group([
        sync_facebook_ads_data.s(account_id=i.account_id) 
        for i in integrations if i.type == 'facebook'
    ])
    result = job.apply_async()
```

### 1.2 Data Chunking & Streaming
**Current State**: Data is loaded entirely into memory using Pandas (`pd.DataFrame(rows)`).
**Risk**: With 100s of campaigns, this will lead to **Out-Of-Memory (OOM)** errors.
**Recommendation**:
1.  **Paginate API Requests**: Fetch data in pages (e.g., 1000 rows at a time).
2.  **Stream Processing**: Process each page independently (clean, normalize, save to DB) instead of accumulating everything in memory.
3.  **Generator Pattern**: Use Python generators to yield rows one by one.

### 1.3 Database Optimization
**Recommendation**:
1.  **Indexing**: Ensure composite indexes exist on `(client_id, campaign_id, date)` for fast filtering and aggregation.
2.  **Partitioning**: If table size exceeds 10GB, use PostgreSQL declarative partitioning by `date` (e.g., monthly partitions) to speed up historical queries.
3.  **Read Replicas**: Configure SQLAlchemy to direct read queries (analytics) to a read replica and write queries (sync) to the primary.

## 2. Reliability & Error Handling

### 2.1 Distributed Rate Limiting
**Current State**: `BaseIntegration` sleeps on 429 errors, blocking the worker.
**Recommendation**: Implement a **Redis-backed Rate Limiter** (e.g., using `celery_limiter` or custom Redis keys).
*   Check rate limit *before* making a request.
*   If limit reached, reschedule the task for later instead of blocking the worker thread.

### 2.2 Smart Retries & Dead Letter Queues
**Recommendation**:
1.  **Exponential Backoff**: Configure Celery retries with exponential backoff for transient network errors.
2.  **Dead Letter Queue (DLQ)**: Configure a separate queue for failed tasks after max retries. Monitor this queue to alert engineering of persistent failures.
3.  **Circuit Breaker**: If an integration fails consistently (e.g., API down), stop sending requests for a cooldown period.

## 3. Security & Multi-tenancy

### 3.1 Strict Tenant Isolation
**Risk**: Data leakage between B2B clients.
**Recommendation**:
1.  **Middleware Enforcement**: Ensure `client_id` is present in the JWT context for every request.
2.  **Row-Level Security (RLS)**: Consider Postgres RLS policies to enforce data isolation at the database level.
3.  **Audit Logs**: Log every access to sensitive campaign data with `user_id`, `client_id`, and `timestamp`.

### 3.2 Secrets Management
**Current State**: Potential for hardcoded keys or reliance on `.env`.
**Recommendation**:
1.  **Vault Integration**: Use HashiCorp Vault or AWS Secrets Manager for storing API tokens.
2.  **Encrypted Storage**: Store client-specific API keys (e.g., Facebook Access Tokens) in the database using **Fernet encryption** (symmetric key).

## 4. Code Quality & Maintainability

### 4.1 Enable & Refactor Sync Tasks
**Current State**: `sync_facebook_ads_data` and `sync_google_ads_data` are commented out or incomplete.
**Action**:
1.  Uncomment and implement these tasks fully.
2.  Remove hardcoded values (e.g., `account_id="123456789"`).
3.  Accept `account_id` and `date_range` as arguments.

### 4.2 Dynamic Configuration
**Current State**: Hardcoded domains/IDs.
**Recommendation**:
1.  Create a `ClientConfiguration` table to store per-client settings (e.g., active integrations, sync frequency, report recipients).
2.  Update tasks to read configuration from the DB at runtime.

### 4.3 Monitoring & Observability
**Recommendation**:
1.  **Structured Logging**: Continue using `structlog` but ensure all logs include `trace_id` and `client_id`.
2.  **APM**: Integrate Sentry or Datadog APM to trace requests across the API -> Celery -> Database.
3.  **Health Checks**: Add deep health checks that verify connectivity to Redis, Postgres, and external APIs.
