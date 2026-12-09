"""initial_schema"""
from alembic import op
import sqlalchemy as sa

revision = '9916ce251f77'
down_revision = None
branch_labels = None
depends_on = None

def upgrade():
    op.create_table('users',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('name', sa.String(length=60), nullable=False),
    sa.Column('email', sa.String(length=320), nullable=False),
    sa.Column('student_id', sa.String(length=9), nullable=False),
    sa.CheckConstraint('email = lower(email)', name='ck_email_lower'),
    sa.CheckConstraint('length(name) BETWEEN 2 AND 60', name='ck_user_name'),
    sa.CheckConstraint('length(student_id) = 9', name='ck_student_length'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('email'),
    sa.UniqueConstraint('student_id')
    )
    op.create_table('items',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('title', sa.String(length=100), nullable=False),
    sa.Column('description', sa.String(length=500), nullable=False),
    sa.Column('category', sa.String(length=30), nullable=False),
    sa.Column('condition', sa.String(length=20), nullable=False),
    sa.Column('owner_id', sa.Integer(), nullable=False),
    sa.Column('is_available', sa.Boolean(), server_default='true', nullable=False),
    sa.Column('deposit_kzt', sa.Numeric(precision=12, scale=2), server_default='0', nullable=False),
    sa.CheckConstraint("category IN ('textbooks','electronics','calculators','musical_instruments','sports')", name='ck_category'),
    sa.CheckConstraint("condition IN ('new','like_new','good','fair')", name='ck_item_condition'),
    sa.CheckConstraint('deposit_kzt BETWEEN 0 AND 100000', name='ck_deposit'),
    sa.CheckConstraint('length(description) BETWEEN 10 AND 500', name='ck_item_description'),
    sa.CheckConstraint('length(title) BETWEEN 3 AND 100', name='ck_item_title'),
    sa.ForeignKeyConstraint(['owner_id'], ['users.id'], ondelete='RESTRICT'),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_items_owner_id'), 'items', ['owner_id'], unique=False)
    op.create_table('bookings',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('item_id', sa.Integer(), nullable=False),
    sa.Column('borrower_id', sa.Integer(), nullable=False),
    sa.Column('start_date', sa.Date(), nullable=False),
    sa.Column('end_date', sa.Date(), nullable=False),
    sa.Column('status', sa.String(length=20), server_default='pending', nullable=False),
    sa.Column('purpose', sa.String(length=250), nullable=False),
    sa.CheckConstraint("status IN ('pending','approved','rejected','returned','cancelled')", name='ck_booking_status'),
    sa.CheckConstraint('end_date >= start_date', name='ck_booking_dates'),
    sa.CheckConstraint('length(purpose) BETWEEN 5 AND 250', name='ck_booking_purpose'),
    sa.ForeignKeyConstraint(['borrower_id'], ['users.id'], ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['item_id'], ['items.id'], ondelete='RESTRICT'),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_bookings_borrower_id'), 'bookings', ['borrower_id'], unique=False)
    op.create_index(op.f('ix_bookings_item_id'), 'bookings', ['item_id'], unique=False)
    op.create_index(op.f('ix_bookings_status'), 'bookings', ['status'], unique=False)
    op.create_table('reviews',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('booking_id', sa.Integer(), nullable=False),
    sa.Column('rating', sa.Integer(), nullable=False),
    sa.Column('comment', sa.String(length=400), nullable=False),
    sa.Column('condition_on_return', sa.String(length=20), nullable=False),
    sa.CheckConstraint("condition_on_return IN ('new','like_new','good','fair')", name='ck_return_condition'),
    sa.CheckConstraint('length(comment) BETWEEN 5 AND 400', name='ck_review_comment'),
    sa.CheckConstraint('rating BETWEEN 1 AND 5', name='ck_review_rating'),
    sa.ForeignKeyConstraint(['booking_id'], ['bookings.id'], ondelete='RESTRICT'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('booking_id')
    )
    if op.get_bind().dialect.name == "postgresql":
        op.create_check_constraint("ck_student_digits", "users", "student_id ~ '^[0-9]{9}$'")
        op.create_check_constraint("ck_booking_duration", "bookings", "end_date - start_date <= 14")

def downgrade():
    op.drop_table('reviews')
    op.drop_index(op.f('ix_bookings_status'), table_name='bookings')
    op.drop_index(op.f('ix_bookings_item_id'), table_name='bookings')
    op.drop_index(op.f('ix_bookings_borrower_id'), table_name='bookings')
    op.drop_table('bookings')
    op.drop_index(op.f('ix_items_owner_id'), table_name='items')
    op.drop_table('items')
    op.drop_table('users')
