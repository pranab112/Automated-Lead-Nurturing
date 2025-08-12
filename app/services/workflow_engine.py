from typing import Dict, List, Any, Optional, Callable
from datetime import datetime, timedelta
from enum import Enum
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from app.models.lead import Lead
from app.models.workflow import Workflow, WorkflowExecution, WorkflowStepExecution
from app.models.campaign import Campaign, CampaignActivity
from app.integrations.hubspot import hubspot_client
from app.integrations.mailchimp import mailchimp_client
from app.integrations.twilio import twilio_client
from app.services.lead_scoring import scoring_engine
from loguru import logger
from tenacity import retry, stop_after_attempt, wait_exponential


class ActionType(Enum):
    SEND_EMAIL = "send_email"
    SEND_SMS = "send_sms"
    UPDATE_SCORE = "update_score"
    ADD_TAG = "add_tag"
    REMOVE_TAG = "remove_tag"
    UPDATE_HUBSPOT = "update_hubspot"
    ADD_TO_MAILCHIMP_LIST = "add_to_mailchimp_list"
    WAIT = "wait"
    WEBHOOK = "webhook"
    CONDITION = "condition"
    CREATE_DEAL = "create_deal"
    UPDATE_LIFECYCLE_STAGE = "update_lifecycle_stage"


class TriggerType(Enum):
    LEAD_CREATED = "lead_created"
    SCORE_CHANGED = "score_changed"
    TAG_ADDED = "tag_added"
    EMAIL_OPENED = "email_opened"
    EMAIL_CLICKED = "email_clicked"
    FORM_SUBMITTED = "form_submitted"
    SCHEDULED = "scheduled"
    LIFECYCLE_CHANGED = "lifecycle_changed"


