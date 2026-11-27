import re
from typing import Optional

from pydantic import BaseModel, Field, field_validator

_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

_OPTIONAL_TEXT = ("description", "location", "region", "country", "story",
                  "photo_url", "contact_email", "website")


class PatchSupplierProfileRequest(BaseModel):
    """
    Partial update of the signed-in supplier's own profile. Fields left out are
    unchanged; an empty string or null clears an optional field. The supplier is
    always taken from the token, never from the body.
    """

    company_name: Optional[str] = Field(None, max_length=200)
    description: Optional[str] = Field(None, max_length=2000)
    location: Optional[str] = Field(None, max_length=200)
    region: Optional[str] = Field(None, max_length=100)
    country: Optional[str] = Field(None, max_length=100)
    story: Optional[str] = Field(None, max_length=4000)
    photo_url: Optional[str] = Field(None, max_length=500)
    contact_email: Optional[str] = Field(None, max_length=254)
    website: Optional[str] = Field(None, max_length=500)

    @field_validator(*_OPTIONAL_TEXT, "company_name", mode="before")
    @classmethod
    def _blank_is_none(cls, v):
        if isinstance(v, str):
            v = v.strip()
            return v or None
        return v

    @field_validator("company_name")
    @classmethod
    def _name_cannot_be_cleared(cls, v):
        if v is None:
            raise ValueError("Business name is required.")
        return v

    @field_validator("photo_url")
    @classmethod
    def _https_image(cls, v):
        if v is not None and not v.lower().startswith("https://"):
            raise ValueError("Photo URL must start with https://")
        return v

    @field_validator("website")
    @classmethod
    def _http_site(cls, v):
        if v is not None and not re.match(r"^https?://", v, re.IGNORECASE):
            raise ValueError("Website must start with http:// or https://")
        return v

    @field_validator("contact_email")
    @classmethod
    def _email(cls, v):
        if v is not None and not _EMAIL.match(v):
            raise ValueError("Enter a valid email address.")
        return v
