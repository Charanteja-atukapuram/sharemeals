-- Run on the Supabase/PostgreSQL database when PostGIS is available.
CREATE EXTENSION IF NOT EXISTS postgis;
-- The initial application stores latitude/longitude as numeric columns for local SQLite compatibility.
-- Production migration can add geography(Point, 4326) columns and GiST indexes:
-- ALTER TABLE users ADD COLUMN location geography(Point,4326);
-- ALTER TABLE donations ADD COLUMN pickup_location geography(Point,4326);
-- CREATE INDEX users_location_gix ON users USING GIST(location);
-- CREATE INDEX donations_pickup_location_gix ON donations USING GIST(pickup_location);
