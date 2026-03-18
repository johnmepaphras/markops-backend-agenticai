# markops-backend API Documentation
Detailed documentation for Auth, Analytics, AI, and Core endpoints.

## 1. How to Get Historical Data of a Newly Created Profile
Historical data for newly created profiles is handled automatically via a scheduled background cron job (APScheduler) rather than a manual API endpoint. Here's how it works:
- **Scheduler**: The system runs a cron job (`fetch_google_analytics_data_history` in `app/analytics/cron_service.py`) which triggers every Sunday at midnight (or through similar cron jobs for Facebook).
- **Detection**: During its execution, the job scans for active clients and profiles. It checks if the profile has connected and verified credentials (e.g., `is_google_verified` or `is_facebook_verified`).
- **Initial Backfill**: It checks the `profile.initial_backfill_completed` flag. If this is `False` (which is the case for newly created profiles), it initiates a historical backfill.
- **Data Range**: It fetches data from either the `campaign_start_date` (if specified) or defaults to **2 years ago**.
- **Chunking**: To avoid API rate limits, it chunks the data retrieval month-by-month and computes metrics like CTR, CPC, CPM, and Conversion Rate.
- **Completion**: Once the backfill catches up to the current date, it sets `profile.initial_backfill_completed = True` and updates `profile.last_synced_at`. Subsequent syncs will only fetch incremental (daily) data.

*If you need this triggered immediately rather than waiting for the cron job, you will need to manually invoke the cron service function programmatically.*

## 2. API Endpoints
### GET /health
**Tags:** Health
**Summary:** Health Check
**Description:** Health check endpoint for monitoring.

Returns:
    JSON response with health status

---

### GET /
**Tags:** Root
**Summary:** Root
**Description:** Root endpoint with API information.

Returns:
    API information

---

### POST /api/v1/auth/register
**Tags:** Authentication
**Summary:** Create Client User
**Description:** Create a new client (Superadmin only).

**Request Body (application/json):** `RegisterUser`

---

### POST /api/v1/auth/login
**Tags:** Authentication
**Summary:** Login
**Description:** Login and get JWT tokens.

Args:
    login_data: Login credentials
    db: Database session
    
Returns:
    JWT access and refresh tokens

**Request Body (application/json):** `LoginRequest`

---

### POST /api/v1/auth/refresh
**Tags:** Authentication
**Summary:** Refresh Token
**Description:** Refresh access token using refresh token.

Args:
    refresh_data: Refresh token data
    db: Database session
    
Returns:
    New JWT tokens

**Request Body (application/json):** `RefreshTokenRequest`

---

### GET /api/v1/auth/me
**Tags:** Authentication
**Summary:** Get Current User Info
**Description:** Get current user information.

Args:
    current_user: Current authenticated user
    
Returns:
    Current user data

---

### PUT /api/v1/auth/me
**Tags:** Authentication
**Summary:** Update Current User Info
**Description:** Update current user information.

Args:
    user_data: Update data
    current_user: Current authenticated user
    db: Database session
    
Returns:
    Updated user data

**Request Body (application/json):** `UserUpdate`

---

### POST /api/v1/auth/clients
**Tags:** Authentication
**Summary:** Create Client
**Description:** Create a new client (Superadmin only).

**Request Body (application/json):** `ClientCreate`

---

### GET /api/v1/auth/clients
**Tags:** Authentication
**Summary:** List Clients
**Description:** List all clients (Superadmin only).

**Parameters:**
| Name | In | Required | Type | Description |
|---|---|---|---|---|
| `skip` | query | False | integer |  |
| `limit` | query | False | integer |  |

---

### GET /api/v1/auth/clients/{client_id}
**Tags:** Authentication
**Summary:** Get Client
**Description:** Get client by ID (Superadmin only).

**Parameters:**
| Name | In | Required | Type | Description |
|---|---|---|---|---|
| `client_id` | path | True | string |  |

---

### PUT /api/v1/auth/clients/{client_id}
**Tags:** Authentication
**Summary:** Update Client
**Description:** Update client (Superadmin only).

**Parameters:**
| Name | In | Required | Type | Description |
|---|---|---|---|---|
| `client_id` | path | True | string |  |

**Request Body (application/json):** `ClientUpdate`

---

### DELETE /api/v1/auth/clients/{client_id}
**Tags:** Authentication
**Summary:** Delete Client
**Description:** Delete client (Superadmin only).

