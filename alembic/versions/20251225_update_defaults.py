"""Update user_settings defaults: timeframes to 1h only, confidence to 0.52

Revision ID: 20251225_update_defaults
Revises: 20231223_model_decisions
Create Date: 2025-12-25 20:45:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '20251225_update_defaults'
down_revision: Union[str, None] = '20231223_model_decisions'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Обновить существующие настройки пользователей."""
    # Обновляем timeframes: оставляем только 1h (убираем 4h)
    op.execute("""
        UPDATE user_settings
        SET timeframes = '["1h"]'::jsonb
        WHERE timeframes::jsonb @> '["4h"]'::jsonb
    """)
    
    # Снижаем confidence_threshold с 0.6 до 0.52 для существующих пользователей с дефолтным значением
    op.execute("""
        UPDATE user_settings
        SET confidence_threshold = 0.52
        WHERE confidence_threshold = 0.6
    """)


def downgrade() -> None:
    """Откатить изменения."""
    # Вернуть 4h в timeframes
    op.execute("""
        UPDATE user_settings
        SET timeframes = '["1h", "4h"]'::jsonb
        WHERE timeframes = '["1h"]'::jsonb
    """)
    
    # Вернуть confidence_threshold на 0.6
    op.execute("""
        UPDATE user_settings
        SET confidence_threshold = 0.6
        WHERE confidence_threshold = 0.52
    """)







