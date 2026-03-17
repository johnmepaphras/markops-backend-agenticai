# MarkOps Backend Code Documentation

## Overview
MarkOps Backend is a comprehensive analytics and reporting platform designed for marketing operations. It integrates with major advertising platforms (Facebook Ads, Google Ads) and SEO tools (Semrush) to aggregate, normalize, and analyze marketing performance data. The system leverages AI agents to provide intelligent insights and automated reporting capabilities.

## Features

### 1. Analytics Engine
*   **Multi-Channel Data Ingestion**:
    *   **Direct API Integrations**: Connects seamlessly with Facebook Ads, Google Ads, and Semrush to fetch real-time campaign data.
    *   **File Uploads**: Supports Excel and CSV uploads for custom data sources or legacy reports.
    *   **Google Sheets Sync**: Automates data retrieval from Google Sheets for flexible reporting.
*   **Unified Metrics Layer**: Normalizes disparate data sources into a consistent schema (`UnifiedMetric`) for cross-channel analysis.
*   **Data Cleaning & Validation**: Automated pipelines to clean, deduplicate, and validate incoming data before storage.
*   **Custom Dashboards**: Dynamic dashboard generation based on user-defined metrics and timeframes.

### 2. AI & Intelligent Agents
*   **Conversational Interface**: Chat-based interaction for querying data and generating reports.
*   **LangGraph Workflow**: Advanced AI workflow orchestration:
    *   **Intent Understanding**: Analyzing user queries to determine intent and extract entities.
    *   **Data Retrieval**: Fetching relevant metrics or reports based on context.
    *   **Calculation & Analysis**: Performing on-the-fly calculations and generating insights.
    *   **Response Generation**: Formulating natural language responses with actionable recommendations.
*   **Automated Insights**: Proactive identification of trends, anomalies, and performance opportunities.

### 3. Reporting & Automation
*   **Scheduled Reports**: Automated generation and delivery of performance reports via email or other channels.
*   **Report Export**: Export capabilities to Excel, PDF, and Google Sheets.
*   **Looker Studio Integration**: Sync data to Looker Studio for advanced visualization.

### 4. Authentication & Security
*   **JWT Authentication**: Secure, token-based authentication for API access.
*   **Role-Based Access Control (RBAC)**: Granular permissions to manage user access to specific features and data.

### 5. Infrastructure & Background Processing
*   **Asynchronous Tasks**: Powered by Celery and Redis for handling long-running operations like data syncing and report generation.
*   **Scalable Architecture**: Dockerized deployment with support for horizontal scaling.
*   **Database**: PostgreSQL with SQLAlchemy ORM for robust data management.

## Workflow

### 1. Data Ingestion Workflow
1.  **Source Connection**: User authenticates and connects a data source (e.g., Facebook Ads) via the UI.
2.  **Task Scheduling**: A background Celery task is triggered (immediately or on schedule).
3.  **Data Fetching**: The integration client (`app/integrations/`) fetches raw data from the external API.
4.  **Normalization**: Raw data is mapped to the `UnifiedMetric` schema.
5.  **Cleaning**: Data passes through `app/analytics/cleaning.py` for validation and deduplication.
6.  **Storage**: Cleaned metrics are stored in the PostgreSQL database.

### 2. AI Interaction Workflow (LangGraph)
1.  **User Query**: A user submits a question (e.g., "How did my campaigns perform last week?").
2.  **Intent Recognition**: The `query_understanding_node` analyzes the text to identify the intent ("campaign_performance") and entities (date range: "last week").
3.  **Data Retrieval**: The `data_retrieval_node` queries the database for relevant metrics based on the identified intent.
4.  **Analysis**: The `analysis_node` processes the retrieved data to identify trends or key insights.
5.  **Response Generation**: The `response_generation_node` constructs a human-readable answer using the analyzed data.

### 3. Reporting Workflow
1.  **Schedule Trigger**: A scheduled job initiates the report generation process.
2.  **Data Aggregation**: The system aggregates metrics for the specified period and channels.
3.  **Format Generation**: Data is formatted into the requested output (Excel, PDF, JSON).
4.  **Delivery**: The report is delivered to the configured destination (Email, Google Drive, Slack).
