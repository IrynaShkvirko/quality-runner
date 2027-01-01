"""A stand-in for the `[pricing]` part of a config, for _usage.Prices."""
from __future__ import annotations


class PricingConfig:
    """`get("pricing.<key>.<key>")` over a plain dict of the [pricing] table."""

    def __init__(self, pricing: dict):
        self.pricing = pricing

    def get(self, key: str, default=None):
        current = self.pricing
        for part in key.split(".")[1:]:
            if not isinstance(current, dict) or part not in current:
                return default
            current = current[part]
        return current
