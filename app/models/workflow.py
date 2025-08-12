from sqlalchemy import Column, Integer, String, DateTime, JSON, Boolean, Text, ForeignKey
from sqlalchemy.sql import func
from sqlalchemy.orm import relationship
from app.core.database import Base


class Workflow(Base):
    __tablename__ = "workflows"
    
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, nullable=False, index=True)
    description = Column(Text, nullable=True)
    
    # Workflow configuration
    trigger_type = Column(String, nullable=False)  # lead_created, score_changed, tag_added, scheduled, etc.
    trigger_config = Column(JSON, default={})
    
    # Workflow steps (actions in sequence)
    steps = Column(JSON, default=[])  # List of action configurations
    
    # Status and settings
    is_active = Column(Boolean, default=True)
    is_template = Column(Boolean, default=False)
    
    # Execution settings
    max_retries = Column(Integer, default=3)
    retry_delay = Column(Integer, default=300)  # seconds
    
    # Statistics
    total_executions = Column(Integer, default=0)
    successful_executions = Column(Integer, default=0)
    failed_executions = Column(Integer, default=0)
    
    # Timestamps
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
    last_executed_at = Column(DateTime(timezone=True), nullable=True)
    
    # Relationships
    executions = relationship("WorkflowExecution", back_populates="workflow")
    
    def __repr__(self):
        return f"<Workflow(id={self.id}, name='{self.name}', active={self.is_active})>"


class WorkflowExecution(Base):
    __tablename__ = "workflow_executions"
    
    id = Column(Integer, primary_key=True, index=True)
    workflow_id = Column(Integer, ForeignKey("workflows.id"), nullable=False)
    lead_id = Column(Integer, ForeignKey("leads.id"), nullable=False)
    
    # Execution details
    status = Column(String, default="pending")  # pending, running, completed, failed, cancelled
    current_step = Column(Integer, default=0)
    
    # Data context for the execution
    context_data = Column(JSON, default={})
    
    # Error handling
    error_message = Column(Text, nullable=True)
    retry_count = Column(Integer, default=0)
    
    # Timestamps
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    started_at = Column(DateTime(timezone=True), nullable=True)
    completed_at = Column(DateTime(timezone=True), nullable=True)
    
    # Relationships
    workflow = relationship("Workflow", back_populates="executions")
    lead = relationship("Lead")
    steps = relationship("WorkflowStepExecution", back_populates="execution")
    
    def __repr__(self):
        return f"<WorkflowExecution(id={self.id}, workflow_id={self.workflow_id}, status='{self.status}')>"


class WorkflowStepExecution(Base):
    __tablename__ = "workflow_step_executions"
    
    id = Column(Integer, primary_key=True, index=True)
    execution_id = Column(Integer, ForeignKey("workflow_executions.id"), nullable=False)
    
    # Step details
    step_index = Column(Integer, nullable=False)
    action_type = Column(String, nullable=False)  # send_email, update_score, add_tag, send_sms, etc.
    action_config = Column(JSON, default={})
    
    # Execution status
    status = Column(String, default="pending")  # pending, running, completed, failed, skipped
    
    # Results and data
    input_data = Column(JSON, default={})
    output_data = Column(JSON, default={})
    error_message = Column(Text, nullable=True)
    
    # Retry handling
    retry_count = Column(Integer, default=0)
    
    # Timestamps
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    started_at = Column(DateTime(timezone=True), nullable=True)
    completed_at = Column(DateTime(timezone=True), nullable=True)
    
    # Relationships
    execution = relationship("WorkflowExecution", back_populates="steps")
    
    def __repr__(self):
        return f"<WorkflowStepExecution(id={self.id}, step_index={self.step_index}, action_type='{self.action_type}')>"