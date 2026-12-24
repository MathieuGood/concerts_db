from pydantic import AfterValidator, BaseModel, ConfigDict, EmailStr
from datetime import datetime
from typing import Annotated, Optional
from auth.password import MAX_PASSWORD_BYTES


def _check_length(password: str) -> str:
    if len(password.encode()) > MAX_PASSWORD_BYTES:
        raise ValueError(f"{MAX_PASSWORD_BYTES} octets au maximum")
    return password


NewPassword = Annotated[str, AfterValidator(_check_length)]


class UserCreate(BaseModel):
    email: EmailStr
    password: NewPassword
    name: Optional[str] = None
    is_admin: bool = False


class UserResponse(BaseModel):
    id: int
    email: str
    name: Optional[str] = None
    is_admin: bool
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class ChangePasswordRequest(BaseModel):
    current_password: str
    new_password: NewPassword


class ResetPasswordRequest(BaseModel):
    new_password: NewPassword


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserResponse


class PasswordChangedResponse(UserResponse):
    """Changing the password kills every token, so the caller gets a fresh one."""
    access_token: str
