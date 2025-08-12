from fastapi import APIRouter, Depends, HTTPException, Query, BackgroundTasks
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func
from typing import List, Optional
from app.core.database import get_db
from app.models.workflow import Workflow, WorkflowExecution, WorkflowStepExecution
from app.api.schemas import (
    WorkflowCreate, WorkflowUpdate, WorkflowResponse, 
    WorkflowExecutionResponse, TriggerWorkflowRequest, ErrorResponse
)
from app.services.workflow_engine import workflow_engine, ActionType, TriggerType
from app.workers.workflow_worker import workflow_worker
from datetime import datetime
from loguru import logger

router = APIRouter()


@router.get("/", response_model=List[WorkflowResponse])
async def list_workflows(
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=1000),
    is_active: Optional[bool] = Query(None),
    trigger_type: Optional[str] = Query(None),
    db: AsyncSession = Depends(get_db)
):
    """List workflows with filtering and pagination"""
    query = select(Workflow)
    
    # Apply filters
    if is_active is not None:
        query = query.where(Workflow.is_active == is_active)
    if trigger_type:
        query = query.where(Workflow.trigger_type == trigger_type)
    
    # Apply pagination
    query = query.offset(skip).limit(limit).order_by(Workflow.created_at.desc())
    
    result = await db.execute(query)
    workflows = result.scalars().all()
    
    return workflows


@router.get("/{workflow_id}", response_model=WorkflowResponse)
async def get_workflow(workflow_id: int, db: AsyncSession = Depends(get_db)):
    """Get a specific workflow by ID"""
    stmt = select(Workflow).where(Workflow.id == workflow_id)
    result = await db.execute(stmt)
    workflow = result.scalar_one_or_none()
    
    if not workflow:
        raise HTTPException(status_code=404, detail="Workflow not found")
    
    return workflow


@router.post("/", response_model=WorkflowResponse)
async def create_workflow(
    workflow_data: WorkflowCreate, 
    db: AsyncSession = Depends(get_db)
):
    """Create a new workflow"""
    # Validate trigger type
    try:
        TriggerType(workflow_data.trigger_type)
    except ValueError:
        raise HTTPException(
            status_code=400, 
            detail=f"Invalid trigger type: {workflow_data.trigger_type}"
        )
    
    # Validate action types in steps
    for i, step in enumerate(workflow_data.steps):
        try:
            ActionType(step.action_type)
        except ValueError:
            raise HTTPException(
                status_code=400, 
                detail=f"Invalid action type '{step.action_type}' in step {i}"
            )
    
    # Convert steps to JSON format
    steps_json = [
        {
            "action_type": step.action_type,
            "config": step.config,
            "condition": step.condition
        }
        for step in workflow_data.steps
    ]
    
    # Create workflow
    workflow = Workflow(
        name=workflow_data.name,
        description=workflow_data.description,
        trigger_type=workflow_data.trigger_type,
        trigger_config=workflow_data.trigger_config,
        steps=steps_json,
        is_active=workflow_data.is_active,
        max_retries=workflow_data.max_retries,
        retry_delay=workflow_data.retry_delay,
        created_at=datetime.utcnow()
    )
    
    db.add(workflow)
    await db.commit()
    await db.refresh(workflow)
    
    logger.info(f"Created new workflow: {workflow.name} (ID: {workflow.id})")
    
    return workflow


@router.put("/{workflow_id}", response_model=WorkflowResponse)
async def update_workflow(
    workflow_id: int, 
    workflow_update: WorkflowUpdate, 
    db: AsyncSession = Depends(get_db)
):
    """Update an existing workflow"""
    stmt = select(Workflow).where(Workflow.id == workflow_id)
    result = await db.execute(stmt)
    workflow = result.scalar_one_or_none()
    
    if not workflow:
        raise HTTPException(status_code=404, detail="Workflow not found")
    
    # Validate steps if provided
    if workflow_update.steps:
        for i, step in enumerate(workflow_update.steps):
            try:
                ActionType(step.action_type)
            except ValueError:
                raise HTTPException(
                    status_code=400, 
                    detail=f"Invalid action type '{step.action_type}' in step {i}"
                )
        
        # Convert steps to JSON format
        steps_json = [
            {
                "action_type": step.action_type,
                "config": step.config,
                "condition": step.condition
            }
            for step in workflow_update.steps
        ]
        workflow.steps = steps_json
    
    # Update other fields
    update_data = workflow_update.dict(exclude_unset=True, exclude={"steps"})
    for field, value in update_data.items():
        setattr(workflow, field, value)
    
    workflow.updated_at = datetime.utcnow()
    
    await db.commit()
    await db.refresh(workflow)
    
    logger.info(f"Updated workflow: {workflow.name} (ID: {workflow.id})")
    
    return workflow


