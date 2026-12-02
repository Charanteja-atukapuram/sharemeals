from datetime import datetime, timezone
from sqlalchemy import String, Integer, Float, DateTime, ForeignKey, Text, Boolean, Enum, UniqueConstraint, CheckConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship
import enum
from app.core.database import Base

def utcnow(): return datetime.now(timezone.utc)

class Role(str, enum.Enum):
    donor = "donor"
    ngo = "ngo"
    volunteer = "volunteer"

class DonationStatus(str, enum.Enum):
    published = "published"
    eligible = "eligible"
    booked = "booked"
    volunteer_assigned = "volunteer_assigned"
    collected = "collected"
    in_transit = "in_transit"
    delivered = "delivered"
    completed = "completed"
    cancelled = "cancelled"
    expired = "expired"
    review = "review"

class EligibilityStatus(str, enum.Enum):
    eligible = "eligible"
    review = "review"
    ineligible = "ineligible"

class AssignmentStatus(str, enum.Enum):
    available = "available"
    accepted = "accepted"
    picked_up = "picked_up"
    delivered = "delivered"
    issue = "issue"
    cancelled = "cancelled"

class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    full_name: Mapped[str] = mapped_column(String(120))
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    phone: Mapped[str] = mapped_column(String(30), default="")
    password_hash: Mapped[str] = mapped_column(String(255))
    role: Mapped[Role] = mapped_column(Enum(Role), index=True)
    organisation_name: Mapped[str | None] = mapped_column(String(180), nullable=True)
    address: Mapped[str] = mapped_column(String(300), default="")
    latitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    longitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    is_verified: Mapped[bool] = mapped_column(Boolean, default=True)
    is_available: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    donations: Mapped[list["Donation"]] = relationship(back_populates="donor", foreign_keys="Donation.donor_id")

class Donation(Base):
    __tablename__ = "donations"
    __table_args__ = (CheckConstraint("quantity > 0", name="ck_donation_quantity_positive"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    donor_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    food_name: Mapped[str] = mapped_column(String(160))
    description: Mapped[str] = mapped_column(Text, default="")
    category: Mapped[str] = mapped_column(String(60), index=True)
    food_type: Mapped[str] = mapped_column(String(20), default="veg")
    quantity: Mapped[int] = mapped_column(Integer)
    unit: Mapped[str] = mapped_column(String(30), default="portions")
    prepared_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    storage_conditions: Mapped[str] = mapped_column(String(160), default="Room temperature")
    allergens: Mapped[str] = mapped_column(String(300), default="")
    pickup_address: Mapped[str] = mapped_column(String(300))
    pickup_latitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    pickup_longitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    image_url: Mapped[str] = mapped_column(String(500), default="")
    status: Mapped[DonationStatus] = mapped_column(Enum(DonationStatus), default=DonationStatus.published, index=True)
    eligibility_status: Mapped[EligibilityStatus] = mapped_column(Enum(EligibilityStatus), default=EligibilityStatus.review)
    eligibility_reason: Mapped[str] = mapped_column(Text, default="Pending assessment")
    booked_by_ngo_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)
    donor: Mapped[User] = relationship(back_populates="donations", foreign_keys=[donor_id])
    ngo: Mapped[User | None] = relationship(foreign_keys=[booked_by_ngo_id])
    assignment: Mapped["VolunteerAssignment | None"] = relationship(back_populates="donation", uselist=False)

class FoodRequirement(Base):
    __tablename__ = "food_requirements"
    id: Mapped[int] = mapped_column(primary_key=True)
    ngo_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    food_category: Mapped[str] = mapped_column(String(60), index=True)
    food_type: Mapped[str] = mapped_column(String(20), default="any")
    quantity: Mapped[int] = mapped_column(Integer)
    remaining_quantity: Mapped[int] = mapped_column(Integer)
    unit: Mapped[str] = mapped_column(String(30), default="portions")
    needed_by: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    notes: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String(30), default="open", index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

class VolunteerAssignment(Base):
    __tablename__ = "volunteer_assignments"
    __table_args__ = (UniqueConstraint("donation_id", name="uq_assignment_donation"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    donation_id: Mapped[int] = mapped_column(ForeignKey("donations.id"), index=True)
    volunteer_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True, index=True)
    ngo_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    quantity: Mapped[int] = mapped_column(Integer, default=1)
    status: Mapped[AssignmentStatus] = mapped_column(Enum(AssignmentStatus), default=AssignmentStatus.available, index=True)
    route_distance_km: Mapped[float | None] = mapped_column(Float, nullable=True)
    route_duration_minutes: Mapped[float | None] = mapped_column(Float, nullable=True)
    pickup_confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    delivered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    ngo_confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    issue_note: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    donation: Mapped[Donation] = relationship(back_populates="assignment")
    volunteer: Mapped[User | None] = relationship(foreign_keys=[volunteer_id])
    ngo: Mapped[User] = relationship(foreign_keys=[ngo_id])

class DemandObservation(Base):
    __tablename__ = "demand_observations"
    id: Mapped[int] = mapped_column(primary_key=True)
    ngo_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    category: Mapped[str] = mapped_column(String(60), index=True)
    quantity: Mapped[int] = mapped_column(Integer)
    observed_for: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)

class DonationDecline(Base):
    __tablename__ = "donation_declines"
    __table_args__ = (UniqueConstraint("donation_id", "ngo_id", name="uq_donation_ngo_decline"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    donation_id: Mapped[int] = mapped_column(ForeignKey("donations.id"), index=True)
    ngo_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

class Allocation(Base):
    __tablename__ = "allocations"
    __table_args__ = (UniqueConstraint("requirement_id", "donation_id", name="uq_requirement_donation_allocation"), CheckConstraint("quantity > 0", name="ck_allocation_quantity_positive"))
    id: Mapped[int] = mapped_column(primary_key=True)
    requirement_id: Mapped[int] = mapped_column(ForeignKey("food_requirements.id"), index=True)
    donation_id: Mapped[int] = mapped_column(ForeignKey("donations.id"), index=True)
    quantity: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(30), default="allocated")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

class FoodCategoryFeedback(Base):
    __tablename__ = "food_category_feedback"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    description: Mapped[str] = mapped_column(Text)
    category: Mapped[str] = mapped_column(String(60), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Notification(Base):
    __tablename__ = "notifications"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    title: Mapped[str] = mapped_column(String(160))
    message: Mapped[str] = mapped_column(String(500))
    event_type: Mapped[str] = mapped_column(String(40), default="update", index=True)
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
    user: Mapped[User] = relationship()
