from fastapi import APIRouter, Depends, HTTPException, Query, BackgroundTasks
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func
from typing import List, Optional
from app.core.database import get_db
from app.models.lead import Lead
from app.api.schemas import (
    LeadCreate, LeadUpdate, LeadResponse, BulkLeadImport, 
    LeadScoreRequest, ErrorResponse
)
from app.services.lead_scoring import scoring_engine
from app.services.workflow_engine import workflow_engine
from app.integrations.hubspot import hubspot_client
from app.workers.workflow_worker import workflow_worker
from datetime import datetime
from loguru import logger

router = APIRouter()


@router.get("/", response_model=List[LeadResponse])
async def list_leads(
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=1000),
    lifecycle_stage: Optional[str] = Query(None),
    is_active: Optional[bool] = Query(None),
    search: Optional[str] = Query(None),
    db: AsyncSession = Depends(get_db)
):
    """List leads with filtering and pagination"""
    query = select(Lead)
    
    # Apply filters
    if lifecycle_stage:
        query = query.where(Lead.lifecycle_stage == lifecycle_stage)
    if is_active is not None:
        query = query.where(Lead.is_active == is_active)
    if search:
        query = query.where(
            (Lead.email.contains(search)) |
            (Lead.first_name.contains(search)) |
            (Lead.last_name.contains(search)) |
            (Lead.company.contains(search))
        )
    
    # Apply pagination
    query = query.offset(skip).limit(limit).order_by(Lead.created_at.desc())
    
    result = await db.execute(query)
    leads = result.scalars().all()
    
    return leads


@router.get("/{lead_id}", response_model=LeadResponse)
async def get_lead(lead_id: int, db: AsyncSession = Depends(get_db)):
    """Get a specific lead by ID"""
    stmt = select(Lead).where(Lead.id == lead_id)
    result = await db.execute(stmt)
    lead = result.scalar_one_or_none()
    
    if not lead:
        raise HTTPException(status_code=404, detail="Lead not found")
    
    return lead


@router.post("/", response_model=LeadResponse)
async def create_lead(
    lead_data: LeadCreate, 
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db)
):
    """Create a new lead"""
    # Check if lead already exists
    existing_stmt = select(Lead).where(Lead.email == lead_data.email)
    existing_result = await db.execute(existing_stmt)
    existing_lead = existing_result.scalar_one_or_none()
    
    if existing_lead:
        raise HTTPException(status_code=400, detail="Lead with this email already exists")
    
    # Create new lead
    lead = Lead(
        email=lead_data.email,
        first_name=lead_data.first_name,
        last_name=lead_data.last_name,
        phone=lead_data.phone,
        company=lead_data.company,
        job_title=lead_data.job_title,
        source=lead_data.source,
        campaign_id=lead_data.campaign_id,
        custom_properties=lead_data.custom_properties or {},
        tags=lead_data.tags or [],
        created_at=datetime.utcnow()
    )
    
    db.add(lead)
    await db.commit()
    await db.refresh(lead)
    
    logger.info(f"Created new lead: {lead.email} (ID: {lead.id})")
    
    # Schedule background tasks
    background_tasks.add_task(score_new_lead, lead.id)
    background_tasks.add_task(trigger_lead_created_workflows, lead.id)
    background_tasks.add_task(sync_with_hubspot, lead.id)
    
    return lead


@router.put("/{lead_id}", response_model=LeadResponse)
async def update_lead(
    lead_id: int, 
    lead_update: LeadUpdate, 
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db)
):
    """Update an existing lead"""
    stmt = select(Lead).where(Lead.id == lead_id)
    result = await db.execute(stmt)
    lead = result.scalar_one_or_none()
    
    if not lead:
        raise HTTPException(status_code=404, detail="Lead not found")
    
    # Store old values for comparison
    old_lifecycle_stage = lead.lifecycle_stage
    old_tags = set(lead.tags or [])
    
    # Update fields
    update_data = lead_update.dict(exclude_unset=True)
    for field, value in update_data.items():
        setattr(lead, field, value)
    
    lead.updated_at = datetime.utcnow()
    
    await db.commit()
    await db.refresh(lead)
    
    logger.info(f"Updated lead: {lead.email} (ID: {lead.id})")
    
    # Schedule background tasks for workflow triggers
    if old_lifecycle_stage != lead.lifecycle_stage:
        background_tasks.add_task(
            trigger_lifecycle_changed_workflows, 
            lead.id, 
            old_lifecycle_stage, 
            lead.lifecycle_stage
        )
    
    # Check for new tags
    new_tags = set(lead.tags or []) - old_tags
    if new_tags:
        for tag in new_tags:
            background_tasks.add_task(trigger_tag_added_workflows, lead.id, tag)
    
    # Re-score the lead
    background_tasks.add_task(score_existing_lead, lead.id)
    
    return lead


@router.delete("/{lead_id}")
async def delete_lead(lead_id: int, db: AsyncSession = Depends(get_db)):
    """Delete a lead (soft delete by setting is_active=False)"""
    stmt = select(Lead).where(Lead.id == lead_id)
    result = await db.execute(stmt)
    lead = result.scalar_one_or_none()
    
    if not lead:
        raise HTTPException(status_code=404, detail="Lead not found")
    
    lead.is_active = False
    lead.updated_at = datetime.utcnow()
    
    await db.commit()
    
    logger.info(f"Deleted lead: {lead.email} (ID: {lead.id})")
    
    return {"message": "Lead deleted successfully"}


