"""Spec 0022 / ADR 0014: the rules of the Meta connection (Instagram account and/or Facebook page).

The read permissions each kind of asset needs, the permissions the panel uses, and the fixed results the
callback hands back to the panel in `?instagram=` (R-12; the same list as `InstagramReturnSchema` in
packages/shared).

Spec 0022 Revision 2 (R-5, ADR 0014 madde 2): a permission Meta grants beyond the read permissions
(publishing, comments, messages, ads or any other) no longer refuses the connection. The panel never uses
it — the client only reads (`instagram_client.py`, GET only) — and only its name is logged.
"""

from __future__ import annotations

import re

# The permissions the panel uses (read only). Anything else Meta grants is kept by Meta, unused here.
READ_PERMISSIONS = frozenset(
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
# Spec 0023 / ADR 0015 madde 5: what publishing to each channel needs. Read live from the token
# (`meta_publish_client.permissions`); `extra_permissions` below is unchanged (plan 0023 M-4).
PUBLISH_PERMISSIONS = {"ig": frozenset({"instagram_content_publish"}), "fb": frozenset({"pages_manage_posts"})}

# R-12: every result the callback can hand back; none of them but "connected" stores anything.
RETURN_RESULTS = (
    "connected",
    "denied",  # the manager left Meta's screen
    "not_professional",  # a personal Instagram account (R-4)
    "many_accounts",  # more than one account or more than one page (R-3)
    "none_selected",  # neither an account nor a page (R-3)
    "account_elsewhere",  # the account or the page is bound to another company (R-3a)
    "missing_permission",  # a needed permission was not granted
    "busy",  # Meta did not answer in time or had a temporary error
    "failed",  # anything else
)

_PERMISSION_NAME = re.compile(r"[a-z0-9_]{1,64}")


def permission_problem(permissions: frozenset[str]) -> str | None:
    """The result a set of granted permissions leads to before any asset is read, or None."""
    if not (INSTAGRAM_PERMISSIONS <= permissions or PAGE_PERMISSIONS <= permissions):
        return "missing_permission"
    return None


def extra_permissions(permissions: frozenset[str]) -> str:
    """Revision 2 R-5: the names of the granted permissions the panel does not use, for the log only.
    A name that is not a plain permission name (Meta's text) is counted, never written."""
    extra = sorted(permissions - READ_PERMISSIONS)
    shown = [p for p in extra if _PERMISSION_NAME.fullmatch(p)]
    odd = len(extra) - len(shown)
    return ",".join(shown + ([f"<{odd} other>"] if odd else [])) or "-"
