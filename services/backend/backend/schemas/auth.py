from datetime import datetime
from enum import Enum

from pydantic import BaseModel, EmailStr, Field


class AccountType(str, Enum):
    individual = "individual"
    legal_entity = "legal_entity"


class RegisterIndividualRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    first_name: str = Field(min_length=1, max_length=100)
    last_name: str = Field(min_length=1, max_length=100)
    patronymic: str | None = Field(default=None, max_length=100)
    phone: str | None = Field(default=None, max_length=20)


class RegisterLegalEntityRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    company_name: str = Field(min_length=1, max_length=300)
    inn: str = Field(min_length=10, max_length=12)
    ogrn: str | None = Field(default=None, max_length=15)
    kpp: str | None = Field(default=None, max_length=9)
    legal_address: str | None = Field(default=None, max_length=500)
    contact_person: str = Field(min_length=1, max_length=200)
    position: str | None = Field(default=None, max_length=200)
    phone: str | None = Field(default=None, max_length=20)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"


class RefreshRequest(BaseModel):
    refresh_token: str


class UserResponse(BaseModel):
    id: int
    email: str
    account_type: AccountType
    first_name: str | None = None
    last_name: str | None = None
    patronymic: str | None = None
    phone: str | None = None
    company_name: str | None = None
    inn: str | None = None
    ogrn: str | None = None
    kpp: str | None = None
    legal_address: str | None = None
    contact_person: str | None = None
    position: str | None = None
    is_email_verified: bool
    created_at: datetime

    model_config = {"from_attributes": True}


class UpdateProfileRequest(BaseModel):
    first_name: str | None = None
    last_name: str | None = None
    patronymic: str | None = None
    phone: str | None = None
    company_name: str | None = None
    inn: str | None = None
    ogrn: str | None = None
    kpp: str | None = None
    legal_address: str | None = None
    contact_person: str | None = None
    position: str | None = None


class MessageResponse(BaseModel):
    message: str
