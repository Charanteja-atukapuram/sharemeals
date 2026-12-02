from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException, Query, UploadFile, File
from sqlalchemy.orm import Session, joinedload
from sqlalchemy import select, update
from app.core.database import get_db
from app.core.security import hash_password, verify_password, create_access_token
from app.models import User, Role, Donation, DonationStatus, EligibilityStatus, FoodRequirement, VolunteerAssignment, AssignmentStatus, DemandObservation, DonationDecline, Allocation, FoodCategoryFeedback, Notification
from app.schemas import UserCreate, LoginInput, AuthOut, UserOut, DonationCreate, RequirementCreate, AssignmentIssue, AvailabilityUpdate, ProfileUpdate, DemandForecastInput, AllocationInput
from app.api.deps import current_user, require_role
from app.services.eligibility import assess_food
from app.services.matching import score_match, haversine_km
from app.ml.food_classifier import classify_food
from app.ml.demand_forecast import DemandForecaster
from app.services.postgis import sync_user_location, sync_donation_location, postgis_distance_km, postgis_nearby_donation_ids

router = APIRouter()

def notify(db: Session, user_id: int | None, title: str, message: str, event_type: str = "update"):
    if user_id is not None:
        db.add(Notification(user_id=user_id, title=title, message=message, event_type=event_type))

def notify_pickup_available(db: Session, assignment: VolunteerAssignment, donation: Donation, ngo: User, volunteers: list[User]):
    destination = ngo.organisation_name or ngo.full_name
    message = (
        f"Pickup #{assignment.id}: Collect {donation.food_name} from {donation.donor.full_name} "
        f"at {donation.pickup_address} and deliver it to {destination}. "
        "Open Pickup assignments to review and accept."
    )
    for volunteer in volunteers:
        notify(db, volunteer.id, "Pickup available", message, "assignment")

@router.get("/notifications")
def list_notifications(user: User = Depends(current_user), db: Session = Depends(get_db)):
    rows = db.scalars(select(Notification).where(Notification.user_id == user.id).order_by(Notification.created_at.desc()).limit(50)).all()
    return [{"id": n.id, "title": n.title, "message": n.message, "event_type": n.event_type, "is_read": n.read_at is not None, "created_at": n.created_at} for n in rows]

@router.get("/notifications/unread-count")
def unread_notifications(user: User = Depends(current_user), db: Session = Depends(get_db)):
    from sqlalchemy import func
    count = db.scalar(select(func.count(Notification.id)).where(Notification.user_id == user.id, Notification.read_at.is_(None))) or 0
    return {"unread_count": count}

