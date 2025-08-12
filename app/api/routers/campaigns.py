from fastapi import APIRouter, Depends, HTTPException, Query, BackgroundTasks
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func
from typing import List, Optional
from app.core.database import get_db
from app.models.campaign import Campaign, CampaignActivity
from app.api.schemas import CampaignCreate, CampaignUpdate, CampaignResponse
from app.integrations.mailchimp import mailchimp_client
from app.integrations.hubspot import hubspot_client
from datetime import datetime
from loguru import logger

router = APIRouter()


@router.get("/", response_model=List[CampaignResponse])
async def list_campaigns(
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=1000),
    campaign_type: Optional[str] = Query(None),
    platform: Optional[str] = Query(None),
    status: Optional[str] = Query(None),
    db: AsyncSession = Depends(get_db)
):
    """List campaigns with filtering and pagination"""
    query = select(Campaign)
    
    # Apply filters
    if campaign_type:
        query = query.where(Campaign.campaign_type == campaign_type)
    if platform:
        query = query.where(Campaign.platform == platform)
    if status:
        query = query.where(Campaign.status == status)
    
    # Apply pagination
    query = query.offset(skip).limit(limit).order_by(Campaign.created_at.desc())
    
    result = await db.execute(query)
    campaigns = result.scalars().all()
    
    return campaigns


@router.get("/{campaign_id}", response_model=CampaignResponse)
async def get_campaign(campaign_id: int, db: AsyncSession = Depends(get_db)):
    """Get a specific campaign by ID"""
    stmt = select(Campaign).where(Campaign.id == campaign_id)
    result = await db.execute(stmt)
    campaign = result.scalar_one_or_none()
    
    if not campaign:
        raise HTTPException(status_code=404, detail="Campaign not found")
    
    return campaign


@router.post("/", response_model=CampaignResponse)
async def create_campaign(
    campaign_data: CampaignCreate, 
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db)
):
    """Create a new campaign"""
    campaign = Campaign(
        name=campaign_data.name,
        description=campaign_data.description,
        campaign_type=campaign_data.campaign_type,
        platform=campaign_data.platform,
        external_campaign_id=campaign_data.external_campaign_id,
        configuration=campaign_data.configuration or {},
        target_criteria=campaign_data.target_criteria or {},
        scheduled_start=campaign_data.scheduled_start,
        scheduled_end=campaign_data.scheduled_end,
        budget=campaign_data.budget,
        created_at=datetime.utcnow()
    )
    
    db.add(campaign)
    await db.commit()
    await db.refresh(campaign)
    
    logger.info(f"Created new campaign: {campaign.name} (ID: {campaign.id})")
    
    # Schedule platform sync if needed
    if campaign.platform == "mailchimp":
        background_tasks.add_task(sync_mailchimp_campaign, campaign.id)
    elif campaign.platform == "hubspot":
        background_tasks.add_task(sync_hubspot_campaign, campaign.id)
    
    return campaign


@router.put("/{campaign_id}", response_model=CampaignResponse)
async def update_campaign(
    campaign_id: int, 
    campaign_update: CampaignUpdate, 
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db)
):
    """Update an existing campaign"""
    stmt = select(Campaign).where(Campaign.id == campaign_id)
    result = await db.execute(stmt)
    campaign = result.scalar_one_or_none()
    
    if not campaign:
        raise HTTPException(status_code=404, detail="Campaign not found")
    
    # Update fields
    update_data = campaign_update.dict(exclude_unset=True)
    for field, value in update_data.items():
        setattr(campaign, field, value)
    
    campaign.updated_at = datetime.utcnow()
    
    await db.commit()
    await db.refresh(campaign)
    
    logger.info(f"Updated campaign: {campaign.name} (ID: {campaign.id})")
    
    # Schedule platform sync if needed
    if campaign.platform == "mailchimp":
        background_tasks.add_task(sync_mailchimp_campaign, campaign.id)
    elif campaign.platform == "hubspot":
        background_tasks.add_task(sync_hubspot_campaign, campaign.id)
    
    return campaign


@router.delete("/{campaign_id}")
async def delete_campaign(campaign_id: int, db: AsyncSession = Depends(get_db)):
    """Delete a campaign (soft delete by setting is_active=False)"""
    stmt = select(Campaign).where(Campaign.id == campaign_id)
    result = await db.execute(stmt)
    campaign = result.scalar_one_or_none()
    
    if not campaign:
        raise HTTPException(status_code=404, detail="Campaign not found")
    
    campaign.is_active = False
    campaign.updated_at = datetime.utcnow()
    
    await db.commit()
    
    logger.info(f"Deleted campaign: {campaign.name} (ID: {campaign.id})")
    
    return {"message": "Campaign deleted successfully"}


