from sqlalchemy import text

def sync_user_location(db, user):
    if db.bind.dialect.name == "postgresql" and user.latitude is not None and user.longitude is not None:
        db.execute(text("UPDATE users SET location = ST_SetSRID(ST_MakePoint(:lon, :lat), 4326)::geography WHERE id = :id"), {"lon":user.longitude,"lat":user.latitude,"id":user.id})

def sync_donation_location(db, donation):
    if db.bind.dialect.name == "postgresql" and donation.pickup_latitude is not None and donation.pickup_longitude is not None:
        db.execute(text("UPDATE donations SET pickup_location = ST_SetSRID(ST_MakePoint(:lon, :lat), 4326)::geography WHERE id = :id"), {"lon":donation.pickup_longitude,"lat":donation.pickup_latitude,"id":donation.id})

def postgis_distance_km(db, donation_id: int, ngo_id: int):
    if db.bind.dialect.name != "postgresql": return None
    value=db.execute(text("SELECT ST_Distance(d.pickup_location, u.location) / 1000.0 FROM donations d JOIN users u ON u.id=:ngo_id WHERE d.id=:donation_id AND d.pickup_location IS NOT NULL AND u.location IS NOT NULL"), {"ngo_id":ngo_id,"donation_id":donation_id}).scalar()
    return float(value) if value is not None else None

def postgis_nearby_donation_ids(db, ngo_id: int, radius_km: float = 50.0):
    if db.bind.dialect.name != "postgresql": return None
    rows=db.execute(text("SELECT d.id FROM donations d JOIN users u ON u.id=:ngo_id WHERE d.pickup_location IS NOT NULL AND u.location IS NOT NULL AND ST_DWithin(d.pickup_location,u.location,:radius_meters)"), {"ngo_id":ngo_id,"radius_meters":radius_km*1000}).all()
    return {int(row[0]) for row in rows}
