from typing import Callable

from app.analytics.processors.metrics import MetricsCalculator

METRIC_REGISTRY: dict[str, dict] = {
    "ctr": {
        "func": MetricsCalculator.calculate_ctr,
        "requires": ["impressions", "clicks"],
    },
    "cpc": {
        "func": MetricsCalculator.calculate_cpc,
        "requires": ["cost", "clicks"],
    },
    "roas": {
        "func": MetricsCalculator.calculate_roas,
        "requires": ["conversions_value", "cost"],
    },
    "conversion_rate": {
        "func": MetricsCalculator.calculate_conversion_rate,
        "requires": ["conversions", "clicks"],
    },
    "cac": {
        "func": MetricsCalculator.calculate_cac,
        "requires": ["cost", "conversions"],
    },
    "cpm": {
        "func": MetricsCalculator.calculate_cpm,
        "requires": ["cost", "impressions"],
    },
    "aov": {
        "func": MetricsCalculator.calculate_aov,
        "requires": ["conversions_value", "conversions"],
    },
}
