"""Pydantic schemas for user profile data structures."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

RemotePreference = Literal["remote", "hybrid", "onsite", "any"]


class ProfileBase(BaseModel):
    """Base profile attributes."""

    skills: list[str] = Field(default_factory=list)
    years_experience: int = Field(default=0, ge=0)
    target_titles: list[str] = Field(default_factory=list)
    locations: list[str] = Field(default_factory=list)
    remote_pref: RemotePreference = "any"
    min_salary: int | None = None
    industries_liked: list[str] = Field(default_factory=list)
    industries_disliked: list[str] = Field(default_factory=list)
    must_not_have: list[str] = Field(default_factory=list)
    summary: str = ""


class ProfileUpdate(BaseModel):
    """Schema for updating/patching profile attributes."""

    skills: list[str] | None = None
    years_experience: int | None = Field(default=None, ge=0)
    target_titles: list[str] | None = None
    locations: list[str] | None = None
    remote_pref: RemotePreference | None = None
    min_salary: int | None = None
    industries_liked: list[str] | None = None
    industries_disliked: list[str] | None = None
    must_not_have: list[str] | None = None
    summary: str | None = None


class ProfileCreate(ProfileBase):
    """Schema for creating a user profile."""

    user_id: str


class ProfileRead(ProfileBase):
    """Schema for reading a user profile."""

    user_id: str
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)
