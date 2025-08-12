from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func
from typing import Optional
from datetime import datetime, timedelta
from app.core.database import get_db
from app.models.lead import Lead
from app.models.workflow import Workflow, WorkflowExecution
from app.models.campaign import Campaign, CampaignActivity
from app.api.schemas import AnalyticsResponse
from loguru import logger

router = APIRouter()


@router.get("/dashboard", response_model=AnalyticsResponse)
async def get_dashboard_analytics(
    days: int = Query(30, ge=1, le=365),
    db: AsyncSession = Depends(get_db)
):
    """Get dashboard analytics for the specified time period"""
    cutoff_date = datetime.utcnow() - timedelta(days=days)
    
    # Total leads
    total_leads_stmt = select(func.count(Lead.id)).where(Lead.is_active == True)
    total_leads_result = await db.execute(total_leads_stmt)
    total_leads = total_leads_result.scalar()
    
    # Active workflows
    active_workflows_stmt = select(func.count(Workflow.id)).where(Workflow.is_active == True)
    active_workflows_result = await db.execute(active_workflows_stmt)
    active_workflows = active_workflows_result.scalar()
    
    # Workflow executions in time period
    total_executions_stmt = select(func.count(WorkflowExecution.id)).where(
        WorkflowExecution.created_at >= cutoff_date
    )
    total_executions_result = await db.execute(total_executions_stmt)
    total_executions = total_executions_result.scalar()
    
    successful_executions_stmt = select(func.count(WorkflowExecution.id)).where(
        WorkflowExecution.created_at >= cutoff_date,
        WorkflowExecution.status == "completed"
    )
    successful_executions_result = await db.execute(successful_executions_stmt)
    successful_executions = successful_executions_result.scalar()
    
    failed_executions_stmt = select(func.count(WorkflowExecution.id)).where(
        WorkflowExecution.created_at >= cutoff_date,
        WorkflowExecution.status == "failed"
    )
    failed_executions_result = await db.execute(failed_executions_stmt)
    failed_executions = failed_executions_result.scalar()
    
    # Average lead score
    avg_score_stmt = select(func.avg(Lead.score)).where(Lead.is_active == True)
    avg_score_result = await db.execute(avg_score_stmt)
    average_lead_score = avg_score_result.scalar() or 0.0
    
    # Leads by lifecycle stage
    lifecycle_stmt = select(
        Lead.lifecycle_stage,
        func.count(Lead.id)
    ).where(Lead.is_active == True).group_by(Lead.lifecycle_stage)
    
    lifecycle_result = await db.execute(lifecycle_stmt)
    lifecycle_data = lifecycle_result.all()
    leads_by_lifecycle_stage = {stage: count for stage, count in lifecycle_data}
    
    # Recent activities
    recent_activities_stmt = select(CampaignActivity).where(
        CampaignActivity.created_at >= cutoff_date
    ).order_by(CampaignActivity.created_at.desc()).limit(10)
    
    recent_activities_result = await db.execute(recent_activities_stmt)
    recent_activities_data = recent_activities_result.scalars().all()
    
    recent_activities = [
        {
            "id": activity.id,
            "campaign_id": activity.campaign_id,
            "lead_id": activity.lead_id,
            "activity_type": activity.activity_type,
            "platform": activity.platform,
            "created_at": activity.created_at
        }
        for activity in recent_activities_data
    ]
    
    return AnalyticsResponse(
        total_leads=total_leads,
        active_workflows=active_workflows,
        total_executions=total_executions,
        successful_executions=successful_executions,
        failed_executions=failed_executions,
        average_lead_score=round(average_lead_score, 2),
        leads_by_lifecycle_stage=leads_by_lifecycle_stage,
        recent_activities=recent_activities
    )


