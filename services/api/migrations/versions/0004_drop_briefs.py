"""drop the parked 0009 brief tables (spec 0012 R-12, AC-13)

The brief data is removed for good (plan 0012 R-5: the product is not live). A downgrade recreates
the empty 0002 tables so earlier revisions stay reachable; the data does not come back.

Revision ID: 0004_drop_briefs
Revises: 0003_workspaces
Create Date: 2026-12-08 12:00:00

"""
import importlib.util
from collections.abc import Sequence
from pathlib import Path

from alembic import op

revision: str = "0004_drop_briefs"
down_revision: str | None = "0003_workspaces"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.drop_table("brief_applications")
    op.drop_table("briefs")


def downgrade() -> None:
    path = Path(__file__).with_name("0002_briefs.py")
    spec = importlib.util.spec_from_file_location("_bdm_0002_briefs", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.upgrade()
