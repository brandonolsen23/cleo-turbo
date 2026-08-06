"""Party-name handling shared across sources."""

from .split import classify, is_truncated, split_parties

__all__ = ["split_parties", "classify", "is_truncated"]
