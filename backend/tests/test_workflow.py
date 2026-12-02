from datetime import datetime, timedelta, timezone
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from app.main import app
from app.core.database import Base, get_db

engine = create_engine("sqlite://", connect_args={"check_same_thread":False}, poolclass=StaticPool)
TestingSession = sessionmaker(bind=engine, autoflush=False, autocommit=False)
Base.metadata.create_all(engine)
def override_db():
    db=TestingSession()
    try: yield db
    finally: db.close()
app.dependency_overrides[get_db]=override_db
client=TestClient(app)

def register(name,email,role,org=None):
    r=client.post('/api/auth/register',json={"full_name":name,"email":email,"password":"SecurePass123!","role":role,"organisation_name":org,"address":"Madhapur, Hyderabad","latitude":17.4483,"longitude":78.3915})
    assert r.status_code==201, r.text
    return r.json()['access_token']

def test_three_role_end_to_end():
    donor=register('Donor One','donor@example.com','donor')
    ngo=register('Hope NGO','ngo@example.com','ngo','Hope Foundation')
    volunteer=register('Volunteer One','volunteer@example.com','volunteer')
    now=datetime.now(timezone.utc)
    d=client.post('/api/donations',headers={'Authorization':f'Bearer {donor}'},json={
        'food_name':'Fresh vegetable pulao','description':'Vegetarian rice meal packs','category':'meals','food_type':'veg','quantity':30,'unit':'portions',
        'prepared_at':(now-timedelta(minutes=20)).isoformat(),'expires_at':(now+timedelta(hours=4)).isoformat(),'storage_conditions':'Hot-held above 60C',
        'allergens':'None declared','pickup_address':'Madhapur, Hyderabad','pickup_latitude':17.4483,'pickup_longitude':78.3915
    })
    assert d.status_code==201, d.text
    donation_id=d.json()['id']
    assert d.json()['eligibility_status']=='eligible'
    available=client.get('/api/donations/available',headers={'Authorization':f'Bearer {ngo}'})
    assert available.status_code==200 and len(available.json())==1
    booked=client.post(f'/api/donations/{donation_id}/book',headers={'Authorization':f'Bearer {ngo}'})
    assert booked.status_code==201, booked.text
    assignment_id=booked.json()['assignment_id']
    assert booked.json()['assigned_volunteer']['email']=='volunteer@example.com'
    # A registered available volunteer is auto-assigned at booking.
    accepted=client.get('/api/volunteer/assignments',headers={'Authorization':f'Bearer {volunteer}'})
    assert accepted.status_code==200 and accepted.json()[0]['id']==assignment_id
    pickup=client.post(f'/api/volunteer/assignments/{assignment_id}/pickup',headers={'Authorization':f'Bearer {volunteer}'})
    assert pickup.status_code==200, pickup.text
    delivered=client.post(f'/api/volunteer/assignments/{assignment_id}/deliver',headers={'Authorization':f'Bearer {volunteer}'})
    assert delivered.status_code==200, delivered.text
    receipt=client.post(f'/api/ngo/assignments/{assignment_id}/confirm-receipt',headers={'Authorization':f'Bearer {ngo}'})
    assert receipt.status_code==200, receipt.text
    donor_updates=client.get('/api/notifications',headers={'Authorization':f'Bearer {donor}'}).json()
    volunteer_updates=client.get('/api/notifications',headers={'Authorization':f'Bearer {volunteer}'}).json()
    assert any(x['title']=='Donation journey completed' for x in donor_updates)
    assert any(x['title']=='Delivery confirmed' for x in volunteer_updates)
    summary=client.get('/api/analytics/summary',headers={'Authorization':f'Bearer {ngo}'})
    assert summary.json()['completed_donations']==1

def test_role_boundaries():
    donor=register('Donor Two','donor2@example.com','donor')
    r=client.get('/api/donations/available',headers={'Authorization':f'Bearer {donor}'})
    assert r.status_code==403
    unsupported=client.post('/api/auth/register',json={'full_name':'Admin User','email':'admin@example.com','password':'SecurePass123!','role':'admin'})
    assert unsupported.status_code==422

