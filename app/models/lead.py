from sqlalchemy import Column, Integer, String, DateTime, Float, JSON, Boolean, Text
from sqlalchemy.sql import func
from app.core.database import Base


class Lead(Base):
    __tablename__ = "leads"
    
    id = Column(Integer, primary_key=True, index=True)
    email = Column(String, unique=True, index=True, nullable=False)
    first_name = Column(String, nullable=True)
    last_name = Column(String, nullable=True)
    phone = Column(String, nullable=True)
    company = Column(String, nullable=True)
    job_title = Column(String, nullable=True)
    
    # Lead scoring
    score = Column(Float, default=0.0)
    lifecycle_stage = Column(String, default="subscriber")  # subscriber, lead, marketing_qualified_lead, sales_qualified_lead, customer
    
    # Source tracking
    source = Column(String, nullable=True)  # hubspot, website, import, etc.
    campaign_id = Column(String, nullable=True)
    
    # External platform IDs
    hubspot_contact_id = Column(String, nullable=True, unique=True)
    mailchimp_subscriber_id = Column(String, nullable=True)
    
    # Additional data
    custom_properties = Column(JSON, default={})
    tags = Column(JSON, default=[])
    
    # Status
    is_active = Column(Boolean, default=True)
    opted_out = Column(Boolean, default=False)
    
    # Timestamps
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
    last_activity_at = Column(DateTime(timezone=True), nullable=True)
    
    def __repr__(self):
        return f"<Lead(id={self.id}, email='{self.email}', score={self.score})>"