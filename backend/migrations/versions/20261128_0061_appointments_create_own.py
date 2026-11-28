"""Grant dentists permission to schedule in their own agenda."""

from alembic import op

revision = "20261128_0061"
down_revision = "20261119_0060"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        INSERT INTO permisos (id, code, nombre, modulo, descripcion, is_active)
        VALUES (gen_random_uuid(), 'appointments.create_own', 'Crear citas propias',
                'appointments', 'Programar citas en la agenda del propio odontólogo.', true)
        ON CONFLICT (code) DO NOTHING
    """)
    op.execute("""
        INSERT INTO rol_permisos (id, empresa_id, rol_id, permiso_id, is_active, created_by)
        SELECT gen_random_uuid(), r.empresa_id, r.id, p.id, true, r.created_by
        FROM roles r
        JOIN permisos p ON p.code = 'appointments.create_own'
        WHERE r.code = 'DENTIST' AND r.empresa_id IS NOT NULL
        ON CONFLICT DO NOTHING
    """)


def downgrade() -> None:
    op.execute("""
        DELETE FROM rol_permisos
        WHERE permiso_id IN (SELECT id FROM permisos WHERE code = 'appointments.create_own')
    """)
    op.execute("DELETE FROM permisos WHERE code = 'appointments.create_own'")