@router.get("/workflows")
async def get_workflow_analytics(
    days: int = Query(30, ge=1, le=365),
    workflow_id: Optional[int] = Query(None),
    db: AsyncSession = Depends(get_db)
):
    """Get workflow performance analytics"""
    cutoff_date = datetime.utcnow() - timedelta(days=days)
    
    # Base query
    base_query = select(WorkflowExecution).where(
        WorkflowExecution.created_at >= cutoff_date
    )
    
    if workflow_id:
        base_query = base_query.where(WorkflowExecution.workflow_id == workflow_id)
    
    # Execution counts by status
    status_counts_stmt = select(
        WorkflowExecution.status,
        func.count(WorkflowExecution.id)
    ).where(
        WorkflowExecution.created_at >= cutoff_date
    )
    
    if workflow_id:
        status_counts_stmt = status_counts_stmt.where(
            WorkflowExecution.workflow_id == workflow_id
        )
    
    status_counts_stmt = status_counts_stmt.group_by(WorkflowExecution.status)
    
    status_counts_result = await db.execute(status_counts_stmt)
    status_counts_data = status_counts_result.all()
    status_counts = {status: count for status, count in status_counts_data}
    
    # Workflow performance by workflow
    workflow_performance_stmt = select(
        Workflow.id,
        Workflow.name,
        func.count(WorkflowExecution.id).label('total_executions'),
        func.sum(func.case((WorkflowExecution.status == 'completed', 1), else_=0)).label('successful'),
        func.sum(func.case((WorkflowExecution.status == 'failed', 1), else_=0)).label('failed'),
        func.avg(
            func.extract('epoch', WorkflowExecution.completed_at - WorkflowExecution.started_at)
        ).label('avg_duration_seconds')
    ).select_from(
        Workflow
    ).join(
        WorkflowExecution
    ).where(
        WorkflowExecution.created_at >= cutoff_date,
        WorkflowExecution.completed_at.isnot(None),
        WorkflowExecution.started_at.isnot(None)
    )
    
    if workflow_id:
        workflow_performance_stmt = workflow_performance_stmt.where(Workflow.id == workflow_id)
    
    workflow_performance_stmt = workflow_performance_stmt.group_by(
        Workflow.id, Workflow.name
    ).order_by(func.count(WorkflowExecution.id).desc())
    
    workflow_performance_result = await db.execute(workflow_performance_stmt)
    workflow_performance_data = workflow_performance_result.all()
    
    workflow_performance = []
    for row in workflow_performance_data:
        success_rate = (row.successful / row.total_executions * 100) if row.total_executions > 0 else 0
        avg_duration = row.avg_duration_seconds or 0
        
        workflow_performance.append({
            "workflow_id": row.id,
            "workflow_name": row.name,
            "total_executions": row.total_executions,
            "successful_executions": row.successful,
            "failed_executions": row.failed,
            "success_rate": round(success_rate, 2),
            "average_duration_seconds": round(avg_duration, 2)
        })
    
    # Daily execution trends
    daily_trends_stmt = select(
        func.date(WorkflowExecution.created_at).label('date'),
        func.count(WorkflowExecution.id).label('executions'),
        func.sum(func.case((WorkflowExecution.status == 'completed', 1), else_=0)).label('successful'),
        func.sum(func.case((WorkflowExecution.status == 'failed', 1), else_=0)).label('failed')
    ).where(
        WorkflowExecution.created_at >= cutoff_date
    )
    
    if workflow_id:
        daily_trends_stmt = daily_trends_stmt.where(WorkflowExecution.workflow_id == workflow_id)
    
    daily_trends_stmt = daily_trends_stmt.group_by(
        func.date(WorkflowExecution.created_at)
    ).order_by(func.date(WorkflowExecution.created_at))
    
    daily_trends_result = await db.execute(daily_trends_stmt)
    daily_trends_data = daily_trends_result.all()
    
    daily_trends = [
        {
            "date": row.date.isoformat(),
            "total_executions": row.executions,
            "successful_executions": row.successful,
            "failed_executions": row.failed
        }
        for row in daily_trends_data
    ]
    
    return {
        "time_period_days": days,
        "workflow_id": workflow_id,
        "status_counts": status_counts,
        "workflow_performance": workflow_performance,
        "daily_trends": daily_trends
    }