def test_donation_details_are_limited_to_the_donor_ngo_and_assigned_volunteer():
    donor=register('Private Donation Donor','private-donor@example.com','donor')
    other_donor=register('Other Private Donor','other-private-donor@example.com','donor')
    ngo=register('Private Donation NGO','private-ngo@example.com','ngo','Private Donation Kitchen')
    volunteer=register('Private Donation Volunteer','private-volunteer@example.com','volunteer')
    now=datetime.now(timezone.utc)
    donation=client.post('/api/donations',headers={'Authorization':f'Bearer {donor}'},json={
        'food_name':'Fresh vegetable meals','description':'Vegetarian meal packs','category':'meals','food_type':'veg','quantity':10,'unit':'portions',
        'prepared_at':(now-timedelta(minutes=10)).isoformat(),'expires_at':(now+timedelta(hours=3)).isoformat(),'storage_conditions':'Hot-held',
        'pickup_address':'Pickup address without map coordinates'
    })
    assert donation.status_code==201, donation.text
    donation_id=donation.json()['id']
    detail_path=f'/api/donations/{donation_id}'
    assert client.get(detail_path,headers={'Authorization':f'Bearer {donor}'}).status_code==200
    assert client.get(detail_path,headers={'Authorization':f'Bearer {other_donor}'}).status_code==403
    assert client.get(detail_path,headers={'Authorization':f'Bearer {volunteer}'}).status_code==403

    booked=client.post(f'{detail_path}/book',headers={'Authorization':f'Bearer {ngo}'})
    assert booked.status_code==201, booked.text
    assert client.get(detail_path,headers={'Authorization':f'Bearer {ngo}'}).status_code==200
    assert client.get(detail_path,headers={'Authorization':f'Bearer {volunteer}'}).status_code==403

    accepted=client.post(f"/api/volunteer/assignments/{booked.json()['assignment_id']}/accept",headers={'Authorization':f'Bearer {volunteer}'})
    assert accepted.status_code==200, accepted.text
    assert client.get(detail_path,headers={'Authorization':f'Bearer {volunteer}'}).status_code==200

def test_ngo_decline_hides_donation_only_from_that_ngo():
    donor=register('Decline Test Donor','decline-donor@example.com','donor')
    declining_ngo=register('Declining NGO','declining-ngo@example.com','ngo','Declining Kitchen')
    other_ngo=register('Other NGO','other-decline-ngo@example.com','ngo','Other Kitchen')
    now=datetime.now(timezone.utc)
    donation=client.post('/api/donations',headers={'Authorization':f'Bearer {donor}'},json={
        'food_name':'Fresh fruit boxes','description':'Fresh seasonal fruit','category':'fruits','food_type':'veg','quantity':12,'unit':'packs',
        'prepared_at':(now-timedelta(minutes=10)).isoformat(),'expires_at':(now+timedelta(hours=3)).isoformat(),'storage_conditions':'Refrigerated',
        'pickup_address':'Pickup address'
    })
    assert donation.status_code==201, donation.text
    donation_id=donation.json()['id']
    decline=client.post(f'/api/donations/{donation_id}/decline',headers={'Authorization':f'Bearer {declining_ngo}'})
    assert decline.status_code==200, decline.text
    assert all(item['id']!=donation_id for item in client.get('/api/donations/available',headers={'Authorization':f'Bearer {declining_ngo}'}).json())
    assert any(item['id']==donation_id for item in client.get('/api/donations/available',headers={'Authorization':f'Bearer {other_ngo}'}).json())

def test_requirement_can_be_fulfilled_by_multiple_donors_without_overallocation():
    ngo=register('Community NGO','community@example.com','ngo','Community Kitchen')
    now=datetime.now(timezone.utc)
    req=client.post('/api/requirements',headers={'Authorization':f'Bearer {ngo}'},json={
        'food_category':'meals','food_type':'veg','quantity':100,'unit':'portions','needed_by':(now+timedelta(days=1)).isoformat(),'notes':'Lunch distribution'
    })
    assert req.status_code==201, req.text
    req_id=req.json()['id']
    donor_tokens=[]
    for i,qty in enumerate([40,35,25],start=1):
        donor=register(f'Donor {i}',f'multi{i}@example.com','donor')
        donation=client.post('/api/donations',headers={'Authorization':f'Bearer {donor}'},json={
            'food_name':f'Vegetable meal batch {i}','description':'Vegetarian cooked meals','category':'meals','food_type':'veg','quantity':qty,'unit':'portions',
            'prepared_at':(now-timedelta(minutes=15)).isoformat(),'expires_at':(now+timedelta(hours=5)).isoformat(),'storage_conditions':'Hot-held',
            'pickup_address':'Madhapur, Hyderabad','pickup_latitude':17.4483,'pickup_longitude':78.3915
        })
        assert donation.status_code==201, donation.text
        donor_tokens.append(donation.json()['id'])
    allocations=[]
    for donation_id,qty in zip(donor_tokens,[40,35,25]):
        r=client.post(f'/api/requirements/{req_id}/allocate/{donation_id}',headers={'Authorization':f'Bearer {ngo}'},json={'quantity':qty})
        assert r.status_code==201, r.text
        allocations.append(r.json()['allocated_quantity'])
    assert sum(allocations)==100
    assert client.post(f'/api/requirements/{req_id}/allocate/{donor_tokens[0]}',headers={'Authorization':f'Bearer {ngo}'},json={'quantity':1}).status_code==409

