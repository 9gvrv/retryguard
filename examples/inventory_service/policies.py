"""Budgets shared by catalog maintenance jobs."""

from tenacity import stop_after_attempt

# Leave enough worker time to checkpoint after the last request.
PAGE_LIMIT = stop_after_attempt(4)
