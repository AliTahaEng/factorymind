"""Auth schemas."""
from pydantic import BaseModel, Field

from api_service.models.db_models import UserRole
from api_service.schemas.text import Text


class LoginRequest(BaseModel):
    username: Text
    password: Text


class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int


class UserCreate(BaseModel):
    username: str
    password: str
    email: str | None = None
    role: UserRole = UserRole.viewer


class PasswordChange(BaseModel):
    current_password: str
    new_password: str = Field(min_length=8)


class UserRead(BaseModel):
    id: str
    username: str
    email: str | None
    role: str
    is_active: bool