@router.post("/{campaign_id}/start")
async def start_campaign(
    campaign_id: int, 
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db)
):
    """Start a campaign"""
    stmt = select(Campaign).where(Campaign.id == campaign_id)
    result = await db.execute(stmt)
    campaign = result.scalar_one_or_none()
    
    if not campaign:
        raise HTTPException(status_code=404, detail="Campaign not found")
    
    if campaign.status != "draft":
        raise HTTPException(
            status_code=400, 
            detail=f"Cannot start campaign in status: {campaign.status}"
        )
    
    campaign.status = "active"
    campaign.started_at = datetime.utcnow()
    campaign.updated_at = datetime.utcnow()
    
    await db.commit()
    
    # Execute campaign based on platform
    background_tasks.add_task(execute_campaign, campaign_id)
    
    logger.info(f"Started campaign: {campaign.name} (ID: {campaign.id})")
    
    return {"message": "Campaign started successfully"}


@router.post("/{campaign_id}/pause")
async def pause_campaign(campaign_id: int, db: AsyncSession = Depends(get_db)):
    """Pause a running campaign"""
    stmt = select(Campaign).where(Campaign.id == campaign_id)
    result = await db.execute(stmt)
    campaign = result.scalar_one_or_none()
    
    if not campaign:
        raise HTTPException(status_code=404, detail="Campaign not found")
    
    if campaign.status != "active":
        raise HTTPException(
            status_code=400, 
            detail=f"Cannot pause campaign in status: {campaign.status}"
        )
    
    campaign.status = "paused"
    campaign.updated_at = datetime.utcnow()
    
    await db.commit()
    
    logger.info(f"Paused campaign: {campaign.name} (ID: {campaign.id})")
    
    return {"message": "Campaign paused successfully"}


@router.post("/{campaign_id}/resume")
async def resume_campaign(
    campaign_id: int, 
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db)
):
    """Resume a paused campaign"""
    stmt = select(Campaign).where(Campaign.id == campaign_id)
    result = await db.execute(stmt)
    campaign = result.scalar_one_or_none()
    
    if not campaign:
        raise HTTPException(status_code=404, detail="Campaign not found")
    
    if campaign.status != "paused":
        raise HTTPException(
            status_code=400, 
            detail=f"Cannot resume campaign in status: {campaign.status}"
        )
    
    campaign.status = "active"
    campaign.updated_at = datetime.utcnow()
    
    await db.commit()
    
    # Resume campaign execution
    background_tasks.add_task(execute_campaign, campaign_id)
    
    logger.info(f"Resumed campaign: {campaign.name} (ID: {campaign.id})")
    
    return {"message": "Campaign resumed successfully"}


@router.post("/{campaign_id}/stop")
async def stop_campaign(campaign_id: int, db: AsyncSession = Depends(get_db)):
    """Stop a campaign"""
    stmt = select(Campaign).where(Campaign.id == campaign_id)
    result = await db.execute(stmt)
    campaign = result.scalar_one_or_none()
    
    if not campaign:
        raise HTTPException(status_code=404, detail="Campaign not found")
    
    if campaign.status not in ["active", "paused"]:
        raise HTTPException(
            status_code=400, 
            detail=f"Cannot stop campaign in status: {campaign.status}"
        )
    
    campaign.status = "completed"
    campaign.completed_at = datetime.utcnow()
    campaign.updated_at = datetime.utcnow()
    
    await db.commit()
    
    logger.info(f"Stopped campaign: {campaign.name} (ID: {campaign.id})")
    
    return {"message": "Campaign stopped successfully"}


