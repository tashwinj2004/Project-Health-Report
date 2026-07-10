"""
Shared FastAPI dependencies — reusable across all routers.
"""

from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from jose import JWTError, jwt
from motor.motor_asyncio import AsyncIOMotorDatabase

from backend.config import settings
from backend.database import COLLECTION_USERS, get_database
from backend.models import TokenData, UserInDB

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/auth/token")


async def get_current_user(
    token: str = Depends(oauth2_scheme),
    db: AsyncIOMotorDatabase = Depends(get_database),
) -> UserInDB:
    """
    Decode the JWT and return the matching UserInDB document.
    Raises HTTP 401 on any failure.
    """
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )
    try:
        payload = jwt.decode(
            token,
            settings.jwt_secret_key,
            algorithms=[settings.jwt_algorithm],
        )
        username: str = payload.get("sub")
        if username is None:
            raise credentials_exception
        token_data = TokenData(username=username)
    except JWTError:
        raise credentials_exception

    doc = await db[COLLECTION_USERS].find_one({"username": token_data.username})
    if doc is None:
        raise credentials_exception

    # Build UserInDB safely — handle old docs missing the role field
    doc.pop("_id", None)
    user_data = {
        "id":               doc.get("id", str(doc.get("_id", ""))),
        "username":         doc.get("username", ""),
        "hashed_password":  doc.get("hashed_password", ""),
        "created_at":       doc.get("created_at", "2024-01-01"),
        "is_active":        doc.get("is_active", True),
        "role":             doc.get("role", "viewer"),
    }
    return UserInDB(**user_data)
