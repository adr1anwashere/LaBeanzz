import uuid
from datetime import datetime, timezone
from ..extensions import db


class Supplier(db.Model):
    __tablename__ = "suppliers"

    id = db.Column(
        db.UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    user_id = db.Column(
        db.UUID(as_uuid=True),
        db.ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
        index=True,
    )
    # Exposed publicly as business_name
    company_name = db.Column(db.String(200), nullable=False)
    description = db.Column(db.Text)
    location = db.Column(db.String(200))
    region = db.Column(db.String(100))
    country = db.Column(db.String(100))
    # Long-form story for the public profile and the producer spotlight
    story = db.Column(db.Text)
    # https link to an image the supplier hosts; enforced by ck_suppliers_photo_url_https
    photo_url = db.Column(db.Text)
    contact_email = db.Column(db.String(254))
    website = db.Column(db.Text)
    created_at = db.Column(
        db.DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc)
    )

    user = db.relationship("User", back_populates="supplier_profile")
    coffee_beans = db.relationship(
        "CoffeeBean", back_populates="supplier", cascade="all, delete-orphan"
    )

    __table_args__ = (
        db.CheckConstraint(
            "photo_url IS NULL OR (photo_url LIKE 'https://%' AND length(photo_url) <= 500)",
            name="ck_suppliers_photo_url_https",
        ),
    )

    def to_dict(self):
        """The supplier's own view of their profile."""
        return {
            "id": str(self.id),
            "user_id": str(self.user_id),
            "company_name": self.company_name,
            "description": self.description,
            "location": self.location,
            "region": self.region,
            "country": self.country,
            "story": self.story,
            "photo_url": self.photo_url,
            "contact_email": self.contact_email,
            "website": self.website,
            "created_at": self.created_at.isoformat(),
        }

    def to_public_dict(self):
        """What owners see (blueprint section C: public profile fields only)."""
        return {
            "id": str(self.id),
            "business_name": self.company_name,
            "description": self.description,
            "location": self.location,
            "region": self.region,
            "country": self.country,
            "story": self.story,
            "photo_url": self.photo_url,
            "created_at": self.created_at.isoformat(),
        }