@router.post("/bulk-import", response_model=List[LeadResponse])
async def bulk_import_leads(
    import_data: BulkLeadImport,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db)
):
    """Bulk import leads"""
    created_leads = []
    errors = []
    
    for lead_data in import_data.leads:
        try:
            # Check if lead already exists
            existing_stmt = select(Lead).where(Lead.email == lead_data.email)
            existing_result = await db.execute(existing_stmt)
            existing_lead = existing_result.scalar_one_or_none()
            
            if existing_lead:
                errors.append(f"Lead {lead_data.email} already exists")
                continue
            
            # Create new lead
            lead = Lead(
                email=lead_data.email,
                first_name=lead_data.first_name,
                last_name=lead_data.last_name,
                phone=lead_data.phone,
                company=lead_data.company,
                job_title=lead_data.job_title,
                source=lead_data.source or import_data.default_source,
                custom_properties=lead_data.custom_properties or {},
                tags=(lead_data.tags or []) + (import_data.default_tags or []),
                created_at=datetime.utcnow()
            )
            
            db.add(lead)
            await db.commit()
            await db.refresh(lead)
            
            created_leads.append(lead)
            
            # Schedule background processing
            background_tasks.add_task(score_new_lead, lead.id)
            background_tasks.add_task(trigger_lead_created_workflows, lead.id)
            
        except Exception as e:
            errors.append(f"Error creating lead {lead_data.email}: {str(e)}")
    
    logger.info(f"Bulk import completed: {len(created_leads)} created, {len(errors)} errors")
    
    if errors:
        logger.warning(f"Bulk import errors: {errors}")
    
    return created_leads


@router.post("/{lead_id}/score", response_model=dict)
async def score_lead(
    lead_id: int, 
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db)
):
    """Score a specific lead"""
    stmt = select(Lead).where(Lead.id == lead_id)
    result = await db.execute(stmt)
    lead = result.scalar_one_or_none()
    
    if not lead:
        raise HTTPException(status_code=404, detail="Lead not found")
    
    background_tasks.add_task(score_existing_lead, lead.id)
    
    return {"message": f"Scoring scheduled for lead {lead.email}"}


@router.post("/score", response_model=dict)
async def score_leads(
    score_request: LeadScoreRequest,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db)
):
    """Score multiple leads or all leads"""
    if score_request.lead_ids:
        # Score specific leads
        for lead_id in score_request.lead_ids:
            background_tasks.add_task(score_existing_lead, lead_id)
        
        return {"message": f"Scoring scheduled for {len(score_request.lead_ids)} leads"}
    else:
        # Score all leads
        background_tasks.add_task(score_all_leads)
        return {"message": "Scoring scheduled for all leads"}


@router.get("/{lead_id}/activities")
async def get_lead_activities(
    lead_id: int,
    limit: int = Query(50, ge=1, le=500),
    db: AsyncSession = Depends(get_db)
):
    """Get activities for a specific lead"""
    stmt = select(Lead).where(Lead.id == lead_id)
    result = await db.execute(stmt)
    lead = result.scalar_one_or_none()
    
    if not lead:
        raise HTTPException(status_code=404, detail="Lead not found")
    
    # Get campaign activities
    from app.models.campaign import CampaignActivity
    activities_stmt = select(CampaignActivity).where(
        CampaignActivity.lead_id == lead_id
    ).order_by(CampaignActivity.created_at.desc()).limit(limit)
    
    activities_result = await db.execute(activities_stmt)
    activities = activities_result.scalars().all()
    
    return {
        "lead_id": lead_id,
        "activities": [
            {
                "id": activity.id,
                "activity_type": activity.activity_type,
                "activity_data": activity.activity_data,
                "campaign_id": activity.campaign_id,
                "platform": activity.platform,
                "created_at": activity.created_at
            }
            for activity in activities
        ]
    }


# Background task functions
async def score_new_lead(lead_id: int):
    """Score a newly created lead"""
    await workflow_worker.schedule_lead_scoring(lead_id, delay_seconds=5)


async def score_existing_lead(lead_id: int):
    """Score an existing lead"""
    await workflow_worker.schedule_lead_scoring(lead_id)


async def score_all_leads():
    """Score all leads"""
    await workflow_worker.pool.enqueue_job('batch_score_leads_task')


async def trigger_lead_created_workflows(lead_id: int):
    """Trigger workflows for lead creation"""
    context = {"trigger_event": "lead_created", "timestamp": datetime.utcnow().isoformat()}
    await workflow_worker.schedule_workflow_trigger("lead_created", lead_id, context)


async def trigger_lifecycle_changed_workflows(lead_id: int, old_stage: str, new_stage: str):
    """Trigger workflows for lifecycle stage changes"""
    context = {
        "trigger_event": "lifecycle_changed",
        "old_stage": old_stage,
        "new_stage": new_stage,
        "timestamp": datetime.utcnow().isoformat()
    }
    await workflow_worker.schedule_workflow_trigger("lifecycle_changed", lead_id, context)


async def trigger_tag_added_workflows(lead_id: int, tag: str):
    """Trigger workflows for tag additions"""
    context = {
        "trigger_event": "tag_added",
        "tag": tag,
        "timestamp": datetime.utcnow().isoformat()
    }
    await workflow_worker.schedule_workflow_trigger("tag_added", lead_id, context)


async def sync_with_hubspot(lead_id: int):
    """Sync lead with HubSpot in the background"""
    try:
        # This would be implemented based on your HubSpot sync requirements
        logger.info(f"HubSpot sync scheduled for lead {lead_id}")
    except Exception as e:
        logger.error(f"HubSpot sync error for lead {lead_id}: {e}")