"""Add purchase invoice_no and shop.next_purchase_seq for Flutter list titles.

Idempotent: 0001_initial uses Base.metadata.create_all(), so a fresh install
already has these columns from the current models.
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect

revision = "0002_purchase_invoice"
down_revision = "0001_initial"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = inspect(bind)
    shop_cols = {c["name"] for c in inspector.get_columns("shops")}
    purchase_cols = {c["name"] for c in inspector.get_columns("purchases")}
    purchase_uniques = {u["name"] for u in inspector.get_unique_constraints("purchases")}

    if "next_purchase_seq" not in shop_cols:
        op.add_column(
            "shops",
            sa.Column("next_purchase_seq", sa.Integer(), nullable=False, server_default="1"),
        )
        op.alter_column("shops", "next_purchase_seq", server_default=None)

    if "invoice_no" not in purchase_cols:
        op.add_column("purchases", sa.Column("invoice_no", sa.String(length=40), nullable=True))

        shops = bind.execute(sa.text("SELECT id FROM shops")).fetchall()
        for (shop_id,) in shops:
            rows = bind.execute(
                sa.text(
                    "SELECT id FROM purchases WHERE shop_id = :shop_id ORDER BY created_at ASC, id ASC"
                ),
                {"shop_id": shop_id},
            ).fetchall()
            seq = 1
            for (purchase_id,) in rows:
                bind.execute(
                    sa.text("UPDATE purchases SET invoice_no = :invoice_no WHERE id = :id"),
                    {"invoice_no": f"P-{seq:06d}", "id": purchase_id},
                )
                seq += 1
            bind.execute(
                sa.text("UPDATE shops SET next_purchase_seq = :seq WHERE id = :id"),
                {"seq": seq, "id": shop_id},
            )

        op.alter_column("purchases", "invoice_no", nullable=False)

    if "uq_purchase_shop_invoice" not in purchase_uniques:
        # Re-inspect in case invoice_no was just added
        nulls = bind.execute(
            sa.text("SELECT COUNT(*) FROM purchases WHERE invoice_no IS NULL")
        ).scalar()
        if nulls:
            # Should not happen after backfill; leave nullable handling above.
            pass
        op.create_unique_constraint("uq_purchase_shop_invoice", "purchases", ["shop_id", "invoice_no"])


def downgrade() -> None:
    bind = op.get_bind()
    inspector = inspect(bind)
    purchase_uniques = {u["name"] for u in inspector.get_unique_constraints("purchases")}
    purchase_cols = {c["name"] for c in inspector.get_columns("purchases")}
    shop_cols = {c["name"] for c in inspector.get_columns("shops")}

    if "uq_purchase_shop_invoice" in purchase_uniques:
        op.drop_constraint("uq_purchase_shop_invoice", "purchases", type_="unique")
    if "invoice_no" in purchase_cols:
        op.drop_column("purchases", "invoice_no")
    if "next_purchase_seq" in shop_cols:
        op.drop_column("shops", "next_purchase_seq")
