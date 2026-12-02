"""Initial ShareMeal schema for the three operating roles."""
from alembic import op
from app.core.database import Base
import app.models  # noqa: F401

revision = "0001_initial"
down_revision = None
branch_labels = None
depends_on = None

def upgrade():
    bind=op.get_bind()
    if bind.dialect.name == "postgresql":
        op.execute("CREATE EXTENSION IF NOT EXISTS postgis")
    Base.metadata.create_all(bind=bind, tables=[table for table in Base.metadata.sorted_tables if table.name != "notifications"])
    if bind.dialect.name == "postgresql":
        op.execute("ALTER TABLE users ADD COLUMN IF NOT EXISTS location geography(Point,4326)")
        op.execute("ALTER TABLE donations ADD COLUMN IF NOT EXISTS pickup_location geography(Point,4326)")
        op.execute("UPDATE users SET location=ST_SetSRID(ST_MakePoint(longitude,latitude),4326)::geography WHERE latitude IS NOT NULL AND longitude IS NOT NULL")
        op.execute("UPDATE donations SET pickup_location=ST_SetSRID(ST_MakePoint(pickup_longitude,pickup_latitude),4326)::geography WHERE pickup_latitude IS NOT NULL AND pickup_longitude IS NOT NULL")
        op.execute("CREATE INDEX IF NOT EXISTS users_location_gix ON users USING GIST(location)")
        op.execute("CREATE INDEX IF NOT EXISTS donations_pickup_location_gix ON donations USING GIST(pickup_location)")

def downgrade():
    bind=op.get_bind()
    if bind.dialect.name == "postgresql":
        op.execute("DROP INDEX IF EXISTS users_location_gix")
        op.execute("DROP INDEX IF EXISTS donations_pickup_location_gix")
        op.execute("ALTER TABLE users DROP COLUMN IF EXISTS location")
        op.execute("ALTER TABLE donations DROP COLUMN IF EXISTS pickup_location")
    Base.metadata.drop_all(bind=bind)