def test_login_nlp_and_forecast_cold_start_are_explicit():
    register('Forecast NGO','forecast@example.com','ngo','Forecast Kitchen')
    login=client.post('/api/auth/login',json={'email':'forecast@example.com','password':'SecurePass123!'})
    assert login.status_code==200
    token=login.json()['access_token']
    classification=client.get('/api/ml/classify?text=fresh%20bread%20and%20pastry',headers={'Authorization':f'Bearer {token}'})
    assert classification.status_code==200 and classification.json()['category']=='bakery'
    forecast=client.get('/api/ml/forecast?category=meals&days_ahead=7',headers={'Authorization':f'Bearer {token}'})
    assert forecast.status_code==200
    assert forecast.json()['status']=='insufficient_history'
    assert forecast.json()['predicted_daily_quantity'] is None

def test_expired_food_is_not_eligible():
    donor=register('Expired Food Donor','expired@example.com','donor')
    now=datetime.now(timezone.utc)
    response=client.post('/api/donations',headers={'Authorization':f'Bearer {donor}'},json={
        'food_name':'Old cooked rice','description':'Cooked rice','category':'meals','food_type':'veg','quantity':5,'unit':'portions',
        'prepared_at':(now-timedelta(days=1)).isoformat(),'expires_at':(now-timedelta(minutes=1)).isoformat(),'storage_conditions':'Refrigerated',
        'pickup_address':'Madhapur, Hyderabad'
    })
    assert response.status_code==201
    assert response.json()['eligibility_status']=='ineligible'


def test_booking_queues_task_when_volunteer_coordinates_are_missing():
    donor=register('Donor No Coordinates','donor-nocoords@example.com','donor')
    ngo=register('NGO No Coordinates','ngo-nocoords@example.com','ngo','No Coordinates NGO')
    volunteer=register('Volunteer No Coordinates','volunteer-nocoords@example.com','volunteer')
    backup_volunteer=register('Backup Volunteer No Coordinates','backup-volunteer-nocoords@example.com','volunteer')
    now=datetime.now(timezone.utc)
    d=client.post('/api/donations',headers={'Authorization':f'Bearer {donor}'},json={
        'food_name':'Fresh rice meals','description':'Fresh cooked vegetarian meals','category':'meals','food_type':'veg','quantity':12,'unit':'portions',
        'prepared_at':(now-timedelta(minutes=10)).isoformat(),'expires_at':(now+timedelta(hours=3)).isoformat(),'storage_conditions':'Hot-held above 60C',
        'allergens':'None declared','pickup_address':'Pickup address without map coordinates'
    })
    assert d.status_code==201, d.text
    booked=client.post(f"/api/donations/{d.json()['id']}/book",headers={'Authorization':f'Bearer {ngo}'})
    assert booked.status_code==201, booked.text
    assert booked.json()['assigned_volunteer'] is None
    for volunteer_token in (volunteer,backup_volunteer):
        notifications=client.get('/api/notifications',headers={'Authorization':f'Bearer {volunteer_token}'})
        assert notifications.status_code==200
        pickup=next((item for item in notifications.json() if item['title']=='Pickup available'),None)
        assert pickup is not None
        assert pickup['event_type']=='assignment'
        assert 'Fresh rice meals' in pickup['message']
        assert 'Pickup address without map coordinates' in pickup['message']
        assert 'No Coordinates NGO' in pickup['message']
    for private_token in (donor,ngo):
        notifications=client.get('/api/notifications',headers={'Authorization':f'Bearer {private_token}'})
        assert notifications.status_code==200
        assert not any(item['title']=='Pickup available' for item in notifications.json())
    tasks=client.get('/api/volunteer/assignments',headers={'Authorization':f'Bearer {volunteer}'})
    assert tasks.status_code==200 and tasks.json()[0]['status']=='available'
    accepted=client.post(f"/api/volunteer/assignments/{tasks.json()[0]['id']}/accept",headers={'Authorization':f'Bearer {volunteer}'})
    assert accepted.status_code==200, accepted.text
    backup_tasks=client.get('/api/volunteer/assignments',headers={'Authorization':f'Bearer {backup_volunteer}'})
    assert backup_tasks.status_code==200
    assert not any(item['id']==tasks.json()[0]['id'] for item in backup_tasks.json())
    issue=client.post(f"/api/volunteer/assignments/{tasks.json()[0]['id']}/issue",headers={'Authorization':f'Bearer {volunteer}'},json={'note':'Unable to reach pickup location'})
    assert issue.status_code==200, issue.text
    returned=client.get('/api/notifications',headers={'Authorization':f'Bearer {backup_volunteer}'})
    assert sum(item['title']=='Pickup available' for item in returned.json())==2


