import os
from datetime import datetime, timedelta, timezone

import jwt
from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

JWT_SECRET = os.environ["JWT_SECRET"]
TOKEN_HOURS = 12

bearer = HTTPBearer(auto_error=False)


def create_token(user):
    claims = {
        "sub": str(user["id"]),
        "role": user["role"],
        "district_id": user["district_id"],
        "exp": datetime.now(timezone.utc) + timedelta(hours=TOKEN_HOURS),
    }
    return jwt.encode(claims, JWT_SECRET, algorithm="HS256")


def decode_token(token):
    try:
        claims = jwt.decode(token, JWT_SECRET, algorithms=["HS256"])
    except jwt.InvalidTokenError:
        raise HTTPException(status_code=401, detail="Invalid or expired token")
    return {"id": int(claims["sub"]), "role": claims["role"], "district_id": claims["district_id"]}


def current_user(credentials: HTTPAuthorizationCredentials | None = Depends(bearer)):
    if credentials is None:
        raise HTTPException(status_code=401, detail="Not logged in")
    return decode_token(credentials.credentials)


def require_role(*roles):
    def check(user: dict = Depends(current_user)):
        if user["role"] not in roles:
            raise HTTPException(status_code=403, detail="Not allowed for your role")
        return user
    return check


def check_district(user, district_id):
    if user["role"] != "admin" and user["district_id"] != district_id:
        raise HTTPException(status_code=403, detail="Not your district")