class WorkflowAction:
    def __init__(self, action_type: ActionType, config: Dict[str, Any], condition: Optional[str] = None):
        self.action_type = action_type
        self.config = config
        self.condition = condition
    
    async def execute(self, lead: Lead, context: Dict[str, Any], db: AsyncSession) -> Dict[str, Any]:
        """Execute the action and return result data"""
        try:
            logger.info(f"Executing action {self.action_type.value} for lead {lead.email}")
            
            # Check condition if present
            if self.condition and not self._evaluate_condition(self.condition, lead, context):
                logger.info(f"Skipping action {self.action_type.value} - condition not met")
                return {"status": "skipped", "reason": "condition_not_met"}
            
            # Execute based on action type
            if self.action_type == ActionType.SEND_EMAIL:
                return await self._send_email(lead, context)
            elif self.action_type == ActionType.SEND_SMS:
                return await self._send_sms(lead, context)
            elif self.action_type == ActionType.UPDATE_SCORE:
                return await self._update_score(lead, context, db)
            elif self.action_type == ActionType.ADD_TAG:
                return await self._add_tag(lead, context, db)
            elif self.action_type == ActionType.REMOVE_TAG:
                return await self._remove_tag(lead, context, db)
            elif self.action_type == ActionType.UPDATE_HUBSPOT:
                return await self._update_hubspot(lead, context)
            elif self.action_type == ActionType.ADD_TO_MAILCHIMP_LIST:
                return await self._add_to_mailchimp_list(lead, context)
            elif self.action_type == ActionType.WAIT:
                return await self._wait(context)
            elif self.action_type == ActionType.WEBHOOK:
                return await self._call_webhook(lead, context)
            elif self.action_type == ActionType.CREATE_DEAL:
                return await self._create_deal(lead, context)
            elif self.action_type == ActionType.UPDATE_LIFECYCLE_STAGE:
                return await self._update_lifecycle_stage(lead, context, db)
            else:
                raise ValueError(f"Unknown action type: {self.action_type}")
                
        except Exception as e:
            logger.error(f"Error executing action {self.action_type.value}: {e}")
            return {"status": "error", "error": str(e)}
    
    def _evaluate_condition(self, condition: str, lead: Lead, context: Dict[str, Any]) -> bool:
        """Evaluate a condition string"""
        eval_context = {
            'lead': lead,
            'context': context,
            'score': lead.score,
            'lifecycle_stage': lead.lifecycle_stage,
            'tags': lead.tags or [],
            'custom_properties': lead.custom_properties or {}
        }
        
        try:
            return eval(condition, {"__builtins__": {}}, eval_context)
        except Exception as e:
            logger.error(f"Error evaluating condition '{condition}': {e}")
            return False
    
    async def _send_email(self, lead: Lead, context: Dict[str, Any]) -> Dict[str, Any]:
        """Send email via Mailchimp"""
        template = self.config.get("template")
        list_id = self.config.get("list_id")
        subject = self.config.get("subject", "").format(
            first_name=lead.first_name or "",
            last_name=lead.last_name or "",
            company=lead.company or "",
            **context
        )
        
        # Create and send campaign
        campaign_data = {
            "type": "regular",
            "recipients": {"list_id": list_id},
            "settings": {
                "subject_line": subject,
                "from_name": self.config.get("from_name", "Your Company"),
                "reply_to": self.config.get("reply_to", "noreply@company.com")
            }
        }
        
        campaign = await mailchimp_client.create_campaign(campaign_data)
        await mailchimp_client.send_campaign(campaign["id"])
        
        return {"status": "completed", "campaign_id": campaign["id"]}
    
    async def _send_sms(self, lead: Lead, context: Dict[str, Any]) -> Dict[str, Any]:
        """Send SMS via Twilio"""
        if not lead.phone:
            return {"status": "skipped", "reason": "no_phone_number"}
        
        message = self.config.get("message", "").format(
            first_name=lead.first_name or "",
            last_name=lead.last_name or "",
            **context
        )
        
        result = await twilio_client.send_sms(lead.phone, message)
        return {"status": "completed", "message_sid": result["sid"]}
    
    async def _update_score(self, lead: Lead, context: Dict[str, Any], db: AsyncSession) -> Dict[str, Any]:
        """Update lead score"""
        action = self.config.get("action", "add")  # add, subtract, set
        value = self.config.get("value", 0)
        
        old_score = lead.score
        
        if action == "add":
            lead.score += value
        elif action == "subtract":
            lead.score -= value
        elif action == "set":
            lead.score = value
        
        lead.score = max(0, lead.score)  # Don't allow negative scores
        await db.commit()
        
        return {"status": "completed", "old_score": old_score, "new_score": lead.score}
    
    async def _add_tag(self, lead: Lead, context: Dict[str, Any], db: AsyncSession) -> Dict[str, Any]:
        """Add tag to lead"""
        tag = self.config.get("tag")
        if not tag:
            return {"status": "error", "error": "No tag specified"}
        
        if not lead.tags:
            lead.tags = []
        
        if tag not in lead.tags:
            lead.tags.append(tag)
            await db.commit()
        
        return {"status": "completed", "tag": tag}
    
    async def _remove_tag(self, lead: Lead, context: Dict[str, Any], db: AsyncSession) -> Dict[str, Any]:
        """Remove tag from lead"""
        tag = self.config.get("tag")
        if not tag:
            return {"status": "error", "error": "No tag specified"}
        
        if lead.tags and tag in lead.tags:
            lead.tags.remove(tag)
            await db.commit()
        
        return {"status": "completed", "tag": tag}
    
    async def _update_hubspot(self, lead: Lead, context: Dict[str, Any]) -> Dict[str, Any]:
        """Update contact in HubSpot"""
        if not lead.hubspot_contact_id:
            return {"status": "skipped", "reason": "no_hubspot_id"}
        
        update_data = self.config.get("properties", {})
        
        # Format properties with lead data
        formatted_data = {}
        for key, value in update_data.items():
            if isinstance(value, str):
                formatted_data[key] = value.format(
                    first_name=lead.first_name or "",
                    last_name=lead.last_name or "",
                    score=lead.score,
                    **context
                )
            else:
                formatted_data[key] = value
        
        result = await hubspot_client.update_contact(lead.hubspot_contact_id, formatted_data)
        return {"status": "completed", "hubspot_contact_id": result["id"]}
    
    async def _add_to_mailchimp_list(self, lead: Lead, context: Dict[str, Any]) -> Dict[str, Any]:
        """Add lead to Mailchimp list"""
        list_id = self.config.get("list_id")
        if not list_id:
            return {"status": "error", "error": "No list_id specified"}
        
        merge_fields = {
            "FNAME": lead.first_name or "",
            "LNAME": lead.last_name or "",
            "COMPANY": lead.company or "",
        }
        
        tags = self.config.get("tags", [])
        
        result = await mailchimp_client.add_subscriber(list_id, lead.email, merge_fields, tags)
        return {"status": "completed", "subscriber_id": result.get("id")}
    
    async def _wait(self, context: Dict[str, Any]) -> Dict[str, Any]:
        """Wait for specified duration"""
        duration = self.config.get("duration", 0)  # in seconds
        # Note: In a real implementation, this would schedule the next step
        return {"status": "completed", "waited": duration}
    
    async def _call_webhook(self, lead: Lead, context: Dict[str, Any]) -> Dict[str, Any]:
        """Call external webhook"""
        import httpx
        
        url = self.config.get("url")
        method = self.config.get("method", "POST")
        headers = self.config.get("headers", {})
        
        payload = {
            "lead": {
                "id": lead.id,
                "email": lead.email,
                "first_name": lead.first_name,
                "last_name": lead.last_name,
                "company": lead.company,
                "score": lead.score,
                "lifecycle_stage": lead.lifecycle_stage
            },
            "context": context
        }
        
        async with httpx.AsyncClient() as client:
            response = await client.request(method, url, json=payload, headers=headers)
            response.raise_for_status()
        
        return {"status": "completed", "webhook_response": response.status_code}
    
    async def _create_deal(self, lead: Lead, context: Dict[str, Any]) -> Dict[str, Any]:
        """Create deal in HubSpot"""
        if not lead.hubspot_contact_id:
            return {"status": "skipped", "reason": "no_hubspot_id"}
        
        deal_data = self.config.get("deal_properties", {})
        
        result = await hubspot_client.create_deal(deal_data, lead.hubspot_contact_id)
        return {"status": "completed", "deal_id": result["id"]}
    
    async def _update_lifecycle_stage(self, lead: Lead, context: Dict[str, Any], db: AsyncSession) -> Dict[str, Any]:
        """Update lead lifecycle stage"""
        new_stage = self.config.get("stage")
        old_stage = lead.lifecycle_stage
        
        lead.lifecycle_stage = new_stage
        await db.commit()
        
        return {"status": "completed", "old_stage": old_stage, "new_stage": new_stage}


