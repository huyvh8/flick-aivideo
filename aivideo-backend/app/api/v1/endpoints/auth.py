from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel

router = APIRouter()


class LoginRequest(BaseModel):
    email: str
    password: str


class RegisterRequest(BaseModel):
    email: str
    password: str
    full_name: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"


@router.post("/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
async def register(payload: RegisterRequest):
    # Baseline stub for Phase 1
    return TokenResponse(access_token="mock_access_token_registered")


@router.post("/login", response_model=TokenResponse)
async def login(payload: LoginRequest):
    # Baseline stub for Phase 1
    return TokenResponse(access_token="mock_access_token_logged_in")
