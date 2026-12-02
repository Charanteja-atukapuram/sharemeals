from datetime import datetime
from pydantic import BaseModel, EmailStr, Field, ConfigDict
from app.models import Role

class UserCreate(BaseModel):
    full_name: str = Field(min_length=2, max_length=120)
    email: EmailStr
    phone: str = ""
    password: str = Field(min_length=8, max_length=128)
    role: Role
    organisation_name: str | None = None
    address: str = ""
    latitude: float | None = None
    longitude: float | None = None

class LoginInput(BaseModel):
    email: EmailStr
    password: str

class UserOut(BaseModel):
    id: int; full_name: str; email: str; phone: str; role: Role
    organisation_name: str | None = None; address: str
    latitude: float | None = None; longitude: float | None = None
    is_available: bool = True
    model_config = ConfigDict(from_attributes=True)

class AuthOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut

class DonationCreate(BaseModel):
    food_name: str = Field(min_length=2, max_length=160)
    description: str = ""
    category: str = "other"
    food_type: str = "veg"
    quantity: int = Field(gt=0, le=100000)
    unit: str = "portions"
    prepared_at: datetime
    expires_at: datetime
    storage_conditions: str = "Room temperature"
    allergens: str = ""
    pickup_address: str
    pickup_latitude: float | None = None
    pickup_longitude: float | None = None
    image_url: str = ""

class RequirementCreate(BaseModel):
    food_category: str
    food_type: str = "any"
    quantity: int = Field(gt=0)
    unit: str = "portions"
    needed_by: datetime
    notes: str = ""

class AssignmentIssue(BaseModel):
    note: str = Field(min_length=3, max_length=1000)

class AvailabilityUpdate(BaseModel):
    is_available: bool

class ProfileUpdate(BaseModel):
    full_name: str | None = None
    phone: str | None = None
    address: str | None = None
    latitude: float | None = None
    longitude: float | None = None

class DemandForecastInput(BaseModel):
    category: str = "meals"
    days_ahead: int = Field(default=7, ge=1, le=30)

class AllocationInput(BaseModel):
    quantity: int = Field(gt=0)
