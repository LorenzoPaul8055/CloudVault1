from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.database.database import SessionLocal
from app.models.user import User

from app.schemas.user import (
    UserCreate,
    UserResponse,
    UserLogin
)

from app.core.security import (
    hash_password,
    verify_password,
    create_access_token
)


router = APIRouter(
    prefix="/auth",
    tags=["Authentication"]
)


# Database connection dependency
def get_db():

    db = SessionLocal()

    try:
        yield db

    finally:
        db.close()



# ---------------------------
# USER REGISTRATION
# ---------------------------

@router.post(
    "/register",
    response_model=UserResponse
)
def register_user(
    user: UserCreate,
    db: Session = Depends(get_db)
):

    # Check existing email
    existing_user = db.query(User).filter(
        User.email == user.email
    ).first()


    if existing_user:

        raise HTTPException(
            status_code=400,
            detail="Email already registered"
        )


    # Create new user
    new_user = User(

        username=user.username,

        email=user.email,

        password=hash_password(
            user.password
        )
    )


    db.add(new_user)

    db.commit()

    db.refresh(new_user)


    return new_user



# ---------------------------
# USER LOGIN
# ---------------------------

@router.post("/login")
def login_user(
    user: UserLogin,
    db: Session = Depends(get_db)
):

    # Find user by email
    db_user = db.query(User).filter(
        User.email == user.email
    ).first()


    # User does not exist
    if not db_user:

        raise HTTPException(
            status_code=400,
            detail="Invalid email or password"
        )


    # Verify password
    if not verify_password(
        user.password,
        db_user.password
    ):

        raise HTTPException(
            status_code=400,
            detail="Invalid email or password"
        )


    # Generate JWT token
    access_token = create_access_token(
        {
            "sub": db_user.email
        }
    )


    return {

        "access_token": access_token,

        "token_type": "bearer"

    }