"""Shared constants used across ShareNest apps."""

# Borrow-request statuses that reserve an item for a date range.
# (A merely "pending" request does NOT block dates; the owner decides first.)
BLOCKING_STATUSES = ["approved", "paid", "borrowed", "return_pending"]
