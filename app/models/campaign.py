from sqlalchemy import Column, Integer, String, DateTime, JSON, Boolean, Text, Float
from sqlalchemy.sql import func
from app.core.database import Base


class Campaign(Base):
    __tablename__ = "campaigns"
    
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, nullable=False, index=True)
    description = Column(Text, nullable=True)
    
    # Campaign type and configuration
    campaign_type = Column(String, nullable=False)  # email, sms, nurture_sequence, lead_scoring
    platform = Column(String, nullable=False)  # mailchimp, hubspot, twilio, internal
    
    # Platform-specific IDs
    external_campaign_id = Column(String, nullable=True)
    
    # Campaign settings
    configuration = Column(JSON, default={})
    
    # Target audience
    target_criteria = Column(JSON, default={})  # Lead filtering criteria
    
    # Status
    status = Column(String, default="draft")  # draft, scheduled, active, paused, completed, cancelled
    is_active = Column(Boolean, default=True)
    
    # Scheduling
    scheduled_start = Column(DateTime(timezone=True), nullable=True)
    scheduled_end = Column(DateTime(timezone=True), nullable=True)
    
    # Performance metrics
    total_sent = Column(Integer, default=0)
    total_delivered = Column(Integer, default=0)
    total_opened = Column(Integer, default=0)
    total_clicked = Column(Integer, default=0)
    total_converted = Column(Integer, default=0)
    
    # Calculated rates
    delivery_rate = Column(Float, default=0.0)
    open_rate = Column(Float, default=0.0)
    click_rate = Column(Float, default=0.0)
    conversion_rate = Column(Float, default=0.0)
    
    # Budget and costs
    budget = Column(Float, nullable=True)
    cost_per_send = Column(Float, nullable=True)
    total_cost = Column(Float, default=0.0)
    
    # Timestamps
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
    started_at = Column(DateTime(timezone=True), nullable=True)
    completed_at = Column(DateTime(timezone=True), nullable=True)
    
    def __repr__(self):
        return f"<Campaign(id={self.id}, name='{self.name}', type='{self.campaign_type}', status='{self.status}')>"


class CampaignActivity(Base):
    __tablename__ = "campaign_activities"
    
    id = Column(Integer, primary_key=True, index=True)
    campaign_id = Column(Integer, nullable=False)
    lead_id = Column(Integer, nullable=False)
    
    # Activity details
    activity_type = Column(String, nullable=False)  # sent, delivered, opened, clicked, converted, bounced, unsubscribed
    activity_data = Column(JSON, default={})
    
    # Platform tracking
    platform = Column(String, nullable=False)
    external_activity_id = Column(String, nullable=True)
    
    # Context
    user_agent = Column(String, nullable=True)
    ip_address = Column(String, nullable=True)
    location = Column(JSON, nullable=True)
    
    # Timestamps
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    activity_timestamp = Column(DateTime(timezone=True), server_default=func.now())
    
    def __repr__(self):
        return f"<CampaignActivity(id={self.id}, campaign_id={self.campaign_id}, type='{self.activity_type}')>"