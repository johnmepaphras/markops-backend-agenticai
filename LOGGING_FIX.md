# Logging Configuration Fix - Application Logs Now Visible

## Problem

Only SQL logs were visible in the output, while application logs from `fetch_google_analytics_data_history` and other modules were not showing up.

## Root Cause

The logging configuration had several issues:

1. **No force reconfiguration**: `logging.basicConfig()` doesn't reconfigure if logging is already initialized
2. **No explicit logger level setting**: Application loggers weren't explicitly set to the configured log level
3. **SQLAlchemy verbosity**: SQLAlchemy engine and pool loggers were at the same level as application logs, drowning them out
4. **Missing logger hierarchy**: Specific application loggers weren't configured

## Solution

Updated `app/logging_config.py` with the following improvements:

### 1. Force Reconfiguration
```python
logging.basicConfig(
    format="%(message)s",
    stream=sys.stdout,
    level=log_level,
    force=True,  # Force reconfiguration even if already configured
)
```

### 2. Explicit Root Logger Configuration
```python
root_logger = logging.getLogger()
root_logger.setLevel(log_level)
```

### 3. Application Logger Hierarchy
```python
# Configure specific loggers
logging.getLogger("app").setLevel(log_level)
logging.getLogger("app.analytics").setLevel(log_level)
logging.getLogger("app.integrations").setLevel(log_level)
```

### 4. Suppress Third-Party Verbosity
```python
# Suppress overly verbose third-party loggers
logging.getLogger("sqlalchemy.engine").setLevel(logging.WARNING)
logging.getLogger("sqlalchemy.pool").setLevel(logging.WARNING)
logging.getLogger("asyncio").setLevel(logging.WARNING)
logging.getLogger("urllib3").setLevel(logging.WARNING)
```

## Result

Now when `fetch_google_analytics_data_history` runs, you'll see:

✅ **Application logs** from `app.analytics.cron_service`:
```json
{"event": "Starting GA historical data sync at 2026-03-18T11:56:00", "app": "MarkOps", "environment": "development"}
{"event": "[BACKFILL] Starting initial backfill for Acme Corp/Google Ads Profile", "app": "MarkOps", "environment": "development"}
{"event": "[BACKFILL] ✓ Completed 2024-01-01 → 2024-01-31 for Acme Corp/Google Ads Profile", "app": "MarkOps", "environment": "development"}
```

✅ **Structured context** with app name and environment

✅ **Status prefixes** for easy filtering: `[SKIP]`, `[FAIL]`, `[BACKFILL]`, `[SYNC]`, `[ERROR]`

⚠️ **SQLAlchemy logs** suppressed to WARNING level (only shown on errors)

## Configuration

The logging behavior is controlled by environment variables:

```bash
LOG_LEVEL=INFO          # Set to DEBUG for more verbose output
LOG_FORMAT=json         # Set to console for human-readable output
```

### Log Levels

- `DEBUG`: Very verbose, includes all debug information
- `INFO`: Normal operation logs (recommended for production)
- `WARNING`: Only warnings and errors
- `ERROR`: Only errors

### Log Formats

- `json`: Structured JSON output (recommended for production/parsing)
- `console`: Human-readable colored output (recommended for development)

## Testing

To verify the fix works:

1. Set `LOG_LEVEL=DEBUG` in `.env`
2. Set `LOG_FORMAT=console` in `.env` (for easier reading)
3. Run the cron service or call `fetch_google_analytics_data_history()`
4. You should now see application logs with status prefixes and context

Example output:
```
2026-03-18T11:56:00 [INFO] Starting GA historical data sync at 2026-03-18T11:56:00 (app=MarkOps, environment=development)
2026-03-18T11:56:01 [INFO] Processing client: Acme Corp (ID: abc-123)
2026-03-18T11:56:02 [INFO] [BACKFILL] Starting initial backfill for Acme Corp/Google Ads Profile (ID: def-456)
2026-03-18T11:56:03 [INFO] [BACKFILL] Processing month 2024-01-01 → 2024-01-31 for Acme Corp/Google Ads Profile
2026-03-18T11:56:15 [INFO] [BACKFILL] ✓ Completed 2024-01-01 → 2024-01-31 for Acme Corp/Google Ads Profile
```

## Files Modified

- `app/logging_config.py`: Enhanced logging configuration with explicit logger setup and third-party suppression

## Benefits

1. **Visibility**: Application logs now clearly visible
2. **Debugging**: Easy to trace execution flow with status prefixes
3. **Production-ready**: SQLAlchemy noise suppressed, only errors shown
4. **Structured**: JSON format for easy parsing and monitoring
5. **Flexible**: Easy to adjust log levels and formats via environment variables

## Backward Compatibility

✅ Fully backward compatible - no breaking changes to existing code
✅ All existing loggers continue to work as before
✅ Only improves visibility and reduces noise