**Parameters:**
| Name | In | Required | Type | Description |
|---|---|---|---|---|
| `client_id` | path | True | string |  |

---

### GET /api/v1/auth/users
**Tags:** Authentication
**Summary:** List Users
**Description:** List users.
Superadmin: lists all users.
ClientAdmin: lists users in their client only.

**Parameters:**
| Name | In | Required | Type | Description |
|---|---|---|---|---|
| `skip` | query | False | integer |  |
| `limit` | query | False | integer |  |

---

### POST /api/v1/auth/users
**Tags:** Authentication
**Summary:** Create User
**Description:** Create a new user.
Superadmin: Can create user for any client.
ClientAdmin: Can create user only for their client.

**Request Body (application/json):** `UserCreate`

---

### GET /api/v1/auth/users/{user_id}
**Tags:** Authentication
**Summary:** Get User
**Description:** Get user by ID.
Superadmin: Can access any user.
ClientAdmin: Can access users in their client.

**Parameters:**
| Name | In | Required | Type | Description |
|---|---|---|---|---|
| `user_id` | path | True | string |  |

---

### PUT /api/v1/auth/users/{user_id}
**Tags:** Authentication
**Summary:** Update User
**Description:** Update user.

**Parameters:**
| Name | In | Required | Type | Description |
|---|---|---|---|---|
| `user_id` | path | True | string |  |

**Request Body (application/json):** `UserUpdate`

---

### DELETE /api/v1/auth/users/{user_id}
**Tags:** Authentication
**Summary:** Delete User
**Description:** Delete user.

**Parameters:**
| Name | In | Required | Type | Description |
|---|---|---|---|---|
| `user_id` | path | True | string |  |

---

### POST /api/v1/auth/users/{user_id}/roles
**Tags:** Authentication
**Summary:** Assign User Roles
**Description:** Assign roles to a user.

**Parameters:**
| Name | In | Required | Type | Description |
|---|---|---|---|---|
| `user_id` | path | True | string |  |

**Request Body (application/json):** `AssignRolesRequest`

---

### GET /api/v1/auth/roles
**Tags:** Authentication
**Summary:** List Roles
**Description:** List all roles.

Args:
    current_user: Current authenticated user
    db: Database session
    
Returns:
    List of roles

---

### POST /api/v1/auth/roles
**Tags:** Authentication
**Summary:** Create Role
**Description:** Create a new role (admin only).

Args:
    role_data: Role creation data
    current_user: Current superuser
    db: Database session
    
Returns:
    Created role

**Request Body (application/json):** `RoleCreate`

---

### GET /api/v1/auth/roles/{role_id}
**Tags:** Authentication
**Summary:** Get Role
**Description:** Get role by ID.

Args:
    role_id: Role ID
    current_user: Current authenticated user
    db: Database session
    
Returns:
    Role data

**Parameters:**
| Name | In | Required | Type | Description |
|---|---|---|---|---|
| `role_id` | path | True | string |  |

---

### PUT /api/v1/auth/roles/{role_id}
**Tags:** Authentication
**Summary:** Update Role
**Description:** Update role (admin only).

Args:
    role_id: Role ID
    role_data: Update data
    current_user: Current superuser
    db: Database session
    
Returns:
    Updated role

**Parameters:**
| Name | In | Required | Type | Description |
|---|---|---|---|---|
| `role_id` | path | True | string |  |

**Request Body (application/json):** `RoleUpdate`

---

### DELETE /api/v1/auth/roles/{role_id}
**Tags:** Authentication
**Summary:** Delete Role
**Description:** Delete role (admin only).

Args:
    role_id: Role ID
    current_user: Current superuser
    db: Database session

**Parameters:**
| Name | In | Required | Type | Description |
|---|---|---|---|---|
| `role_id` | path | True | string |  |

---

### GET /api/v1/auth/permissions
**Tags:** Authentication
**Summary:** List Permissions
**Description:** List all permissions.

Args:
    current_user: Current authenticated user
    db: Database session
    
Returns:
    List of permissions

---

### POST /api/v1/auth/permissions
**Tags:** Authentication
**Summary:** Create Permission
**Description:** Create a new permission (admin only).

Args:
    permission_data: Permission creation data
    current_user: Current superuser
    db: Database session
    
Returns:
    Created permission

**Request Body (application/json):** `PermissionCreate`

---

### POST /api/v1/auth/users/{user_id}/profile-image
**Tags:** Authentication
**Summary:** Upload User Profile Image

