"""Spec 0022 / ADR 0014: the rules of the Meta connection (Instagram account and/or Facebook page).

The permissions a connection may hold (R-5: read only; anything else refuses the connection), the ones
each kind of asset needs, and the fixed results the callback hands back to the panel in `?instagram=`
(R-12; the same list as `InstagramReturnSchema` in packages/shared).
"""

from __future__ import annotations

# ADR 0014 madde 2: the allow-list. A permission outside it (publishing, comments, messages, ads or any
# other) refuses the connection and stores nothing (R-5, closes B-068).
ALLOWED_PERMISSIONS = frozenset(
    {
        "instagram_basic",
        "instagram_manage_insights",
        "business_management",
        "pages_show_list",
        "pages_read_engagement",
        "public_profile",
    }
)
# What an Instagram account needs (ADR 0011 madde 1) and what a Facebook page needs (ADR 0014 madde 2).
INSTAGRAM_PERMISSIONS = frozenset({"instagram_basic", "instagram_manage_insights"})
PAGE_PERMISSIONS = frozenset({"pages_show_list", "pages_read_engagement"})

# R-12: every result the callback can hand back; none of them but "connected" stores anything.
RETURN_RESULTS = (
    "connected",
    "denied",  # the manager left Meta's screen
    "not_professional",  # a personal Instagram account (R-4)
    "many_accounts",  # more than one account or more than one page (R-3)
    "none_selected",  # neither an account nor a page (R-3)
    "account_elsewhere",  # the account or the page is bound to another company (R-3a)
    "permission_not_allowed",  # a permission outside the allow-list (R-5)
    "missing_permission",  # a needed permission was not granted
    "busy",  # Meta did not answer in time or had a temporary error
    "failed",  # anything else
)


def permission_problem(permissions: frozenset[str]) -> str | None:
    """The result a set of granted permissions leads to before any asset is read, or None."""
    if not permissions <= ALLOWED_PERMISSIONS:
        return "permission_not_allowed"
    if not (INSTAGRAM_PERMISSIONS <= permissions or PAGE_PERMISSIONS <= permissions):
        return "missing_permission"
    return None
