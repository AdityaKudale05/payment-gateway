"""refund history, order customer/quantity, recurring products

Revision ID: 0002_refunds_plans
Revises: 0001_initial
Create Date: 2026-12-24 00:00:00
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0002_refunds_plans"
down_revision: Union[str, None] = "0001_initial"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("orders", sa.Column("quantity", sa.Integer(), nullable=False, server_default="1"))
    op.add_column("orders", sa.Column("customer_email", sa.String(length=320), nullable=True))

    op.add_column("products", sa.Column("billing_interval", sa.String(length=10), nullable=True))
    op.add_column("products", sa.Column("stripe_price_id", sa.String(length=255), nullable=True))
    op.create_index("ix_products_stripe_price_id", "products", ["stripe_price_id"], unique=True)

    op.create_table(
        "refunds",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("order_id", sa.Uuid(), nullable=False),
        sa.Column("amount_minor", sa.BigInteger(), nullable=False),
        sa.Column("reason", sa.String(length=500), nullable=True),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("client_request_id", sa.String(length=200), nullable=False),
        sa.Column("stripe_refund_id", sa.String(length=255), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["order_id"], ["orders.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("order_id", "client_request_id", name="uq_refund_order_request"),
    )
    op.create_index("ix_refunds_order_id", "refunds", ["order_id"])


def downgrade() -> None:
    op.drop_index("ix_refunds_order_id", table_name="refunds")
    op.drop_table("refunds")
    op.drop_index("ix_products_stripe_price_id", table_name="products")
    op.drop_column("products", "stripe_price_id")
    op.drop_column("products", "billing_interval")
    op.drop_column("orders", "customer_email")
    op.drop_column("orders", "quantity")
