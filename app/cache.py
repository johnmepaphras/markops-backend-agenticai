from cachetools import TTLCache

analytics_cache = TTLCache(maxsize=500, ttl=3600)  # 1 hour TTL