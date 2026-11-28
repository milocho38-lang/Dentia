"""grant dentists library read and paper preparation

Revision ID: 20261128_0062
Revises: 20261128_0061
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision = "20261128_0062"
down_revision = "20261128_0061"
branch_labels = None
depends_on = None


TRACKING_TABLE = "permiso_odontologo_consentimiento_0062"
GRANTS = (
    "consent.library.read",
    "consent.paper.read",
    "consent.paper.prepare",
)


def upgrade() -> None:
    op.create_table(
        TRACKING_TABLE,
        sa.Column("role_permission_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.PrimaryKeyConstraint("role_permission_id"),
    )
    for code in GRANTS:
        op.execute(sa.text(f"""
            WITH inserted AS (
                INSERT INTO rol_permisos (
                    id, empresa_id, rol_id, permiso_id, is_active,
                    created_by, created_at, updated_at
                )
                SELECT gen_random_uuid(), r.empresa_id, r.id, p.id, true,
                       r.created_by, now(), now()
                FROM roles r
                JOIN permisos p ON p.code = :code
                WHERE r.code = 'DENTIST' AND r.empresa_id IS NOT NULL
                  AND NOT EXISTS (
                      SELECT 1 FROM rol_permisos rp
                      WHERE rp.rol_id = r.id AND rp.permiso_id = p.id
                  )
                RETURNING id
            )
            INSERT INTO {TRACKING_TABLE} (role_permission_id)
            SELECT id FROM inserted
        """).bindparams(code=code))


def downgrade() -> None:
    op.execute(sa.text(f"""
        DELETE FROM rol_permisos
        WHERE id IN (SELECT role_permission_id FROM {TRACKING_TABLE})
    """))
    op.drop_table(TRACKING_TABLE)
