import asyncio
from arq import create_pool
from arq.connections import RedisSettings
from typing import Dict, Any
from datetime import datetime, timedelta
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.config import settings
from app.core.database import AsyncSessionLocal
from app.services.workflow_engine import workflow_engine
from app.services.lead_scoring import scoring_engine
from app.models.lead import Lead
from app.models.workflow import WorkflowExecution
from sqlalchemy import select
from loguru import logger
from tenacity import retry, stop_after_attempt, wait_exponential, retry_if_exception_type


class WorkflowWorkerError(Exception):
    pass


class WorkflowWorker:
    def __init__(self):
        self.redis_settings = RedisSettings.from_dsn(settings.redis_url)
        self.pool = None
    
    async def startup(self):
        """Initialize the worker"""
        self.pool = await create_pool(self.redis_settings)
        logger.info("Workflow worker started")
    
    async def shutdown(self):
        """Cleanup resources"""
        if self.pool:
            self.pool.close()
            await self.pool.wait_closed()
        logger.info("Workflow worker stopped")
    
    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=4, max=10),
        retry=retry_if_exception_type((ConnectionError, TimeoutError))
    )
    async def execute_workflow_task(self, ctx: Dict, execution_id: int):
        """Execute a workflow with retry logic and failure isolation"""
        async with AsyncSessionLocal() as db:
            try:
                logger.info(f"Starting workflow execution task: {execution_id}")
                
                # Get execution details
                stmt = select(WorkflowExecution).where(WorkflowExecution.id == execution_id)
                result = await db.execute(stmt)
                execution = result.scalar_one_or_none()
                
                if not execution:
                    raise WorkflowWorkerError(f"Workflow execution {execution_id} not found")
                
                if execution.status not in ["pending", "running"]:
                    logger.warning(f"Workflow execution {execution_id} is not in executable state: {execution.status}")
                    return
                
                # Execute with isolation - each execution is independent
                try:
                    await workflow_engine._execute_workflow(execution_id, db)
                    logger.info(f"Successfully completed workflow execution: {execution_id}")
                    
                except Exception as e:
                    # Failure isolation - one failed execution doesn't affect others
                    logger.error(f"Workflow execution {execution_id} failed: {e}")
                    
                    # Update execution status
                    execution.status = "failed"
                    execution.error_message = str(e)
                    execution.completed_at = datetime.utcnow()
                    execution.retry_count += 1
                    
                    await db.commit()
                    
                    # Re-raise for retry mechanism if retries available
                    if execution.retry_count < 3:
                        raise WorkflowWorkerError(f"Workflow execution failed (attempt {execution.retry_count}): {e}")
                    else:
                        logger.error(f"Workflow execution {execution_id} exhausted all retries")
                
            except Exception as e:
                logger.error(f"Critical error in workflow execution task {execution_id}: {e}")
                raise
    
    @retry(
        stop=stop_after_attempt(2),
        wait=wait_exponential(multiplier=1, min=2, max=5)
    )
    async def score_lead_task(self, ctx: Dict, lead_id: int):
        """Score a lead with retry logic"""
        async with AsyncSessionLocal() as db:
            try:
                logger.info(f"Starting lead scoring task: {lead_id}")
                
                score = await scoring_engine.score_lead(lead_id, db)
                
                logger.info(f"Successfully scored lead {lead_id}: {score}")
                
                # Trigger score_changed workflows if score changed significantly
                stmt = select(Lead).where(Lead.id == lead_id)
                result = await db.execute(stmt)
                lead = result.scalar_one()
                
                context = {
                    "new_score": score,
                    "old_score": lead.score,
                    "score_change": score - (lead.score or 0)
                }
                
                if abs(context["score_change"]) >= 5:  # Significant score change
                    await workflow_engine._handle_score_changed(lead_id, context, db)
                
            except Exception as e:
                logger.error(f"Lead scoring task failed for lead {lead_id}: {e}")
                raise
    
    async def trigger_workflow_task(self, ctx: Dict, trigger_type: str, lead_id: int, context: Dict[str, Any]):
        """Trigger workflows based on events"""
        async with AsyncSessionLocal() as db:
            try:
                logger.info(f"Triggering workflows: {trigger_type} for lead {lead_id}")
                
                await workflow_engine.trigger_workflow(trigger_type, lead_id, context, db)
                
                logger.info(f"Successfully triggered workflows: {trigger_type} for lead {lead_id}")
                
            except Exception as e:
                logger.error(f"Failed to trigger workflows {trigger_type} for lead {lead_id}: {e}")
                raise
    
    async def process_delayed_workflow_task(self, ctx: Dict, execution_id: int, delay_until: datetime):
        """Process a workflow that was delayed (e.g., wait action)"""
        # Check if it's time to resume
        if datetime.utcnow() < delay_until:
            # Schedule for later
            delay_seconds = (delay_until - datetime.utcnow()).total_seconds()
            await self.schedule_workflow_execution(execution_id, delay_seconds)
            return
        
        # Resume execution
        await self.execute_workflow_task(ctx, execution_id)
    
    async def batch_score_leads_task(self, ctx: Dict):
        """Batch process lead scoring for all active leads"""
        async with AsyncSessionLocal() as db:
            try:
                logger.info("Starting batch lead scoring task")
                
                total_scored = await scoring_engine.score_all_leads(db)
                
                logger.info(f"Batch scoring completed: {total_scored} leads scored")
                
            except Exception as e:
                logger.error(f"Batch lead scoring failed: {e}")
                raise
    
    async def cleanup_old_executions_task(self, ctx: Dict, days_old: int = 30):
        """Clean up old workflow executions"""
        async with AsyncSessionLocal() as db:
            try:
                cutoff_date = datetime.utcnow() - timedelta(days=days_old)
                
                stmt = select(WorkflowExecution).where(
                    WorkflowExecution.completed_at < cutoff_date,
                    WorkflowExecution.status.in_(["completed", "failed", "cancelled"])
                )
                
                result = await db.execute(stmt)
                old_executions = result.scalars().all()
                
                for execution in old_executions:
                    await db.delete(execution)
                
                await db.commit()
                
                logger.info(f"Cleaned up {len(old_executions)} old workflow executions")
                
            except Exception as e:
                logger.error(f"Cleanup task failed: {e}")
                raise
    
    # Task scheduling methods
    async def schedule_workflow_execution(self, execution_id: int, delay_seconds: float = 0):
        """Schedule a workflow execution"""
        if not self.pool:
            await self.startup()
        
        job = await self.pool.enqueue_job(
            'execute_workflow_task',
            execution_id,
            _defer_by=delay_seconds
        )
        
        logger.info(f"Scheduled workflow execution {execution_id} (delay: {delay_seconds}s)")
        return job
    
    async def schedule_lead_scoring(self, lead_id: int, delay_seconds: float = 0):
        """Schedule lead scoring"""
        if not self.pool:
            await self.startup()
        
        job = await self.pool.enqueue_job(
            'score_lead_task',
            lead_id,
            _defer_by=delay_seconds
        )
        
        logger.info(f"Scheduled lead scoring {lead_id} (delay: {delay_seconds}s)")
        return job
    
    async def schedule_workflow_trigger(self, trigger_type: str, lead_id: int, context: Dict[str, Any], delay_seconds: float = 0):
        """Schedule workflow trigger"""
        if not self.pool:
            await self.startup()
        
        job = await self.pool.enqueue_job(
            'trigger_workflow_task',
            trigger_type,
            lead_id,
            context,
            _defer_by=delay_seconds
        )
        
        logger.info(f"Scheduled workflow trigger {trigger_type} for lead {lead_id}")
        return job