def test_notifications_are_private_and_can_be_marked_read():
    donor=register('Notification Donor','notify-donor@example.com','donor')
    ngo=register('Notification NGO','notify-ngo@example.com','ngo','Notification Kitchen')
    now=datetime.now(timezone.utc)
    donation=client.post('/api/donations',headers={'Authorization':f'Bearer {donor}'},json={
        'food_name':'Fresh fruit boxes','description':'Seasonal fruit packs','category':'fruits','food_type':'veg','quantity':18,'unit':'packs',
        'prepared_at':(now-timedelta(minutes=5)).isoformat(),'expires_at':(now+timedelta(hours=5)).isoformat(),'storage_conditions':'Refrigerated',
        'pickup_address':'Madhapur, Hyderabad','pickup_latitude':17.4483,'pickup_longitude':78.3915
    })
    assert donation.status_code==201, donation.text
    ngo_headers={'Authorization':f'Bearer {ngo}'}
    donor_headers={'Authorization':f'Bearer {donor}'}
    notifications=client.get('/api/notifications',headers=ngo_headers)
    assert notifications.status_code==200 and len(notifications.json())==1
    item=notifications.json()[0]
    assert item['title']=='New food donation nearby' and item['is_read'] is False
    assert client.get('/api/notifications/unread-count',headers=ngo_headers).json()['unread_count']==1
    assert client.post(f"/api/notifications/{item['id']}/read",headers=donor_headers).status_code==404
    assert client.post(f"/api/notifications/{item['id']}/read",headers=ngo_headers).status_code==200
    assert client.get('/api/notifications/unread-count',headers=ngo_headers).json()['unread_count']==0
    assert client.get('/api/notifications',headers=donor_headers).json()==[]


def test_health_endpoint_and_authentication_boundary():
    health = client.get('/health')
    assert health.status_code == 200
    assert health.json()['status'] == 'ok'
    assert client.get('/api/auth/me').status_code == 401


def test_notification_mark_all_read_only_affects_signed_in_user():
    donor = register('Bulk Notification Donor', 'bulk-donor@example.com', 'donor')
    ngo = register('Bulk Notification NGO', 'bulk-ngo@example.com', 'ngo', 'Bulk Kitchen')
    now = datetime.now(timezone.utc)
    donation = client.post('/api/donations', headers={'Authorization': f'Bearer {donor}'}, json={
        'food_name': 'Fresh vegetable meals', 'description': 'Vegetarian meal packs', 'category': 'meals', 'food_type': 'veg',
        'quantity': 10, 'unit': 'portions', 'prepared_at': (now-timedelta(minutes=5)).isoformat(),
        'expires_at': (now+timedelta(hours=4)).isoformat(), 'storage_conditions': 'Hot-held above 60C',
        'pickup_address': 'Madhapur, Hyderabad'
    })
    assert donation.status_code == 201
    donor_headers = {'Authorization': f'Bearer {donor}'}
    ngo_headers = {'Authorization': f'Bearer {ngo}'}
    assert client.get('/api/notifications/unread-count', headers=ngo_headers).json()['unread_count'] == 1
    assert client.post('/api/notifications/read-all', headers=donor_headers).status_code == 200
    assert client.get('/api/notifications/unread-count', headers=ngo_headers).json()['unread_count'] == 1
    assert client.post('/api/notifications/read-all', headers=ngo_headers).status_code == 200
    assert client.get('/api/notifications/unread-count', headers=ngo_headers).json()['unread_count'] == 0