@router.get("/leads")
async def get_lead_analytics(
    days: int = Query(30, ge=1, le=365),
    db: AsyncSession = Depends(get_db)
):
    """Get lead analytics and trends"""
    cutoff_date = datetime.utcnow() - timedelta(days=days)
    
    # Lead creation trends
    lead_trends_stmt = select(
        func.date(Lead.created_at).label('date'),
        func.count(Lead.id).label('new_leads')
    ).where(
        Lead.created_at >= cutoff_date
    ).group_by(
        func.date(Lead.created_at)
    ).order_by(func.date(Lead.created_at))
    
    lead_trends_result = await db.execute(lead_trends_stmt)
    lead_trends_data = lead_trends_result.all()
    
    lead_creation_trends = [
        {
            "date": row.date.isoformat(),
            "new_leads": row.new_leads
        }
        for row in lead_trends_data
    ]
    
    # Score distribution
    score_distribution_stmt = select(
        func.case(
            (Lead.score < 20, '0-19'),
            (Lead.score < 40, '20-39'),
            (Lead.score < 60, '40-59'),
            (Lead.score < 80, '60-79'),
            else_='80+'
        ).label('score_range'),
        func.count(Lead.id).label('count')
    ).where(
        Lead.is_active == True
    ).group_by('score_range')
    
    score_distribution_result = await db.execute(score_distribution_stmt)
    score_distribution_data = score_distribution_result.all()
    
    score_distribution = {range_name: count for range_name, count in score_distribution_data}
    
    # Source breakdown
    source_breakdown_stmt = select(
        Lead.source,
        func.count(Lead.id).label('count')
    ).where(
        Lead.is_active == True,
        Lead.source.isnot(None)
    ).group_by(Lead.source).order_by(func.count(Lead.id).desc())
    
    source_breakdown_result = await db.execute(source_breakdown_stmt)
    source_breakdown_data = source_breakdown_result.all()
    
    source_breakdown = {source: count for source, count in source_breakdown_data}
    
    # Top performing tags
    # Note: This is simplified - in a real implementation you'd need to handle JSON array queries
    top_tags_stmt = select(
        Lead.tags,
        func.count(Lead.id).label('count'),
        func.avg(Lead.score).label('avg_score')
    ).where(
        Lead.is_active == True,
        Lead.tags.isnot(None)
    ).group_by(Lead.tags).order_by(func.avg(Lead.score).desc()).limit(10)
    
    top_tags_result = await db.execute(top_tags_stmt)
    top_tags_data = top_tags_result.all()
    
    # Activity levels
    high_activity_leads_stmt = select(func.count(Lead.id)).where(
        Lead.is_active == True,
        Lead.last_activity_at >= datetime.utcnow() - timedelta(days=7)
    )
    high_activity_result = await db.execute(high_activity_leads_stmt)
    high_activity_leads = high_activity_result.scalar()
    
    medium_activity_leads_stmt = select(func.count(Lead.id)).where(
        Lead.is_active == True,
        Lead.last_activity_at >= datetime.utcnow() - timedelta(days=30),
        Lead.last_activity_at < datetime.utcnow() - timedelta(days=7)
    )
    medium_activity_result = await db.execute(medium_activity_leads_stmt)
    medium_activity_leads = medium_activity_result.scalar()
    
    low_activity_leads_stmt = select(func.count(Lead.id)).where(
        Lead.is_active == True,
        (Lead.last_activity_at < datetime.utcnow() - timedelta(days=30)) | 
        (Lead.last_activity_at.is_(None))
    )
    low_activity_result = await db.execute(low_activity_leads_stmt)
    low_activity_leads = low_activity_result.scalar()
    
    return {
        "time_period_days": days,
        "lead_creation_trends": lead_creation_trends,
        "score_distribution": score_distribution,
        "source_breakdown": source_breakdown,
        "activity_levels": {
            "high_activity": high_activity_leads,  # Active in last 7 days
            "medium_activity": medium_activity_leads,  # Active 7-30 days ago
            "low_activity": low_activity_leads  # No activity in 30+ days
        }
    }