# Global worker instance
workflow_worker = WorkflowWorker()


# ARQ worker functions (these need to be module-level for ARQ to discover them)
async def execute_workflow_task(ctx, execution_id: int):
    await workflow_worker.execute_workflow_task(ctx, execution_id)


async def score_lead_task(ctx, lead_id: int):
    await workflow_worker.score_lead_task(ctx, lead_id)


async def trigger_workflow_task(ctx, trigger_type: str, lead_id: int, context: Dict[str, Any]):
    await workflow_worker.trigger_workflow_task(ctx, trigger_type, lead_id, context)


async def process_delayed_workflow_task(ctx, execution_id: int, delay_until: datetime):
    await workflow_worker.process_delayed_workflow_task(ctx, execution_id, delay_until)


async def batch_score_leads_task(ctx):
    await workflow_worker.batch_score_leads_task(ctx)


async def cleanup_old_executions_task(ctx, days_old: int = 30):
    await workflow_worker.cleanup_old_executions_task(ctx, days_old)


# ARQ worker startup/shutdown
async def startup(ctx):
    await workflow_worker.startup()


async def shutdown(ctx):
    await workflow_worker.shutdown()


# ARQ worker configuration
class WorkerSettings:
    functions = [
        execute_workflow_task,
        score_lead_task,
        trigger_workflow_task,
        process_delayed_workflow_task,
        batch_score_leads_task,
        cleanup_old_executions_task
    ]
    
    on_startup = startup
    on_shutdown = shutdown
    
    redis_settings = RedisSettings.from_dsn(settings.redis_url)
    
    # Worker configuration
    max_jobs = 10
    job_timeout = 300  # 5 minutes
    keep_result_forever = False
    keep_result = 3600  # 1 hour


async def start_worker():
    """Start the ARQ worker"""
    from arq import run_worker
    await run_worker(WorkerSettings)