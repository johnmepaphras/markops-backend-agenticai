# Deploying to Coolify

This guide explains how to deploy the MarkOps platform to [Coolify](https://coolify.io/).

## Prerequisite
- A Coolify instance running and accessible.
- A GitHub/GitLab repository with your code.

## Deployment Method: Docker Compose

Coolify supports `docker-compose.yml` natively. This is the recommended way to deploy because it orchestrates the API, Worker, Beat, Flower, Redis, and Postgres services together correctly.

### Steps

1.  **Create a New Service**
    *   Go to your Coolify dashboard.
    *   Click "+ New Resource".
    *   Select **Docker Compose**.
    *   Select your Git Source (GitHub App, GitLab, etc.).
    *   Select the **Repository** and **Branch** (e.g., `main`).

2.  **Configuration**
    *   Coolify will automatically detect the `docker-compose.yml` file in the root of your repository.
    *   It will parse the services: `api`, `celery-worker`, `celery-beat`, `flower`. **Note**: Postgres and Redis are NOT included and must be provisioned separately.

3.  **Environment Variables**
    *   In the "Environment Variables" tab of your service in Coolify, you need to add all the variables from your `.env.production` file.
    *   **CRITICAL**: You must provide the connection strings for your **external** database and Redis instances.
    *   `DATABASE_URL=postgresql://user:password@host:port/dbname`
    *   `REDIS_URL=redis://host:port/0`

4.  **Domains**
    *   In the "Domains" section, map your domains to the exposed ports of the services that need public access.
    *   **API**: Map `api.yourdomain.com` -> Service `api` (Port `3050`).
    *   **Flower** (Optional): Map `flower.yourdomain.com` -> Service `flower` (Port `5555`).

5.  **Build & Deploy**
    *   Click "Deploy".
    *   Coolify will build the images using the `Dockerfile` and `Dockerfile.celery` as specified in your `docker-compose.yml`.

## Post-Deployment

### 1. Run Migrations
After the first deployment, the database will be empty. You need to run migrations.
*   Go to the **Console/Terminal** tab of the `api` service in Coolify.
*   Run: `alembic upgrade head`
*   Run: `python scripts/init_db.py` (to seed initial data).

### 2. Verify Health
*   Check the logs of the `api` service.
    *   Visit `https://api.yourdomain.com/health` to confirm the API is up.

## Troubleshooting

*   **Build Failures**: Check the "Build Logs". Ensure `Dockerfile.celery` permissions are correct if running locall, but Coolify handles builds as root usually so this shouldn't be an issue.
*   **Database Connection**: If the API can't connect to DB, verify the `DATABASE_URL` matches the service name (`postgres`) in `docker-compose.yml`.