@router.post("/notifications/{notification_id}/read")
def mark_notification_read(notification_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    row = db.scalar(select(Notification).where(Notification.id == notification_id, Notification.user_id == user.id))
    if not row:
        raise HTTPException(404, "Notification not found")
    if row.read_at is None:
        row.read_at = datetime.now(timezone.utc)
        db.commit()
    return {"message": "Notification marked as read."}

@router.post("/notifications/read-all")
def mark_all_notifications_read(user: User = Depends(current_user), db: Session = Depends(get_db)):
    db.execute(update(Notification).where(Notification.user_id == user.id, Notification.read_at.is_(None)).values(read_at=datetime.now(timezone.utc)))
    db.commit()
    return {"message": "All notifications marked as read."}

def user_dict(u): return UserOut.model_validate(u).model_dump(mode="json")
def donation_dict(d):
    return {"id":d.id,"food_name":d.food_name,"description":d.description,"category":d.category,"food_type":d.food_type,"quantity":d.quantity,"unit":d.unit,"prepared_at":d.prepared_at,"expires_at":d.expires_at,"storage_conditions":d.storage_conditions,"allergens":d.allergens,"pickup_address":d.pickup_address,"pickup_latitude":d.pickup_latitude,"pickup_longitude":d.pickup_longitude,"image_url":d.image_url,"status":d.status.value,"eligibility_status":d.eligibility_status.value,"eligibility_reason":d.eligibility_reason,"donor":user_dict(d.donor),"ngo":user_dict(d.ngo) if d.ngo else None,"created_at":d.created_at}
def assignment_dict(a):
    d=a.donation
    return {"id":a.id,"quantity":a.quantity,"status":a.status.value,"route_distance_km":a.route_distance_km,"route_duration_minutes":a.route_duration_minutes,"pickup_confirmed_at":a.pickup_confirmed_at,"delivered_at":a.delivered_at,"ngo_confirmed_at":a.ngo_confirmed_at,"donation":donation_dict(d),"volunteer":user_dict(a.volunteer) if a.volunteer else None,"ngo":user_dict(a.ngo)}

@router.post("/auth/register", response_model=AuthOut, status_code=201)
def register(payload: UserCreate, db: Session = Depends(get_db)):
    if db.scalar(select(User).where(User.email == payload.email.lower())): raise HTTPException(409, "An account with this email already exists")
    if payload.role == Role.ngo and not payload.organisation_name: raise HTTPException(422, "NGO registration requires an organisation name")
    user = User(full_name=payload.full_name, email=payload.email.lower(), phone=payload.phone, password_hash=hash_password(payload.password), role=payload.role, organisation_name=payload.organisation_name, address=payload.address, latitude=payload.latitude, longitude=payload.longitude, is_verified=True)
    db.add(user); db.flush(); sync_user_location(db,user); db.commit(); db.refresh(user)
    return {"access_token":create_access_token(user.id,user.role.value),"user":user}

@router.post("/auth/login", response_model=AuthOut)
def login(payload: LoginInput, db: Session = Depends(get_db)):
    user = db.scalar(select(User).where(User.email == payload.email.lower()))
    if not user or not verify_password(payload.password,user.password_hash): raise HTTPException(401,"Incorrect email or password")
    return {"access_token":create_access_token(user.id,user.role.value),"user":user}

@router.get("/auth/me", response_model=UserOut)
def me(user: User = Depends(current_user)): return user

@router.patch("/profile", response_model=UserOut)
def update_profile(payload: ProfileUpdate, user: User = Depends(current_user), db: Session = Depends(get_db)):
    for k,v in payload.model_dump(exclude_unset=True).items(): setattr(user,k,v)
    db.flush(); sync_user_location(db,user); db.commit(); db.refresh(user); return user

@router.patch("/volunteer/availability", response_model=UserOut)
def set_availability(payload: AvailabilityUpdate, user: User = Depends(require_role(Role.volunteer)), db: Session = Depends(get_db)):
    user.is_available=payload.is_available; db.commit(); db.refresh(user); return user

@router.post("/uploads/image")
def upload_image(file:UploadFile=File(...),user:User=Depends(require_role(Role.donor))):
    from app.core.config import settings
    if not (settings.cloudinary_cloud_name and settings.cloudinary_api_key and settings.cloudinary_api_secret):
        raise HTTPException(503,"Image storage is not configured yet. Add Cloudinary credentials to the backend environment.")
    if file.content_type not in ("image/jpeg","image/png","image/webp"):
        raise HTTPException(415,"Upload a JPG, PNG or WebP image")
    try:
        import cloudinary
        import cloudinary.uploader
        cloudinary.config(cloud_name=settings.cloudinary_cloud_name,api_key=settings.cloudinary_api_key,api_secret=settings.cloudinary_api_secret,secure=True)
        result=cloudinary.uploader.upload(file.file,folder="sharemeal/donations",resource_type="image")
        return {"image_url":result["secure_url"],"public_id":result["public_id"]}
    except Exception as exc:
        raise HTTPException(502,"Image upload failed. Check Cloudinary configuration and try again.") from exc

@router.post("/donations", status_code=201)
def create_donation(payload: DonationCreate, user: User = Depends(require_role(Role.donor)), db: Session = Depends(get_db)):
    donation=Donation(donor_id=user.id, **payload.model_dump())
    status, reason=assess_food(donation); donation.eligibility_status=status; donation.eligibility_reason=reason
    donation.status=DonationStatus.eligible if status==EligibilityStatus.eligible else DonationStatus.review if status==EligibilityStatus.review else DonationStatus.expired
    db.add(donation); db.flush(); sync_donation_location(db,donation)
    db.add(FoodCategoryFeedback(user_id=user.id,description=(payload.food_name+" "+payload.description).strip(),category=payload.category))
    db.flush()
    if status == EligibilityStatus.eligible:
        for ngo in db.scalars(select(User).where(User.role == Role.ngo)).all():
            notify(db, ngo.id, "New food donation nearby", f"{user.full_name} listed {donation.food_name} ({donation.quantity} {donation.unit}).", "donation")
    db.commit(); db.refresh(donation)
    examples=db.query(FoodCategoryFeedback).all()
    return {**donation_dict(donation),"classification":classify_food(payload.food_name+" "+payload.description,[{"description":x.description,"category":x.category} for x in examples])}

@router.get("/donations/mine")
def my_donations(user: User = Depends(require_role(Role.donor)), db: Session = Depends(get_db)):
    rows=db.scalars(select(Donation).options(joinedload(Donation.donor),joinedload(Donation.ngo)).where(Donation.donor_id==user.id).order_by(Donation.created_at.desc())).all()
    return [donation_dict(x) for x in rows]

@router.get("/donations/available")
def available_donations(user: User = Depends(require_role(Role.ngo)), db: Session = Depends(get_db)):
    now=datetime.now(timezone.utc)
    db.execute(update(Donation).where(Donation.status==DonationStatus.eligible,Donation.expires_at<=now).values(status=DonationStatus.expired,eligibility_status=EligibilityStatus.ineligible,eligibility_reason="Collection deadline has passed; donation is expired."))
    db.commit()
    declined_ids=set(db.scalars(select(DonationDecline.donation_id).where(DonationDecline.ngo_id==user.id)).all())
    rows=db.scalars(select(Donation).options(joinedload(Donation.donor),joinedload(Donation.ngo)).where(Donation.status==DonationStatus.eligible, Donation.eligibility_status==EligibilityStatus.eligible).order_by(Donation.expires_at.asc())).all()
    rows=[d for d in rows if d.id not in declined_ids]
    nearby_ids=postgis_nearby_donation_ids(db,user.id,50.0)
    if nearby_ids is not None: rows=[d for d in rows if d.id in nearby_ids]
    reqs=db.scalars(select(FoodRequirement).where(FoodRequirement.ngo_id==user.id,FoodRequirement.status=="open")).all()
    result=[]
    for d in rows:
        compatible=[r for r in reqs if r.food_category.lower() in ("any",d.category.lower()) and r.food_type in ("any",d.food_type) and (d.expires_at.replace(tzinfo=timezone.utc) if d.expires_at.tzinfo is None else d.expires_at) <= (r.needed_by.replace(tzinfo=timezone.utc) if r.needed_by.tzinfo is None else r.needed_by)]
        if reqs and not compatible: continue
        best=max((score_match(d,user,r) for r in compatible),key=lambda x:x["score"],default=score_match(d,user))
        road_distance=postgis_distance_km(db,d.id,user.id)
        if road_distance is not None: best["distance_km_postgis"] = round(road_distance,2)
        result.append({**donation_dict(d),"match":best})
    return sorted(result,key=lambda x:x["match"]["score"],reverse=True)

@router.get("/donations/{donation_id}")
def get_donation(donation_id:int,user:User=Depends(current_user),db:Session=Depends(get_db)):
    d=db.scalar(select(Donation).options(joinedload(Donation.donor),joinedload(Donation.ngo)).where(Donation.id==donation_id))
    if not d: raise HTTPException(404,"Donation not found")
    if user.role==Role.donor and d.donor_id!=user.id: raise HTTPException(403,"Not your donation")
    if user.role==Role.ngo and d.booked_by_ngo_id not in (None,user.id): raise HTTPException(403,"This donation is already booked by another NGO")
    if user.role==Role.volunteer and not db.scalar(select(VolunteerAssignment.id).where(VolunteerAssignment.donation_id==d.id,VolunteerAssignment.volunteer_id==user.id)): raise HTTPException(403,"This donation is not assigned to you")
    return donation_dict(d)

@router.post("/donations/{donation_id}/book",status_code=201)
def book_donation(donation_id:int,user:User=Depends(require_role(Role.ngo)),db:Session=Depends(get_db)):
    d=db.scalar(select(Donation).where(Donation.id==donation_id).with_for_update())
    if not d: raise HTTPException(404,"Donation not found")
    if d.status!=DonationStatus.eligible or d.eligibility_status!=EligibilityStatus.eligible: raise HTTPException(409,"This donation is not currently eligible or available")
    status,reason=assess_food(d)
    if status!=EligibilityStatus.eligible:
        d.eligibility_status=status; d.eligibility_reason=reason; d.status=DonationStatus.review if status==EligibilityStatus.review else DonationStatus.expired; db.commit()
        raise HTTPException(409,"Donation failed revalidation: "+reason)
    d.booked_by_ngo_id=user.id; d.status=DonationStatus.booked
    # Assign the closest currently available volunteer with no active assignment.
    volunteers=db.scalars(select(User).where(User.role==Role.volunteer,User.is_available==True)).all()
    active_volunteer_ids={x for x in db.scalars(select(VolunteerAssignment.volunteer_id).where(VolunteerAssignment.volunteer_id.is_not(None),VolunteerAssignment.status.in_([AssignmentStatus.accepted,AssignmentStatus.picked_up]))).all()}
    # Auto-dispatch only when donor and volunteer coordinates are available.
    # Otherwise leave the task in the volunteer queue instead of pretending
    # an arbitrary volunteer is the nearest match.
    candidates=[
        v for v in volunteers
        if v.id not in active_volunteer_ids
        and d.pickup_latitude is not None and d.pickup_longitude is not None
        and v.latitude is not None and v.longitude is not None
    ]
    candidates.sort(key=lambda v: haversine_km(
        d.pickup_latitude, d.pickup_longitude, v.latitude, v.longitude
    ))
    assigned=candidates[0] if candidates else None
    assignment=VolunteerAssignment(donation_id=d.id,ngo_id=user.id,quantity=d.quantity,volunteer_id=assigned.id if assigned else None,status=AssignmentStatus.accepted if assigned else AssignmentStatus.available)
    if assigned: assigned.is_available=False; d.status=DonationStatus.volunteer_assigned
    db.add(assignment)
    db.flush()
    notify(db, d.donor_id, "Your donation was booked", f"{user.organisation_name or user.full_name} booked {d.food_name}.", "booking")
    if assigned:
        notify(db, assigned.id, "Pickup assigned to you", f"Collect {d.food_name} from {d.pickup_address} and deliver it to {user.organisation_name or user.full_name}.", "assignment")
    else:
        notify_pickup_available(db, assignment, d, user, [v for v in volunteers if v.id not in active_volunteer_ids])
    db.commit(); db.refresh(assignment)
    message=(f"Donation booked. {assigned.full_name} has been assigned for pickup." if assigned else "Donation booked. No volunteer is available right now; the pickup task is in the volunteer queue.")
    return {"message":message,"donation":donation_dict(d),"assignment_id":assignment.id,"assigned_volunteer":user_dict(assigned) if assigned else None}

@router.post("/donations/{donation_id}/cancel")
def cancel_donation(donation_id:int,user:User=Depends(require_role(Role.donor)),db:Session=Depends(get_db)):
    donation=db.scalar(select(Donation).where(Donation.id==donation_id,Donation.donor_id==user.id).with_for_update())
    if not donation: raise HTTPException(404,"Your donation was not found")
    if donation.status not in [DonationStatus.published,DonationStatus.eligible,DonationStatus.review]: raise HTTPException(409,"A booked or collected donation cannot be cancelled from the donor dashboard")
    donation.status=DonationStatus.cancelled; db.commit()
    return {"message":"Donation cancelled."}

@router.post("/donations/{donation_id}/decline")
def decline_donation(donation_id:int,user:User=Depends(require_role(Role.ngo)),db:Session=Depends(get_db)):
    donation=db.get(Donation,donation_id)
    if not donation or donation.status!=DonationStatus.eligible: raise HTTPException(404,"Available donation not found")
    existing=db.scalar(select(DonationDecline).where(DonationDecline.donation_id==donation_id,DonationDecline.ngo_id==user.id))
    if not existing: db.add(DonationDecline(donation_id=donation_id,ngo_id=user.id)); db.commit()
    return {"message":"Donation hidden from your NGO's available list. Other NGOs can still view it."}

@router.post("/requirements",status_code=201)
def create_requirement(payload:RequirementCreate,user:User=Depends(require_role(Role.ngo)),db:Session=Depends(get_db)):
    req=FoodRequirement(ngo_id=user.id,remaining_quantity=payload.quantity,**payload.model_dump())
    db.add(req); db.add(DemandObservation(ngo_id=user.id,category=payload.food_category,quantity=payload.quantity,observed_for=datetime.now(timezone.utc))); db.commit(); db.refresh(req)
    return requirement_dict(req)

def requirement_dict(r): return {"id":r.id,"food_category":r.food_category,"food_type":r.food_type,"quantity":r.quantity,"remaining_quantity":r.remaining_quantity,"unit":r.unit,"needed_by":r.needed_by,"notes":r.notes,"status":r.status,"created_at":r.created_at}

@router.get("/requirements/mine")
def my_requirements(user:User=Depends(require_role(Role.ngo)),db:Session=Depends(get_db)):
    return [requirement_dict(r) for r in db.scalars(select(FoodRequirement).where(FoodRequirement.ngo_id==user.id).order_by(FoodRequirement.created_at.desc())).all()]

@router.post("/requirements/{requirement_id}/allocate/{donation_id}",status_code=201)
def allocate_donation(requirement_id:int,donation_id:int,payload:AllocationInput,user:User=Depends(require_role(Role.ngo)),db:Session=Depends(get_db)):
    req=db.scalar(select(FoodRequirement).where(FoodRequirement.id==requirement_id,FoodRequirement.ngo_id==user.id).with_for_update())
    donation=db.scalar(select(Donation).where(Donation.id==donation_id).with_for_update())
    if not req or not donation: raise HTTPException(404,"Requirement or donation not found")
    if req.status!="open" or req.remaining_quantity<=0: raise HTTPException(409,"This requirement is already fulfilled or closed")
    if donation.status!=DonationStatus.eligible or donation.eligibility_status!=EligibilityStatus.eligible: raise HTTPException(409,"Donation is not eligible and available")
    eligibility,reason=assess_food(donation)
    if eligibility!=EligibilityStatus.eligible:
        donation.eligibility_status=eligibility; donation.eligibility_reason=reason; donation.status=DonationStatus.review if eligibility==EligibilityStatus.review else DonationStatus.expired; db.commit()
        raise HTTPException(409,"Donation failed revalidation: "+reason)
    expires=donation.expires_at.replace(tzinfo=timezone.utc) if donation.expires_at.tzinfo is None else donation.expires_at
    needed=req.needed_by.replace(tzinfo=timezone.utc) if req.needed_by.tzinfo is None else req.needed_by
    if expires>needed: raise HTTPException(409,"Donation collection deadline is later than the NGO requirement deadline")
    if req.food_category.lower() not in ("any",donation.category.lower()): raise HTTPException(409,"Food category does not match this requirement")
    if req.food_type!="any" and req.food_type!=donation.food_type: raise HTTPException(409,"Food type does not match this requirement")
    quantity=min(payload.quantity,donation.quantity,req.remaining_quantity)
    if quantity<=0: raise HTTPException(409,"No quantity remains to allocate")
    req.remaining_quantity-=quantity
    if req.remaining_quantity==0: req.status="fulfilled"
    db.add(Allocation(requirement_id=req.id,donation_id=donation.id,quantity=quantity,status="allocated"))
    # The booked donation and its volunteer assignment still represent one donor-to-NGO handover.
    donation.booked_by_ngo_id=user.id; donation.status=DonationStatus.booked
    volunteers=db.scalars(select(User).where(User.role==Role.volunteer,User.is_available==True)).all()
    active_ids=set(db.scalars(select(VolunteerAssignment.volunteer_id).where(VolunteerAssignment.volunteer_id.is_not(None),VolunteerAssignment.status.in_([AssignmentStatus.accepted,AssignmentStatus.picked_up]))).all())
    candidates=[
        v for v in volunteers
        if v.id not in active_ids
        and donation.pickup_latitude is not None and donation.pickup_longitude is not None
        and v.latitude is not None and v.longitude is not None
    ]
    candidates.sort(key=lambda v: haversine_km(
        donation.pickup_latitude, donation.pickup_longitude, v.latitude, v.longitude
    ))
    assigned=candidates[0] if candidates else None
    assignment=VolunteerAssignment(donation_id=donation.id,ngo_id=user.id,quantity=quantity,volunteer_id=assigned.id if assigned else None,status=AssignmentStatus.accepted if assigned else AssignmentStatus.available)
    if assigned: assigned.is_available=False; donation.status=DonationStatus.volunteer_assigned
    db.add(assignment)
    db.flush()
    notify(db, donation.donor_id, "Your donation was allocated", f"{user.organisation_name or user.full_name} allocated {quantity} {donation.unit} of {donation.food_name}.", "booking")
    if assigned:
        notify(db, assigned.id, "Pickup assigned to you", f"Collect {donation.food_name} from {donation.pickup_address} and deliver it to {user.organisation_name or user.full_name}.", "assignment")
    else:
        notify_pickup_available(db, assignment, donation, user, [v for v in volunteers if v.id not in active_ids])
    db.commit(); db.refresh(assignment)
    return {"message":"Donation allocated to the NGO requirement.","allocated_quantity":quantity,"remaining_requirement":req.remaining_quantity,"assignment_id":assignment.id,"assigned_volunteer":user_dict(assigned) if assigned else None}

@router.get("/requirements/{requirement_id}/allocations")
def requirement_allocations(requirement_id:int,user:User=Depends(require_role(Role.ngo)),db:Session=Depends(get_db)):
    req=db.scalar(select(FoodRequirement).where(FoodRequirement.id==requirement_id,FoodRequirement.ngo_id==user.id))
    if not req: raise HTTPException(404,"Requirement not found")
    rows=db.scalars(select(Allocation).where(Allocation.requirement_id==requirement_id).order_by(Allocation.created_at.asc())).all()
    return {"requirement":requirement_dict(req),"allocations":[{"id":a.id,"donation_id":a.donation_id,"quantity":a.quantity,"status":a.status} for a in rows]}

@router.get("/volunteer/assignments")
def volunteer_assignments(user:User=Depends(require_role(Role.volunteer)),db:Session=Depends(get_db)):
    rows=db.scalars(select(VolunteerAssignment).options(joinedload(VolunteerAssignment.donation).joinedload(Donation.donor),joinedload(VolunteerAssignment.donation).joinedload(Donation.ngo),joinedload(VolunteerAssignment.ngo)).where((VolunteerAssignment.status==AssignmentStatus.available)|(VolunteerAssignment.volunteer_id==user.id)).order_by(VolunteerAssignment.created_at.desc())).unique().all()
    return [assignment_dict(a) for a in rows]

@router.post("/volunteer/assignments/{assignment_id}/accept")
def accept_assignment(assignment_id:int,user:User=Depends(require_role(Role.volunteer)),db:Session=Depends(get_db)):
    a=db.scalar(select(VolunteerAssignment).where(VolunteerAssignment.id==assignment_id).with_for_update())
    if not a: raise HTTPException(404,"Assignment not found")
    if a.status!=AssignmentStatus.available or a.volunteer_id is not None: raise HTTPException(409,"Another volunteer has already accepted this task")
    if not user.is_available: raise HTTPException(409,"Set your availability to available before accepting a task")
    a.volunteer_id=user.id; a.status=AssignmentStatus.accepted; user.is_available=False
    d=db.get(Donation,a.donation_id); d.status=DonationStatus.volunteer_assigned
    notify(db, a.ngo_id, "Volunteer accepted the pickup", f"{user.full_name} accepted the delivery for {d.food_name}.", "assignment")
    notify(db, d.donor_id, "A volunteer is on the way", f"{user.full_name} accepted pickup for {d.food_name}.", "assignment")
    db.commit(); db.refresh(a)
    return assignment_dict(a)

@router.post("/volunteer/assignments/{assignment_id}/pickup")
def confirm_pickup(assignment_id:int,user:User=Depends(require_role(Role.volunteer)),db:Session=Depends(get_db)):
    a=db.get(VolunteerAssignment,assignment_id)
    if not a or a.volunteer_id!=user.id: raise HTTPException(404,"Your assignment was not found")
    if a.status!=AssignmentStatus.accepted: raise HTTPException(409,"Pickup can only be confirmed after accepting the assignment")
    a.status=AssignmentStatus.picked_up; a.pickup_confirmed_at=datetime.now(timezone.utc); d=db.get(Donation,a.donation_id); d.status=DonationStatus.collected
    notify(db, a.ngo_id, "Food collected", f"{d.food_name} has been collected and is on its way.", "pickup")
    notify(db, d.donor_id, "Your donation was collected", f"The volunteer collected {d.food_name}.", "pickup")
    db.commit(); return assignment_dict(a)

@router.post("/volunteer/assignments/{assignment_id}/deliver")
def confirm_delivery(assignment_id:int,user:User=Depends(require_role(Role.volunteer)),db:Session=Depends(get_db)):
    a=db.get(VolunteerAssignment,assignment_id)
    if not a or a.volunteer_id!=user.id: raise HTTPException(404,"Your assignment was not found")
    if a.status!=AssignmentStatus.picked_up: raise HTTPException(409,"Confirm pickup before delivery")
    a.status=AssignmentStatus.delivered; a.delivered_at=datetime.now(timezone.utc); d=db.get(Donation,a.donation_id); d.status=DonationStatus.delivered
    notify(db, a.ngo_id, "Delivery arrived", f"{d.food_name} was delivered. Please confirm receipt.", "delivery")
    notify(db, d.donor_id, "Your donation reached the NGO", f"{d.food_name} was delivered successfully.", "delivery")
    db.commit(); return assignment_dict(a)

@router.post("/ngo/assignments/{assignment_id}/confirm-receipt")
def confirm_receipt(assignment_id:int,user:User=Depends(require_role(Role.ngo)),db:Session=Depends(get_db)):
    a=db.get(VolunteerAssignment,assignment_id)
    if not a or a.ngo_id!=user.id: raise HTTPException(404,"Delivery not found for this NGO")
    if a.status!=AssignmentStatus.delivered: raise HTTPException(409,"Volunteer must confirm delivery first")
    a.ngo_confirmed_at=datetime.now(timezone.utc); d=db.get(Donation,a.donation_id); d.status=DonationStatus.completed
    notify(db, a.volunteer_id, "Delivery confirmed", f"The NGO confirmed receipt of {d.food_name}. Thank you!", "completed")
    notify(db, d.donor_id, "Donation journey completed", f"{d.food_name} has been received by the NGO.", "completed")
    if a.volunteer: a.volunteer.is_available=True
    db.commit(); return {"message":"Receipt confirmed. Donation completed.","assignment":assignment_dict(a)}

@router.post("/volunteer/assignments/{assignment_id}/issue")
def report_issue(assignment_id:int,payload:AssignmentIssue,user:User=Depends(require_role(Role.volunteer)),db:Session=Depends(get_db)):
    a=db.get(VolunteerAssignment,assignment_id)
    if not a or a.volunteer_id!=user.id: raise HTTPException(404,"Your assignment was not found")
    a.status=AssignmentStatus.available; a.issue_note=payload.note; a.volunteer_id=None
    user.is_available=True; donation=db.get(Donation,a.donation_id); donation.status=DonationStatus.booked
    db.flush()
    volunteers=db.scalars(select(User).where(User.role==Role.volunteer,User.is_available==True)).all()
    active_ids=set(db.scalars(select(VolunteerAssignment.volunteer_id).where(VolunteerAssignment.volunteer_id.is_not(None),VolunteerAssignment.status.in_([AssignmentStatus.accepted,AssignmentStatus.picked_up]))).all())
    notify_pickup_available(db,a,donation,a.ngo,[v for v in volunteers if v.id not in active_ids])
    db.commit(); return {"message":"Issue recorded. The task has been returned to the volunteer queue."}

@router.get("/ngo/assignments")
def ngo_assignments(user:User=Depends(require_role(Role.ngo)),db:Session=Depends(get_db)):
    rows=db.scalars(select(VolunteerAssignment).options(joinedload(VolunteerAssignment.donation).joinedload(Donation.donor),joinedload(VolunteerAssignment.donation).joinedload(Donation.ngo),joinedload(VolunteerAssignment.volunteer),joinedload(VolunteerAssignment.ngo)).where(VolunteerAssignment.ngo_id==user.id).order_by(VolunteerAssignment.created_at.desc())).unique().all()
    return [assignment_dict(a) for a in rows]

@router.get("/ml/classify")
def classify(text:str=Query(min_length=1,max_length=500),user:User=Depends(current_user),db:Session=Depends(get_db)):
    examples=db.query(FoodCategoryFeedback).all()
    return classify_food(text,[{"description":x.description,"category":x.category} for x in examples])

@router.get("/ml/forecast")
def forecast(payload:DemandForecastInput=Depends(),user:User=Depends(require_role(Role.ngo)),db:Session=Depends(get_db)):
    rows=db.scalars(select(DemandObservation).where(DemandObservation.ngo_id==user.id,DemandObservation.category==payload.category).order_by(DemandObservation.observed_for.asc())).all()
    data=[{"quantity":r.quantity,"observed_for":r.observed_for} for r in rows]
    return {"category":payload.category,**DemandForecaster().forecast(data,payload.days_ahead)}

@router.get("/routing/assignment/{assignment_id}")
def assignment_route(assignment_id:int,user:User=Depends(current_user),db:Session=Depends(get_db)):
    import httpx
    a=db.scalar(select(VolunteerAssignment).options(joinedload(VolunteerAssignment.donation),joinedload(VolunteerAssignment.ngo)).where(VolunteerAssignment.id==assignment_id))
    if not a: raise HTTPException(404,"Assignment not found")
    if user.role==Role.volunteer and a.volunteer_id!=user.id: raise HTTPException(403,"This route is not assigned to your account")
    if user.role==Role.ngo and a.ngo_id!=user.id: raise HTTPException(403,"This delivery does not belong to your NGO")
    d=a.donation; start=(d.pickup_longitude,d.pickup_latitude); end=(a.ngo.longitude,a.ngo.latitude)
    if None in (*start,*end): return {"status":"coordinates_missing","message":"Add donor pickup and NGO profile coordinates to calculate a road route."}
    try:
        url=f"{__import__('app.core.config',fromlist=['settings']).settings.osrm_base_url}/route/v1/driving/{start[0]},{start[1]};{end[0]},{end[1]}?overview=full&geometries=geojson"
        response=httpx.get(url,timeout=8); response.raise_for_status(); route=response.json()["routes"][0]
        a.route_distance_km=round(route["distance"]/1000,2); a.route_duration_minutes=round(route["duration"]/60,1); db.commit()
        return {"status":"osrm","distance_km":a.route_distance_km,"duration_minutes":a.route_duration_minutes,"geometry":route["geometry"],"pickup":{"lat":start[1],"lng":start[0]},"dropoff":{"lat":end[1],"lng":end[0]}}
    except Exception:
        return {"status":"routing_unavailable","message":"Road routing is temporarily unavailable. Use the pickup and drop-off addresses; no road distance is being estimated.","pickup":{"lat":start[1],"lng":start[0]},"dropoff":{"lat":end[1],"lng":end[0]}}

@router.get("/analytics/summary")
def analytics(user:User=Depends(current_user),db:Session=Depends(get_db)):
    if user.role==Role.donor:
        rows=db.scalars(select(Donation).where(Donation.donor_id==user.id)).all()
    elif user.role==Role.ngo:
        rows=db.scalars(select(Donation).where(Donation.booked_by_ngo_id==user.id)).all()
    else:
        ids=select(VolunteerAssignment.donation_id).where(VolunteerAssignment.volunteer_id==user.id)
        rows=db.scalars(select(Donation).where(Donation.id.in_(ids))).all()
    completed=[d for d in rows if d.status==DonationStatus.completed]
    return {"total_donations":len(rows),"completed_donations":len(completed),"completed_portions":sum(d.quantity for d in completed),"active_donations":sum(d.status not in [DonationStatus.completed,DonationStatus.cancelled,DonationStatus.expired] for d in rows)}
