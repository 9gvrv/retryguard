"""Shared budgets for the order worker pool."""

from tenacity import stop_after_attempt

# Queue handlers have less time than individual gateway workers.
DISPATCH = stop_after_attempt(2)
# Carrier connections tolerate short regional outages.
CARRIER = stop_after_attempt(3)
