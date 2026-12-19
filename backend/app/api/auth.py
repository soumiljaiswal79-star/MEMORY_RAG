from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.envelope import error_response, ok_response
from app.core.security import create_access_token, hash_password, verify_password
from app.database.session import get_db
from app.models.settings import UserSettings
from app.models.user import User
from app.schemas import LoginRequest, RegisterRequest, UserResponse

router = APIRouter(prefix="/api/auth", tags=["auth"])


@router.post("/register")
def register(payload: RegisterRequest, db: Session = Depends(get_db)):
    email = payload.email.lower().strip()
    existing = db.query(User).filter(User.email == email).first()
    if existing:
        return error_response(code="EMAIL_EXISTS", message="An account with this email already exists.", status_code=409)

    user = User(
        email=email,
        full_name=payload.full_name.strip() or email.split("@")[0],
        hashed_password=hash_password(payload.password),
        is_active=True,
        is_demo=False,
    )
    db.add(user)
    db.flush()
    db.add(UserSettings(user_id=user.id))
    db.commit()
    db.refresh(user)

    token = create_access_token(subject=user.id, extra_claims={"email": user.email})
    return ok_response(
        data={
            "access_token": token,
            "token_type": "bearer",
            "user": UserResponse.model_validate(user).model_dump(),
        },
        status_code=status.HTTP_201_CREATED,
    )


@router.post("/login")
def login(payload: LoginRequest, db: Session = Depends(get_db)):
    email = payload.email.lower().strip()
    user = db.query(User).filter(User.email == email).first()
    if not user or not verify_password(payload.password, user.hashed_password):
        return error_response(code="INVALID_CREDENTIALS", message="Invalid email or password.", status_code=401)
    if not user.is_active:
        return error_response(code="USER_INACTIVE", message="This account is inactive.", status_code=403)

    token = create_access_token(subject=user.id, extra_claims={"email": user.email})
    return ok_response(
        data={
            "access_token": token,
            "token_type": "bearer",
            "user": UserResponse.model_validate(user).model_dump(),
        }
    )


@router.get("/me")
def me(current_user: User = Depends(get_current_user)):
    return ok_response(data={"user": UserResponse.model_validate(current_user).model_dump()})
