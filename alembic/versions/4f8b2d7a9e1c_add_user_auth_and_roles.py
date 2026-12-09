"""add_user_auth_and_roles"""
from alembic import op
import sqlalchemy as sa

revision = "4f8b2d7a9e1c"
down_revision = "9916ce251f77"
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table("users") as batch_op:
        batch_op.add_column(
            sa.Column("password_hash", sa.String(length=255), nullable=False, server_default="!")
        )
        batch_op.add_column(
            sa.Column("role", sa.String(length=20), nullable=False, server_default="user")
        )
        batch_op.add_column(
            sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true())
        )
        batch_op.create_check_constraint("ck_user_role", "role IN ('user','admin')")
        batch_op.create_check_constraint("ck_password_hash_nonempty", "length(password_hash) > 0")

    with op.batch_alter_table("users") as batch_op:
        batch_op.alter_column("password_hash", server_default=None)


def downgrade():
    with op.batch_alter_table("users") as batch_op:
        batch_op.drop_constraint("ck_password_hash_nonempty", type_="check")
        batch_op.drop_constraint("ck_user_role", type_="check")
        batch_op.drop_column("is_active")
        batch_op.drop_column("role")
        batch_op.drop_column("password_hash")