@router.delete("/{workflow_id}")
async def delete_workflow(workflow_id: int, db: AsyncSession = Depends(get_db)):
    """Delete a workflow (soft delete by setting is_active=False)"""
    stmt = select(Workflow).where(Workflow.id == workflow_id)
    result = await db.execute(stmt)
    workflow = result.scalar_one_or_none()
    
    if not workflow:
        raise HTTPException(status_code=404, detail="Workflow not found")
    
    workflow.is_active = False
    workflow.updated_at = datetime.utcnow()
    
    await db.commit()
    
    logger.info(f"Deleted workflow: {workflow.name} (ID: {workflow.id})")
    
    return {"message": "Workflow deleted successfully"}


@router.post("/{workflow_id}/activate")
async def activate_workflow(workflow_id: int, db: AsyncSession = Depends(get_db)):
    """Activate a workflow"""
    stmt = select(Workflow).where(Workflow.id == workflow_id)
    result = await db.execute(stmt)
    workflow = result.scalar_one_or_none()
    
    if not workflow:
        raise HTTPException(status_code=404, detail="Workflow not found")
    
    workflow.is_active = True
    workflow.updated_at = datetime.utcnow()
    
    await db.commit()
    
    logger.info(f"Activated workflow: {workflow.name} (ID: {workflow.id})")
    
    return {"message": "Workflow activated successfully"}


@router.post("/{workflow_id}/deactivate")
async def deactivate_workflow(workflow_id: int, db: AsyncSession = Depends(get_db)):
    """Deactivate a workflow"""
    stmt = select(Workflow).where(Workflow.id == workflow_id)
    result = await db.execute(stmt)
    workflow = result.scalar_one_or_none()
    
    if not workflow:
        raise HTTPException(status_code=404, detail="Workflow not found")
    
    workflow.is_active = False
    workflow.updated_at = datetime.utcnow()
    
    await db.commit()
    
    logger.info(f"Deactivated workflow: {workflow.name} (ID: {workflow.id})")
    
    return {"message": "Workflow deactivated successfully"}


@router.post("/trigger", response_model=dict)
async def trigger_workflow(
    trigger_request: TriggerWorkflowRequest,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db)
):
    """Manually trigger workflows for a lead"""
    # Validate trigger type
    try:
        TriggerType(trigger_request.trigger_type)
    except ValueError:
        raise HTTPException(
            status_code=400, 
            detail=f"Invalid trigger type: {trigger_request.trigger_type}"
        )
    
    # Verify lead exists
    from app.models.lead import Lead
    stmt = select(Lead).where(Lead.id == trigger_request.lead_id)
    result = await db.execute(stmt)
    lead = result.scalar_one_or_none()
    
    if not lead:
        raise HTTPException(status_code=404, detail="Lead not found")
    
    # Add manual trigger context
    context = trigger_request.context or {}
    context.update({
        "manual_trigger": True,
        "timestamp": datetime.utcnow().isoformat()
    })
    
    # Schedule workflow trigger
    background_tasks.add_task(
        trigger_workflows_for_lead,
        trigger_request.trigger_type,
        trigger_request.lead_id,
        context
    )
    
    return {
        "message": f"Workflows triggered for lead {trigger_request.lead_id}",
        "trigger_type": trigger_request.trigger_type
    }


@router.get("/{workflow_id}/executions", response_model=List[WorkflowExecutionResponse])
async def list_workflow_executions(
    workflow_id: int,
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=1000),
    status: Optional[str] = Query(None),
    db: AsyncSession = Depends(get_db)
):
    """List executions for a specific workflow"""
    # Verify workflow exists
    workflow_stmt = select(Workflow).where(Workflow.id == workflow_id)
    workflow_result = await db.execute(workflow_stmt)
    workflow = workflow_result.scalar_one_or_none()
    
    if not workflow:
        raise HTTPException(status_code=404, detail="Workflow not found")
    
    # Query executions
    query = select(WorkflowExecution).where(WorkflowExecution.workflow_id == workflow_id)
    
    if status:
        query = query.where(WorkflowExecution.status == status)
    
    query = query.offset(skip).limit(limit).order_by(WorkflowExecution.created_at.desc())
    
    result = await db.execute(query)
    executions = result.scalars().all()
    
    return executions


@router.get("/executions/{execution_id}", response_model=WorkflowExecutionResponse)
async def get_workflow_execution(execution_id: int, db: AsyncSession = Depends(get_db)):
    """Get details of a specific workflow execution"""
    stmt = select(WorkflowExecution).where(WorkflowExecution.id == execution_id)
    result = await db.execute(stmt)
    execution = result.scalar_one_or_none()
    
    if not execution:
        raise HTTPException(status_code=404, detail="Workflow execution not found")
    
    return execution


