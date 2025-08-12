from pydantic import BaseModel, EmailStr, Field
from typing import List, Dict, Any, Optional
from datetime import datetime
from enum import Enum


class LifecycleStage(str, Enum):
    SUBSCRIBER = "subscriber"
    LEAD = "lead"
    MARKETING_QUALIFIED_LEAD = "marketing_qualified_lead"
    SALES_QUALIFIED_LEAD = "sales_qualified_lead"
    CUSTOMER = "customer"


class LeadCreate(BaseModel):
    email: EmailStr
    first_name: Optional[str] = None
    last_name: Optional[str] = None
    phone: Optional[str] = None
    company: Optional[str] = None
    job_title: Optional[str] = None
    source: Optional[str] = None
    campaign_id: Optional[str] = None
    custom_properties: Optional[Dict[str, Any]] = {}
    tags: Optional[List[str]] = []


class LeadUpdate(BaseModel):
    first_name: Optional[str] = None
    last_name: Optional[str] = None
    phone: Optional[str] = None
    company: Optional[str] = None
    job_title: Optional[str] = None
    lifecycle_stage: Optional[LifecycleStage] = None
    custom_properties: Optional[Dict[str, Any]] = None
    tags: Optional[List[str]] = None
    is_active: Optional[bool] = None
    opted_out: Optional[bool] = None


class LeadResponse(BaseModel):
    id: int
    email: str
    first_name: Optional[str]
    last_name: Optional[str]
    phone: Optional[str]
    company: Optional[str]
    job_title: Optional[str]
    score: float
    lifecycle_stage: str
    source: Optional[str]
    campaign_id: Optional[str]
    hubspot_contact_id: Optional[str]
    mailchimp_subscriber_id: Optional[str]
    custom_properties: Dict[str, Any]
    tags: List[str]
    is_active: bool
    opted_out: bool
    created_at: datetime
    updated_at: datetime
    last_activity_at: Optional[datetime]

    class Config:
        from_attributes = True


class WorkflowStepCreate(BaseModel):
    action_type: str
    config: Dict[str, Any]
    condition: Optional[str] = None


class WorkflowCreate(BaseModel):
    name: str
    description: Optional[str] = None
    trigger_type: str
    trigger_config: Optional[Dict[str, Any]] = {}
    steps: List[WorkflowStepCreate]
    is_active: bool = True
    max_retries: int = 3
    retry_delay: int = 300


class WorkflowUpdate(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None
    trigger_config: Optional[Dict[str, Any]] = None
    steps: Optional[List[WorkflowStepCreate]] = None
    is_active: Optional[bool] = None
    max_retries: Optional[int] = None
    retry_delay: Optional[int] = None


class WorkflowResponse(BaseModel):
    id: int
    name: str
    description: Optional[str]
    trigger_type: str
    trigger_config: Dict[str, Any]
    steps: List[Dict[str, Any]]
    is_active: bool
    is_template: bool
    max_retries: int
    retry_delay: int
    total_executions: int
    successful_executions: int
    failed_executions: int
    created_at: datetime
    updated_at: datetime
    last_executed_at: Optional[datetime]

    class Config:
        from_attributes = True


class WorkflowExecutionResponse(BaseModel):
    id: int
    workflow_id: int
    lead_id: int
    status: str
    current_step: int
    context_data: Dict[str, Any]
    error_message: Optional[str]
    retry_count: int
    created_at: datetime
    started_at: Optional[datetime]
    completed_at: Optional[datetime]

    class Config:
        from_attributes = True


class CampaignCreate(BaseModel):
    name: str
    description: Optional[str] = None
    campaign_type: str
    platform: str
    external_campaign_id: Optional[str] = None
    configuration: Optional[Dict[str, Any]] = {}
    target_criteria: Optional[Dict[str, Any]] = {}
    scheduled_start: Optional[datetime] = None
    scheduled_end: Optional[datetime] = None
    budget: Optional[float] = None


class CampaignUpdate(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None
    configuration: Optional[Dict[str, Any]] = None
    target_criteria: Optional[Dict[str, Any]] = None
    status: Optional[str] = None
    scheduled_start: Optional[datetime] = None
    scheduled_end: Optional[datetime] = None
    budget: Optional[float] = None


class CampaignResponse(BaseModel):
    id: int
    name: str
    description: Optional[str]
    campaign_type: str
    platform: str
    external_campaign_id: Optional[str]
    configuration: Dict[str, Any]
    target_criteria: Dict[str, Any]
    status: str
    is_active: bool
    scheduled_start: Optional[datetime]
    scheduled_end: Optional[datetime]
    total_sent: int
    total_delivered: int
    total_opened: int
    total_clicked: int
    total_converted: int
    delivery_rate: float
    open_rate: float
    click_rate: float
    conversion_rate: float
    budget: Optional[float]
    total_cost: float
    created_at: datetime
    updated_at: datetime
    started_at: Optional[datetime]
    completed_at: Optional[datetime]

    class Config:
        from_attributes = True


class ScoringRuleCreate(BaseModel):
    name: str
    condition: str
    points: float
    description: Optional[str] = ""


class ScoringRuleResponse(BaseModel):
    name: str
    condition: str
    points: float
    description: str


class TriggerWorkflowRequest(BaseModel):
    trigger_type: str
    lead_id: int
    context: Optional[Dict[str, Any]] = {}


class BulkLeadImport(BaseModel):
    leads: List[LeadCreate]
    default_source: Optional[str] = "bulk_import"
    default_tags: Optional[List[str]] = []


class LeadScoreRequest(BaseModel):
    lead_ids: Optional[List[int]] = None  # If None, score all leads


class AnalyticsResponse(BaseModel):
    total_leads: int
    active_workflows: int
    total_executions: int
    successful_executions: int
    failed_executions: int
    average_lead_score: float
    leads_by_lifecycle_stage: Dict[str, int]
    recent_activities: List[Dict[str, Any]]


class ErrorResponse(BaseModel):
    error: str
    detail: Optional[str] = None