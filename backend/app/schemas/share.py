
from pydantic import BaseModel, EmailStr, Field


class LinkShareCreate(BaseModel):
    file_id: int = Field(gt=0)

    password: str | None = Field(
        default=None,
        min_length=8,
        max_length=128,
    )

    expires_in_hours: int = Field(
        default=24,
        ge=1,
        le=720,
    )

    max_downloads: int = Field(
        default=10,
        ge=1,
        le=1000,
    )


class UserShareCreate(BaseModel):
    file_id: int = Field(gt=0)

    recipient_email: EmailStr

    expires_in_hours: int = Field(
        default=168,
        ge=1,
        le=720,
    )

    max_downloads: int = Field(
        default=10,
        ge=1,
        le=1000,
    )


class SharedDownloadRequest(BaseModel):
    password: str | None = Field(
        default=None,
        max_length=128,
    )
