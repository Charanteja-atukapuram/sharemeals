from datetime import datetime, timezone
from app.models import EligibilityStatus

def assess_food(donation) -> tuple[EligibilityStatus, str]:
    now = datetime.now(timezone.utc)
    prepared = donation.prepared_at
    expires = donation.expires_at
    if prepared.tzinfo is None: prepared = prepared.replace(tzinfo=timezone.utc)
    if expires.tzinfo is None: expires = expires.replace(tzinfo=timezone.utc)
    if expires <= now:
        return EligibilityStatus.ineligible, "Collection deadline has passed; donation is expired."
    if expires <= prepared:
        return EligibilityStatus.ineligible, "Expiry/collection deadline must be later than preparation time."
    if prepared > now:
        return EligibilityStatus.review, "Preparation time is in the future; human review is required."
    age_hours = (now - prepared).total_seconds() / 3600
    storage = (donation.storage_conditions or "").lower()
    if age_hours > 2 and not any(x in storage for x in ["refrigerat", "frozen", "hot-held", "hot held"]):
        return EligibilityStatus.review, "Food has been prepared for more than two hours without a declared chilled, frozen or hot-held condition. Human food-safety review is required."
    if not donation.pickup_address.strip():
        return EligibilityStatus.review, "Pickup address is missing."
    return EligibilityStatus.eligible, "Passed configured time, deadline and listing checks. NGO must still confirm handling suitability at handover."
