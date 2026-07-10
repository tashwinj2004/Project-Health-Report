"""
Authentication router — register, login, and current-user endpoints.
"""

from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm
from jose import jwt
from motor.motor_asyncio import AsyncIOMotorDatabase
from passlib.context import CryptContext

from backend.config import settings
from backend.database import COLLECTION_USERS, get_database
from backend.dependencies import get_current_user
from backend.models import Token, UserCreate, UserInDB

router = APIRouter(prefix="/auth", tags=["auth"])

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")


# ------------------------------------------------------------------ #
# Helpers
# ------------------------------------------------------------------ #


def hash_password(plain: str) -> str:
    return pwd_context.hash(plain)


def verify_password(plain: str, hashed: str) -> bool:
    return pwd_context.verify(plain, hashed)


def create_access_token(subject: str) -> str:
    expire = datetime.utcnow() + timedelta(minutes=settings.jwt_expire_minutes)
    payload = {"sub": subject, "exp": expire}
    return jwt.encode(payload, settings.jwt_secret_key, algorithm=settings.jwt_algorithm)


# ------------------------------------------------------------------ #
# Endpoints
# ------------------------------------------------------------------ #


@router.post("/register", status_code=status.HTTP_201_CREATED)
async def register(
    body: UserCreate,
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    """Create a new user account (username must be unique). First user becomes admin."""
    existing = await db[COLLECTION_USERS].find_one({"username": body.username})
    if existing:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Username already registered",
        )
    # First user ever = admin, subsequent = viewer
    count = await db[COLLECTION_USERS].count_documents({})
    role = "admin" if count == 0 else "viewer"
    user = UserInDB(
        username=body.username,
        hashed_password=hash_password(body.password),
        role=role,
    )
    await db[COLLECTION_USERS].insert_one(user.model_dump())
    return {"message": "User created", "username": user.username, "role": role}


@router.post("/admin/create-user", status_code=status.HTTP_201_CREATED)
async def admin_create_user(
    body: dict,
    db: AsyncIOMotorDatabase = Depends(get_database),
    current_user: UserInDB = Depends(get_current_user),
):
    """Admin-only: create a new employee user with specified role."""
    if current_user.role != "admin":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN,
                            detail="Only admins can create users")
    username = body.get("username", "").strip()
    password = body.get("password", "").strip()
    role     = body.get("role", "viewer")
    if not username or not password:
        raise HTTPException(status_code=422, detail="username and password required")
    if role not in ("admin", "viewer"):
        raise HTTPException(status_code=422, detail="role must be 'admin' or 'viewer'")
    existing = await db[COLLECTION_USERS].find_one({"username": username})
    if existing:
        raise HTTPException(status_code=400, detail="Username already exists")
    user = UserInDB(username=username, hashed_password=hash_password(password), role=role)
    await db[COLLECTION_USERS].insert_one(user.model_dump())
    return {"message": "User created", "username": username, "role": role}


@router.get("/admin/users")
async def list_users(
    db: AsyncIOMotorDatabase = Depends(get_database),
    current_user: UserInDB = Depends(get_current_user),
):
    """Admin-only: list all users."""
    if current_user.role != "admin":
        raise HTTPException(status_code=403, detail="Admins only")
    cursor = db[COLLECTION_USERS].find({})
    docs = await cursor.to_list(length=200)
    for d in docs:
        d.pop("_id", None)
        d.pop("hashed_password", None)
    return docs


@router.delete("/admin/users/{username}", status_code=200)
async def deactivate_user(
    username: str,
    db: AsyncIOMotorDatabase = Depends(get_database),
    current_user: UserInDB = Depends(get_current_user),
):
    """Admin-only: deactivate a user (soft disable)."""
    if current_user.role != "admin":
        raise HTTPException(status_code=403, detail="Admins only")
    if username == current_user.username:
        raise HTTPException(status_code=400, detail="Cannot deactivate your own account")
    result = await db[COLLECTION_USERS].update_one(
        {"username": username}, {"$set": {"is_active": False}}
    )
    if result.matched_count == 0:
        raise HTTPException(status_code=404, detail="User not found")
    return {"message": f"User '{username}' deactivated"}


@router.patch("/admin/users/{username}/activate", status_code=200)
async def activate_user(
    username: str,
    db: AsyncIOMotorDatabase = Depends(get_database),
    current_user: UserInDB = Depends(get_current_user),
):
    """Admin-only: re-activate a deactivated user."""
    if current_user.role != "admin":
        raise HTTPException(status_code=403, detail="Admins only")
    result = await db[COLLECTION_USERS].update_one(
        {"username": username}, {"$set": {"is_active": True}}
    )
    if result.matched_count == 0:
        raise HTTPException(status_code=404, detail="User not found")
    return {"message": f"User '{username}' activated"}


@router.delete("/admin/users/{username}/permanent", status_code=200)
async def permanently_delete_user(
    username: str,
    db: AsyncIOMotorDatabase = Depends(get_database),
    current_user: UserInDB = Depends(get_current_user),
):
    """Admin-only: permanently delete a user from the database."""
    if current_user.role != "admin":
        raise HTTPException(status_code=403, detail="Admins only")
    if username == current_user.username:
        raise HTTPException(status_code=400, detail="Cannot delete your own account")
    result = await db[COLLECTION_USERS].delete_one({"username": username})
    if result.deleted_count == 0:
        raise HTTPException(status_code=404, detail="User not found")
    return {"message": f"User '{username}' permanently deleted"}


@router.post("/token", response_model=Token)
async def login(
    form: OAuth2PasswordRequestForm = Depends(),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    """OAuth2 password flow — returns a JWT access token."""
    doc = await db[COLLECTION_USERS].find_one({"username": form.username})
    if not doc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect username or password",
            headers={"WWW-Authenticate": "Bearer"},
        )
    # Check is_active (deactivated users cannot login)
    if not doc.get("is_active", True):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Account has been deactivated. Contact your administrator.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    if not verify_password(form.password, doc["hashed_password"]):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect username or password",
            headers={"WWW-Authenticate": "Bearer"},
        )
    token = create_access_token(subject=form.username)
    return Token(access_token=token)


@router.get("/me")
async def me(current_user: UserInDB = Depends(get_current_user)):
    """Return the profile of the currently authenticated user."""
    return {
        "username": current_user.username,
        "role": current_user.role,
        "is_active": current_user.is_active,
        "created_at": str(current_user.created_at),
    }