**Parameters:**
| Name | In | Required | Type | Description |
|---|---|---|---|---|
| `user_id` | path | True | string |  |

**Request Body (multipart/form-data):** `Body_upload_user_profile_image_api_v1_auth_users__user_id__profile_image_post`

---

### GET /api/v1/auth/users/{user_id}/profile
**Tags:** Authentication
**Summary:** Get User Profile

**Parameters:**
| Name | In | Required | Type | Description |
|---|---|---|---|---|
| `user_id` | path | True | string |  |

---

### POST /api/v1/auth/profile
**Tags:** Authentication
**Summary:** Create Client Profile

**Request Body (application/json):** `ProfileCreate`

---

### GET /api/v1/auth/profiles
**Tags:** Authentication
**Summary:** Get Profiles

---

### POST /api/v1/auth/users/{user_id}/assign-profile/{profile_id}
**Tags:** Authentication
**Summary:** Assign Profile To User

**Parameters:**
| Name | In | Required | Type | Description |
|---|---|---|---|---|
| `user_id` | path | True | string |  |
| `profile_id` | path | True | string |  |

---

### GET /api/v1/auth/users/{user_id}/profiles
**Tags:** Authentication
**Summary:** Get User Profiles

**Parameters:**
| Name | In | Required | Type | Description |
|---|---|---|---|---|
| `user_id` | path | True | string |  |

---

### PUT /api/v1/auth/profiles/{profile_id}
**Tags:** Authentication
**Summary:** Update Client Profile

**Parameters:**
| Name | In | Required | Type | Description |
|---|---|---|---|---|
| `profile_id` | path | True | string |  |

**Request Body (application/json):** `ProfileUpdate`

---

### GET /api/v1/auth/profiles/{profile_id}
**Tags:** Authentication
**Summary:** Get Client Profile

**Parameters:**
| Name | In | Required | Type | Description |
|---|---|---|---|---|
| `profile_id` | path | True | string |  |

---

### DELETE /api/v1/auth/profiles/{profile_id}
**Tags:** Authentication
**Summary:** Delete Profile

**Parameters:**
| Name | In | Required | Type | Description |
|---|---|---|---|---|
| `profile_id` | path | True | string |  |

---

### GET /api/v1/analytics/dashboard
**Tags:** analytics
**Summary:** Get Dashboard Metrics
**Description:** Get aggregated dashboard metrics.

If dates are not provided, defaults to last 30 days.

**Parameters:**
| Name | In | Required | Type | Description |
|---|---|---|---|---|
| `profile_id` | query | False | string |  |
| `source_type` | query | False |  |  |
| `start_date` | query | False |  |  |
| `end_date` | query | False |  |  |

---

### GET /api/v1/analytics/dashboard-profile
**Tags:** analytics
**Summary:** Get Dashboard Metrics By Profile
**Description:** Get aggregated dashboard metrics for profile level.

If dates are not provided, defaults to last 30 days.

**Parameters:**
| Name | In | Required | Type | Description |
|---|---|---|---|---|
| `profile_id` | query | False | string |  |
| `source_type` | query | False |  |  |
| `start_date` | query | False |  |  |
| `end_date` | query | False |  |  |

---

### GET /api/v1/analytics/trend
**Tags:** analytics
**Summary:** Get Trend Data
**Description:** Get trend data for charts.

If dates are not provided, defaults to last 30 days.

**Parameters:**
| Name | In | Required | Type | Description |
|---|---|---|---|---|
| `start_date` | query | False |  |  |
| `end_date` | query | False |  |  |
| `interval` | query | False | string |  |

---

### GET /api/v1/analytics/campaigns
**Tags:** analytics
**Summary:** Get Campaign Performance
**Description:** Get performance metrics by campaign.

If dates are not provided, defaults to last 30 days.

**Parameters:**
| Name | In | Required | Type | Description |
|---|---|---|---|---|
| `source_type` | query | False |  |  |

---

### GET /api/v1/analytics/filters
**Tags:** analytics
**Summary:** Get Filters
**Description:** Return Filters List Based On Client

---

### GET /api/v1/analytics/campaign/{campaign_id}/{start_date}/{end_date}
**Tags:** analytics
**Summary:** Get Campaign
**Description:** Return Campaign Based On ID

**Parameters:**
| Name | In | Required | Type | Description |
|---|---|---|---|---|
| `campaign_id` | path | True | string |  |
| `start_date` | path | True | string |  |
| `end_date` | path | True | string |  |

