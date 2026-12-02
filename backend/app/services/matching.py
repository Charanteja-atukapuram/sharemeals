from math import radians, sin, cos, asin, sqrt

def haversine_km(lat1, lon1, lat2, lon2):
    if None in (lat1, lon1, lat2, lon2): return None
    dlat, dlon = radians(lat2-lat1), radians(lon2-lon1)
    a = sin(dlat/2)**2 + cos(radians(lat1))*cos(radians(lat2))*sin(dlon/2)**2
    return 6371 * 2 * asin(sqrt(a))

def score_match(donation, ngo, requirement=None):
    distance = haversine_km(donation.pickup_latitude, donation.pickup_longitude, ngo.latitude, ngo.longitude)
    distance_score = 0.5 if distance is None else max(0, 1 - distance/30)
    category_score = 1.0 if not requirement or requirement.food_category.lower() in (donation.category.lower(), "any") else 0.0
    quantity_score = 1.0 if not requirement else min(1, donation.quantity/max(requirement.quantity, 1))
    food_type_score = 1.0 if not requirement or requirement.food_type == "any" or requirement.food_type == donation.food_type else 0.0
    deadline_score = 1.0 if not requirement or donation.expires_at <= requirement.needed_by else 0.0
    urgency_score = 0.8 if not requirement else 1.0 if (requirement.needed_by - requirement.created_at).total_seconds() < 86400 else 0.7
    weights = {"distance": .30, "category": .25, "quantity": .20, "food_type": .10, "deadline": .10, "urgency": .05}
    score = 100 * (distance_score*weights["distance"] + category_score*weights["category"] + quantity_score*weights["quantity"] + food_type_score*weights["food_type"] + deadline_score*weights["deadline"] + urgency_score*weights["urgency"])
    return {"score": round(score, 1), "distance_km_straight_line": round(distance, 2) if distance is not None else None, "factors": {"distance": round(distance_score, 2), "category": category_score, "quantity": round(quantity_score, 2), "food_type": food_type_score, "deadline_feasible": deadline_score, "urgency": urgency_score}, "weights": weights, "explanation": "Weighted suitability ranking; straight-line distance is shown when coordinates exist. Road distance requires OSRM."}