@router.get("/executions/{execution_id}/steps")
async def get_workflow_execution_steps(execution_id: int, db: AsyncSession = Depends(get_db)):
    """Get step details for a workflow execution"""
    # Verify execution exists
    execution_stmt = select(WorkflowExecution).where(WorkflowExecution.id == execution_id)
    execution_result = await db.execute(execution_stmt)
    execution = execution_result.scalar_one_or_none()
    
    if not execution:
        raise HTTPException(status_code=404, detail="Workflow execution not found")
    
    # Get steps
    steps_stmt = select(WorkflowStepExecution).where(
        WorkflowStepExecution.execution_id == execution_id
    ).order_by(WorkflowStepExecution.step_index)
    
    steps_result = await db.execute(steps_stmt)
    steps = steps_result.scalars().all()
    
    return {
        "execution_id": execution_id,
        "workflow_id": execution.workflow_id,
        "lead_id": execution.lead_id,
        "status": execution.status,
        "steps": [
            {
                "id": step.id,
                "step_index": step.step_index,
                "action_type": step.action_type,
                "action_config": step.action_config,
                "status": step.status,
                "input_data": step.input_data,
                "output_data": step.output_data,
                "error_message": step.error_message,
                "retry_count": step.retry_count,
                "created_at": step.created_at,
                "started_at": step.started_at,
                "completed_at": step.completed_at
            }
            for step in steps
        ]
    }


@router.post("/executions/{execution_id}/cancel")
async def cancel_workflow_execution(execution_id: int, db: AsyncSession = Depends(get_db)):
    """Cancel a running workflow execution"""
    stmt = select(WorkflowExecution).where(WorkflowExecution.id == execution_id)
    result = await db.execute(stmt)
    execution = result.scalar_one_or_none()
    
    if not execution:
        raise HTTPException(status_code=404, detail="Workflow execution not found")
    
    if execution.status not in ["pending", "running"]:
        raise HTTPException(
            status_code=400, 
            detail=f"Cannot cancel execution in status: {execution.status}"
        )
    
    execution.status = "cancelled"
    execution.completed_at = datetime.utcnow()
    
    await db.commit()
    
    logger.info(f"Cancelled workflow execution: {execution_id}")
    
    return {"message": "Workflow execution cancelled successfully"}


@router.post("/executions/{execution_id}/retry")
async def retry_workflow_execution(
    execution_id: int, 
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db)
):
    """Retry a failed workflow execution"""
    stmt = select(WorkflowExecution).where(WorkflowExecution.id == execution_id)
    result = await db.execute(stmt)
    execution = result.scalar_one_or_none()
    
    if not execution:
        raise HTTPException(status_code=404, detail="Workflow execution not found")
    
    if execution.status != "failed":
        raise HTTPException(
            status_code=400, 
            detail=f"Cannot retry execution in status: {execution.status}"
        )
    
    # Reset execution status
    execution.status = "pending"
    execution.error_message = None
    execution.started_at = None
    execution.completed_at = None
    execution.retry_count += 1
    
    await db.commit()
    
    # Schedule execution
    background_tasks.add_task(schedule_workflow_execution, execution_id)
    
    logger.info(f"Scheduled retry for workflow execution: {execution_id}")
    
    return {"message": "Workflow execution retry scheduled"}


@router.get("/templates", response_model=List[WorkflowResponse])
async def list_workflow_templates(db: AsyncSession = Depends(get_db)):
    """List workflow templates"""
    stmt = select(Workflow).where(Workflow.is_template == True)
    result = await db.execute(stmt)
    templates = result.scalars().all()
    
    return templates


@router.post("/{workflow_id}/clone", response_model=WorkflowResponse)
async def clone_workflow(workflow_id: int, name: str, db: AsyncSession = Depends(get_db)):
    """Clone an existing workflow"""
    stmt = select(Workflow).where(Workflow.id == workflow_id)
    result = await db.execute(stmt)
    workflow = result.scalar_one_or_none()
    
    if not workflow:
        raise HTTPException(status_code=404, detail="Workflow not found")
    
    # Create cloned workflow
    cloned_workflow = Workflow(
        name=name,
        description=f"Clone of: {workflow.description or workflow.name}",
        trigger_type=workflow.trigger_type,
        trigger_config=workflow.trigger_config,
        steps=workflow.steps,
        is_active=False,  # Start deactivated
        max_retries=workflow.max_retries,
        retry_delay=workflow.retry_delay,
        created_at=datetime.utcnow()
    )
    
    db.add(cloned_workflow)
    await db.commit()
    await db.refresh(cloned_workflow)
    
    logger.info(f"Cloned workflow {workflow_id} as: {name} (ID: {cloned_workflow.id})")
    
    return cloned_workflow


@router.get("/action-types")
async def list_action_types():
    """List available action types"""
    return {
        "action_types": [
            {
                "name": action_type.value,
                "description": action_type.name.replace("_", " ").title()
            }
            for action_type in ActionType
        ]
    }


@router.get("/trigger-types")
async def list_trigger_types():
    """List available trigger types"""
    return {
        "trigger_types": [
            {
                "name": trigger_type.value,
                "description": trigger_type.name.replace("_", " ").title()
            }
            for trigger_type in TriggerType
        ]
    }


# Background task functions
async def trigger_workflows_for_lead(trigger_type: str, lead_id: int, context: dict):
    """Trigger workflows for a lead"""
    await workflow_worker.schedule_workflow_trigger(trigger_type, lead_id, context)


async def schedule_workflow_execution(execution_id: int):
    """Schedule workflow execution"""
    await workflow_worker.schedule_workflow_execution(execution_id)