---

### GET /api/v1/analytics/platforms
**Tags:** analytics
**Summary:** Get Platform Performance
**Description:** Get aggregated performance metrics by platform.

If dates are not provided, defaults to last 30 days.

**Parameters:**
| Name | In | Required | Type | Description |
|---|---|---|---|---|
| `start_date` | query | False |  |  |
| `end_date` | query | False |  |  |

---

### POST /api/v1/analytics/upload
**Tags:** analytics
**Summary:** Upload Report

**Request Body (multipart/form-data):** `Body_upload_report_api_v1_analytics_upload_post`

---

### GET /api/v1/analytics/reports
**Tags:** analytics
**Summary:** List Reports

**Parameters:**
| Name | In | Required | Type | Description |
|---|---|---|---|---|
| `report_type` | query | False |  |  |

---

### GET /api/v1/analytics/reports/{report_id}
**Tags:** analytics
**Summary:** Get Report

**Parameters:**
| Name | In | Required | Type | Description |
|---|---|---|---|---|
| `report_id` | path | True | integer |  |

---

### DELETE /api/v1/analytics/reports/{report_id}
**Tags:** analytics
**Summary:** Delete Report

**Parameters:**
| Name | In | Required | Type | Description |
|---|---|---|---|---|
| `report_id` | path | True | integer |  |

---

### POST /api/v1/analytics/compute
**Tags:** analytics
**Summary:** Compute Analytics

**Request Body (application/json):** `AnalyticsComputeRequest`

---

### GET /api/v1/analytics/data/{request_id}
**Tags:** analytics
**Summary:** Get Analytics

**Parameters:**
| Name | In | Required | Type | Description |
|---|---|---|---|---|
| `request_id` | path | True | string |  |

---

### POST /api/v1/ai/chat
**Tags:** AI
**Summary:** Chat
**Description:** Send a message to the AI chat.

Args:
    request: Chat request
    current_user: Current authenticated user
    db: Database session
    
Returns:
    AI response

**Request Body (application/json):** `ChatRequest`

---

### GET /api/v1/ai/conversations
**Tags:** AI
**Summary:** List Conversations
**Description:** List all conversations for the current user.

Args:
    current_user: Current authenticated user
    db: Database session
    
Returns:
    List of conversations

---

### GET /api/v1/ai/conversations/{conversation_id}
**Tags:** AI
**Summary:** Get Conversation
**Description:** Get conversation details with message history.

Args:
    conversation_id: Conversation ID
    current_user: Current authenticated user
    db: Database session
    
Returns:
    Conversation with messages

**Parameters:**
| Name | In | Required | Type | Description |
|---|---|---|---|---|
| `conversation_id` | path | True | string |  |

---

### DELETE /api/v1/ai/conversations/{conversation_id}
**Tags:** AI
**Summary:** Delete Conversation
**Description:** Delete a conversation.

Args:
    conversation_id: Conversation ID
    current_user: Current authenticated user
    db: Database session

**Parameters:**
| Name | In | Required | Type | Description |
|---|---|---|---|---|
| `conversation_id` | path | True | string |  |

---

### POST /api/v1/ai/ask
**Tags:** AI
**Summary:** Ask Agent

**Request Body (application/json):** `ReportRequest`

---

### GET /api/v1/ai/reports
**Tags:** AI
**Summary:** List Reports

---

### GET /api/v1/ai/reports/{report_id}
**Tags:** AI
**Summary:** List Reports

**Parameters:**
| Name | In | Required | Type | Description |
|---|---|---|---|---|
| `report_id` | path | True | string |  |

---

### DELETE /api/v1/ai/reports/{report_id}
**Tags:** AI
**Summary:** Delete Report

**Parameters:**
| Name | In | Required | Type | Description |
|---|---|---|---|---|
| `report_id` | path | True | string |  |

---

### PUT /api/v1/ai/alerts/{alert_id}
**Tags:** AI
**Summary:** Update Alert Status

**Parameters:**
| Name | In | Required | Type | Description |
|---|---|---|---|---|
| `alert_id` | path | True | string |  |
| `action` | query | True | string |  |

---

### GET /api/v1/ai/alerts/{alert_id}
**Tags:** AI
**Summary:** List Reports

**Parameters:**
| Name | In | Required | Type | Description |
|---|---|---|---|---|
| `alert_id` | path | True | string |  |

---

### GET /api/v1/ai/alerts
**Tags:** AI
**Summary:** List Reports

---