@router.get("/{campaign_id}/analytics")
async def get_campaign_analytics(campaign_id: int, db: AsyncSession = Depends(get_db)):
    """Get analytics for a specific campaign"""
    stmt = select(Campaign).where(Campaign.id == campaign_id)
    result = await db.execute(stmt)
    campaign = result.scalar_one_or_none()
    
    if not campaign:
        raise HTTPException(status_code=404, detail="Campaign not found")
    
    # Get activity statistics
    activities_stmt = select(CampaignActivity).where(
        CampaignActivity.campaign_id == campaign_id
    )
    activities_result = await db.execute(activities_stmt)
    activities = activities_result.scalars().all()
    
    # Calculate metrics
    activity_counts = {}
    for activity in activities:
        activity_type = activity.activity_type
        activity_counts[activity_type] = activity_counts.get(activity_type, 0) + 1
    
    # Calculate rates
    sent = activity_counts.get('sent', 0)
    delivered = activity_counts.get('delivered', 0)
    opened = activity_counts.get('opened', 0)
    clicked = activity_counts.get('clicked', 0)
    converted = activity_counts.get('converted', 0)
    
    delivery_rate = (delivered / sent * 100) if sent > 0 else 0
    open_rate = (opened / delivered * 100) if delivered > 0 else 0
    click_rate = (clicked / opened * 100) if opened > 0 else 0
    conversion_rate = (converted / sent * 100) if sent > 0 else 0
    
    # Get recent activities
    recent_activities_stmt = select(CampaignActivity).where(
        CampaignActivity.campaign_id == campaign_id
    ).order_by(CampaignActivity.created_at.desc()).limit(10)
    
    recent_activities_result = await db.execute(recent_activities_stmt)
    recent_activities = recent_activities_result.scalars().all()
    
    return {
        "campaign_id": campaign_id,
        "campaign_name": campaign.name,
        "status": campaign.status,
        "metrics": {
            "sent": sent,
            "delivered": delivered,
            "opened": opened,
            "clicked": clicked,
            "converted": converted,
            "bounced": activity_counts.get('bounced', 0),
            "unsubscribed": activity_counts.get('unsubscribed', 0)
        },
        "rates": {
            "delivery_rate": round(delivery_rate, 2),
            "open_rate": round(open_rate, 2),
            "click_rate": round(click_rate, 2),
            "conversion_rate": round(conversion_rate, 2)
        },
        "recent_activities": [
            {
                "id": activity.id,
                "lead_id": activity.lead_id,
                "activity_type": activity.activity_type,
                "activity_data": activity.activity_data,
                "created_at": activity.created_at
            }
            for activity in recent_activities
        ]
    }


@router.get("/{campaign_id}/activities")
async def list_campaign_activities(
    campaign_id: int,
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=1000),
    activity_type: Optional[str] = Query(None),
    db: AsyncSession = Depends(get_db)
):
    """List activities for a specific campaign"""
    # Verify campaign exists
    campaign_stmt = select(Campaign).where(Campaign.id == campaign_id)
    campaign_result = await db.execute(campaign_stmt)
    campaign = campaign_result.scalar_one_or_none()
    
    if not campaign:
        raise HTTPException(status_code=404, detail="Campaign not found")
    
    # Query activities
    query = select(CampaignActivity).where(CampaignActivity.campaign_id == campaign_id)
    
    if activity_type:
        query = query.where(CampaignActivity.activity_type == activity_type)
    
    query = query.offset(skip).limit(limit).order_by(CampaignActivity.created_at.desc())
    
    result = await db.execute(query)
    activities = result.scalars().all()
    
    return {
        "campaign_id": campaign_id,
        "activities": [
            {
                "id": activity.id,
                "lead_id": activity.lead_id,
                "activity_type": activity.activity_type,
                "activity_data": activity.activity_data,
                "platform": activity.platform,
                "external_activity_id": activity.external_activity_id,
                "created_at": activity.created_at,
                "activity_timestamp": activity.activity_timestamp
            }
            for activity in activities
        ]
    }


@router.post("/{campaign_id}/sync")
async def sync_campaign(
    campaign_id: int, 
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db)
):
    """Sync campaign data with external platform"""
    stmt = select(Campaign).where(Campaign.id == campaign_id)
    result = await db.execute(stmt)
    campaign = result.scalar_one_or_none()
    
    if not campaign:
        raise HTTPException(status_code=404, detail="Campaign not found")
    
    if campaign.platform == "mailchimp":
        background_tasks.add_task(sync_mailchimp_campaign, campaign_id)
    elif campaign.platform == "hubspot":
        background_tasks.add_task(sync_hubspot_campaign, campaign_id)
    else:
        raise HTTPException(
            status_code=400, 
            detail=f"Sync not supported for platform: {campaign.platform}"
        )
    
    return {"message": f"Sync scheduled for {campaign.platform} campaign"}


# Background task functions
async def sync_mailchimp_campaign(campaign_id: int):
    """Sync campaign with Mailchimp"""
    try:
        # Implementation would sync campaign data with Mailchimp
        logger.info(f"Mailchimp sync scheduled for campaign {campaign_id}")
    except Exception as e:
        logger.error(f"Mailchimp sync error for campaign {campaign_id}: {e}")


async def sync_hubspot_campaign(campaign_id: int):
    """Sync campaign with HubSpot"""
    try:
        # Implementation would sync campaign data with HubSpot
        logger.info(f"HubSpot sync scheduled for campaign {campaign_id}")
    except Exception as e:
        logger.error(f"HubSpot sync error for campaign {campaign_id}: {e}")


async def execute_campaign(campaign_id: int):
    """Execute campaign logic"""
    try:
        # Implementation would execute the campaign based on its configuration
        logger.info(f"Campaign execution scheduled for campaign {campaign_id}")
    except Exception as e:
        logger.error(f"Campaign execution error for campaign {campaign_id}: {e}")