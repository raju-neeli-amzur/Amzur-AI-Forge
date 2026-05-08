"""add_chroma_collection_column

Revision ID: a1b2c3d4e5f6
Revises: 8eee73f9255a
Create Date: 2026-05-09 10:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'a1b2c3d4e5f6'
down_revision: Union[str, None] = '8eee73f9255a'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('chat_attachments', sa.Column('chroma_collection', sa.String(255), nullable=True))
    op.create_index('ix_chat_attachments_chroma_collection', 'chat_attachments', ['chroma_collection'])


def downgrade() -> None:
    op.drop_index('ix_chat_attachments_chroma_collection', table_name='chat_attachments')
    op.drop_column('chat_attachments', 'chroma_collection')