@router.get("/campaigns")
async def get_campaign_analytics(
    days: int = Query(30, ge=1, le=365),
    platform: Optional[str] = Query(None),
    db: AsyncSession = Depends(get_db)
):
    """Get campaign performance analytics"""
    cutoff_date = datetime.utcnow() - timedelta(days=days)
    
    # Base campaign query
    campaign_query = select(Campaign).where(
        Campaign.created_at >= cutoff_date
    )
    
    if platform:
        campaign_query = campaign_query.where(Campaign.platform == platform)
    
    campaign_result = await db.execute(campaign_query)
    campaigns = campaign_result.scalars().all()
    
    # Calculate metrics for each campaign
    campaign_performance = []
    for campaign in campaigns:
        # Get activities for this campaign
        activities_stmt = select(CampaignActivity).where(
            CampaignActivity.campaign_id == campaign.id,
            CampaignActivity.created_at >= cutoff_date
        )
        activities_result = await db.execute(activities_stmt)
        activities = activities_result.scalars().all()
        
        # Count activity types
        activity_counts = {}
        for activity in activities:
            activity_type = activity.activity_type
            activity_counts[activity_type] = activity_counts.get(activity_type, 0) + 1
        
        sent = activity_counts.get('sent', 0)
        delivered = activity_counts.get('delivered', 0)
        opened = activity_counts.get('opened', 0)
        clicked = activity_counts.get('clicked', 0)
        converted = activity_counts.get('converted', 0)
        
        # Calculate rates
        delivery_rate = (delivered / sent * 100) if sent > 0 else 0
        open_rate = (opened / delivered * 100) if delivered > 0 else 0
        click_rate = (clicked / opened * 100) if opened > 0 else 0
        conversion_rate = (converted / sent * 100) if sent > 0 else 0
        
        campaign_performance.append({
            "campaign_id": campaign.id,
            "campaign_name": campaign.name,
            "platform": campaign.platform,
            "campaign_type": campaign.campaign_type,
            "status": campaign.status,
            "metrics": {
                "sent": sent,
                "delivered": delivered,
                "opened": opened,
                "clicked": clicked,
                "converted": converted
            },
            "rates": {
                "delivery_rate": round(delivery_rate, 2),
                "open_rate": round(open_rate, 2),
                "click_rate": round(click_rate, 2),
                "conversion_rate": round(conversion_rate, 2)
            },
            "created_at": campaign.created_at,
            "started_at": campaign.started_at
        })
    
    # Platform summary
    platform_summary = {}
    if not platform:  # Only calculate if not filtered by platform
        platform_stmt = select(
            Campaign.platform,
            func.count(Campaign.id).label('campaign_count'),
            func.avg(Campaign.total_sent).label('avg_sent'),
            func.avg(Campaign.open_rate).label('avg_open_rate'),
            func.avg(Campaign.conversion_rate).label('avg_conversion_rate')
        ).where(
            Campaign.created_at >= cutoff_date
        ).group_by(Campaign.platform)
        
        platform_result = await db.execute(platform_stmt)
        platform_data = platform_result.all()
        
        for row in platform_data:
            platform_summary[row.platform] = {
                "campaign_count": row.campaign_count,
                "average_sent": round(row.avg_sent or 0, 2),
                "average_open_rate": round(row.avg_open_rate or 0, 2),
                "average_conversion_rate": round(row.avg_conversion_rate or 0, 2)
            }
    
    return {
        "time_period_days": days,
        "platform_filter": platform,
        "campaign_performance": campaign_performance,
        "platform_summary": platform_summary
    }