class WorkflowEngine:
    def __init__(self):
        self.triggers: Dict[str, Callable] = {}
        self._register_triggers()
    
    def _register_triggers(self):
        """Register trigger handlers"""
        self.triggers = {
            TriggerType.LEAD_CREATED.value: self._handle_lead_created,
            TriggerType.SCORE_CHANGED.value: self._handle_score_changed,
            TriggerType.TAG_ADDED.value: self._handle_tag_added,
            TriggerType.EMAIL_OPENED.value: self._handle_email_opened,
            TriggerType.EMAIL_CLICKED.value: self._handle_email_clicked,
            TriggerType.LIFECYCLE_CHANGED.value: self._handle_lifecycle_changed
        }
    
    async def trigger_workflow(self, trigger_type: str, lead_id: int, context: Dict[str, Any], db: AsyncSession):
        """Trigger workflows based on an event"""
        # Find workflows that match this trigger
        stmt = select(Workflow).where(
            Workflow.trigger_type == trigger_type,
            Workflow.is_active == True
        )
        
        result = await db.execute(stmt)
        workflows = result.scalars().all()
        
        for workflow in workflows:
            # Check if trigger conditions are met
            if self._should_trigger_workflow(workflow, context):
                await self._start_workflow_execution(workflow.id, lead_id, context, db)
    
    def _should_trigger_workflow(self, workflow: Workflow, context: Dict[str, Any]) -> bool:
        """Check if workflow should be triggered based on context"""
        trigger_config = workflow.trigger_config or {}
        
        # Example: Check score threshold for score_changed trigger
        if workflow.trigger_type == "score_changed":
            min_score = trigger_config.get("min_score")
            if min_score and context.get("new_score", 0) < min_score:
                return False
        
        return True
    
    async def _start_workflow_execution(self, workflow_id: int, lead_id: int, context: Dict[str, Any], db: AsyncSession):
        """Start a new workflow execution"""
        execution = WorkflowExecution(
            workflow_id=workflow_id,
            lead_id=lead_id,
            context_data=context,
            status="pending",
            started_at=datetime.utcnow()
        )
        
        db.add(execution)
        await db.commit()
        
        logger.info(f"Started workflow execution {execution.id} for lead {lead_id}")
        
        # Start executing the workflow
        await self._execute_workflow(execution.id, db)
    
    @retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=4, max=10))
    async def _execute_workflow(self, execution_id: int, db: AsyncSession):
        """Execute a workflow with retry logic"""
        stmt = select(WorkflowExecution).where(WorkflowExecution.id == execution_id)
        result = await db.execute(stmt)
        execution = result.scalar_one_or_none()
        
        if not execution:
            logger.error(f"Workflow execution {execution_id} not found")
            return
        
        # Get workflow and lead
        workflow_stmt = select(Workflow).where(Workflow.id == execution.workflow_id)
        workflow_result = await db.execute(workflow_stmt)
        workflow = workflow_result.scalar_one()
        
        lead_stmt = select(Lead).where(Lead.id == execution.lead_id)
        lead_result = await db.execute(lead_stmt)
        lead = lead_result.scalar_one()
        
        execution.status = "running"
        await db.commit()
        
        try:
            steps = workflow.steps or []
            context = execution.context_data or {}
            
            for i, step_config in enumerate(steps):
                if execution.current_step > i:
                    continue  # Skip already completed steps
                
                # Create step execution record
                step_execution = WorkflowStepExecution(
                    execution_id=execution.id,
                    step_index=i,
                    action_type=step_config.get("action_type"),
                    action_config=step_config.get("config", {}),
                    input_data=context,
                    started_at=datetime.utcnow()
                )
                
                db.add(step_execution)
                await db.commit()
                
                # Execute the step
                action = WorkflowAction(
                    ActionType(step_config.get("action_type")),
                    step_config.get("config", {}),
                    step_config.get("condition")
                )
                
                result = await action.execute(lead, context, db)
                
                # Update step execution
                step_execution.status = "completed" if result.get("status") != "error" else "failed"
                step_execution.output_data = result
                step_execution.completed_at = datetime.utcnow()
                
                if result.get("status") == "error":
                    step_execution.error_message = result.get("error")
                
                # Update context with step results
                context.update(result)
                execution.context_data = context
                execution.current_step = i + 1
                
                await db.commit()
                
                # If step failed and no retry logic, stop execution
                if result.get("status") == "error":
                    execution.status = "failed"
                    execution.completed_at = datetime.utcnow()
                    await db.commit()
                    raise Exception(f"Step {i} failed: {result.get('error')}")
            
            # All steps completed successfully
            execution.status = "completed"
            execution.completed_at = datetime.utcnow()
            
            # Update workflow statistics
            workflow.total_executions += 1
            workflow.successful_executions += 1
            workflow.last_executed_at = datetime.utcnow()
            
            await db.commit()
            
            logger.info(f"Completed workflow execution {execution.id}")
            
        except Exception as e:
            execution.status = "failed"
            execution.error_message = str(e)
            execution.completed_at = datetime.utcnow()
            
            # Update workflow statistics
            workflow.total_executions += 1
            workflow.failed_executions += 1
            
            await db.commit()
            
            logger.error(f"Failed workflow execution {execution.id}: {e}")
            raise
    
    # Trigger handlers
    async def _handle_lead_created(self, lead_id: int, context: Dict[str, Any], db: AsyncSession):
        await self.trigger_workflow("lead_created", lead_id, context, db)
    
    async def _handle_score_changed(self, lead_id: int, context: Dict[str, Any], db: AsyncSession):
        await self.trigger_workflow("score_changed", lead_id, context, db)
    
    async def _handle_tag_added(self, lead_id: int, context: Dict[str, Any], db: AsyncSession):
        await self.trigger_workflow("tag_added", lead_id, context, db)
    
    async def _handle_email_opened(self, lead_id: int, context: Dict[str, Any], db: AsyncSession):
        await self.trigger_workflow("email_opened", lead_id, context, db)
    
    async def _handle_email_clicked(self, lead_id: int, context: Dict[str, Any], db: AsyncSession):
        await self.trigger_workflow("email_clicked", lead_id, context, db)
    
    async def _handle_lifecycle_changed(self, lead_id: int, context: Dict[str, Any], db: AsyncSession):
        await self.trigger_workflow("lifecycle_changed", lead_id, context, db)


# Singleton instance
workflow_engine = WorkflowEngine()