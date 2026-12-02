from fastapi import Depends, HTTPException
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy.orm import Session
from app.core.database import get_db
from app.core.security import decode_access_token
from app.models import User, Role

bearer = HTTPBearer(auto_error=False)
def current_user(credentials: HTTPAuthorizationCredentials = Depends(bearer), db: Session = Depends(get_db)) -> User:
    if not credentials: raise HTTPException(401, "Authentication required")
    try: payload = decode_access_token(credentials.credentials); user_id = int(payload["sub"])
    except Exception: raise HTTPException(401, "Invalid or expired access token")
    user = db.get(User, user_id)
    if not user: raise HTTPException(401, "Account no longer exists")
    return user

def require_role(*roles: Role):
    def checker(user: User = Depends(current_user)):
        if user.role not in roles: raise HTTPException(403, "This action is not available to your account role")
        return user
    return checker
