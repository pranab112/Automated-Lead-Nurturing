"""
Script to set up sample data for the automated lead nurturing system.
This includes sample workflows, leads, and scoring rules.
"""

import asyncio
import sys
import os
from pathlib import Path

# Add the parent directory to the path so we can import our modules
sys.path.append(str(Path(__file__).parent.parent))

from sqlalchemy.ext.asyncio import AsyncSession
from app.core.database import AsyncSessionLocal, engine, Base
from app.models.lead import Lead
from app.models.workflow import Workflow
from app.services.lead_scoring import scoring_engine, ScoringRule
from examples.sample_workflows import SAMPLE_WORKFLOWS, SAMPLE_LEADS, SAMPLE_SCORING_RULES
from datetime import datetime
from loguru import logger


async def create_tables():
    """Create all database tables"""
    logger.info("Creating database tables...")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    logger.info("Database tables created successfully")


async def setup_scoring_rules():
    """Set up sample scoring rules"""
    logger.info("Setting up scoring rules...")
    
    # Clear existing rules
    scoring_engine.rules.clear()
    
    # Add sample rules
    for rule_config in SAMPLE_SCORING_RULES:
        rule = ScoringRule(
            name=rule_config["name"],
            condition=rule_config["condition"],
            points=rule_config["points"],
            description=rule_config["description"]
        )
        scoring_engine.add_rule(rule)
    
    logger.info(f"Added {len(SAMPLE_SCORING_RULES)} scoring rules")


async def create_sample_leads():
    """Create sample leads"""
    logger.info("Creating sample leads...")
    
    async with AsyncSessionLocal() as db:
        created_leads = []
        
        for lead_data in SAMPLE_LEADS:
            # Check if lead already exists
            existing_lead = await db.execute(
                f"SELECT * FROM leads WHERE email = '{lead_data['email']}'"
            )
            if existing_lead.first():
                logger.info(f"Lead {lead_data['email']} already exists, skipping...")
                continue
            
            # Create new lead
            lead = Lead(
                email=lead_data["email"],
                first_name=lead_data["first_name"],
                last_name=lead_data["last_name"],
                company=lead_data["company"],
                job_title=lead_data["job_title"],
                phone=lead_data.get("phone"),
                source=lead_data["source"],
                custom_properties=lead_data["custom_properties"],
                tags=lead_data["tags"],
                created_at=datetime.utcnow()
            )
            
            db.add(lead)
            created_leads.append(lead)
        
        await db.commit()
        
        # Refresh to get IDs
        for lead in created_leads:
            await db.refresh(lead)
        
        logger.info(f"Created {len(created_leads)} sample leads")
        
        # Score the leads
        for lead in created_leads:
            try:
                score = await scoring_engine.score_lead(lead.id, db)
                logger.info(f"Scored lead {lead.email}: {score}")
            except Exception as e:
                logger.error(f"Error scoring lead {lead.email}: {e}")
        
        return created_leads


async def create_sample_workflows():
    """Create sample workflows"""
    logger.info("Creating sample workflows...")
    
    async with AsyncSessionLocal() as db:
        created_workflows = []
        
        for workflow_data in SAMPLE_WORKFLOWS:
            # Check if workflow already exists
            existing_workflow = await db.execute(
                f"SELECT * FROM workflows WHERE name = '{workflow_data['name']}'"
            )
            if existing_workflow.first():
                logger.info(f"Workflow '{workflow_data['name']}' already exists, skipping...")
                continue
            
            # Create new workflow
            workflow = Workflow(
                name=workflow_data["name"],
                description=workflow_data["description"],
                trigger_type=workflow_data["trigger_type"],
                trigger_config=workflow_data["trigger_config"],
                steps=workflow_data["steps"],
                is_active=workflow_data["is_active"],
                max_retries=workflow_data["max_retries"],
                retry_delay=workflow_data["retry_delay"],
                created_at=datetime.utcnow()
            )
            
            db.add(workflow)
            created_workflows.append(workflow)
        
        await db.commit()
        
        # Refresh to get IDs
        for workflow in created_workflows:
            await db.refresh(workflow)
        
        logger.info(f"Created {len(created_workflows)} sample workflows")
        
        return created_workflows


async def setup_sample_campaigns():
    """Create sample campaigns"""
    logger.info("Creating sample campaigns...")
    
    from app.models.campaign import Campaign
    
    async with AsyncSessionLocal() as db:
        sample_campaigns = [
            {
                "name": "Welcome Email Campaign",
                "description": "Onboarding email sequence for new leads",
                "campaign_type": "email",
                "platform": "mailchimp",
                "configuration": {
                    "template_id": "welcome_sequence",
                    "send_time": "09:00",
                    "timezone": "UTC"
                },
                "target_criteria": {
                    "tags": ["new_lead"],
                    "lifecycle_stage": "subscriber"
                }
            },
            {
                "name": "Product Demo Invitation",
                "description": "Invite qualified leads to product demo",
                "campaign_type": "email",
                "platform": "hubspot",
                "configuration": {
                    "template_id": "demo_invitation",
                    "follow_up_days": [1, 3, 7]
                },
                "target_criteria": {
                    "min_score": 50,
                    "lifecycle_stage": "marketing_qualified_lead"
                }
            },
            {
                "name": "SMS Follow-up Campaign",
                "description": "SMS follow-up for high-value prospects",
                "campaign_type": "sms",
                "platform": "twilio",
                "configuration": {
                    "message_template": "Hi {first_name}! Thanks for your interest. A rep will contact you soon.",
                    "send_delay_hours": 2
                },
                "target_criteria": {
                    "min_score": 80,
                    "has_phone": True,
                    "tags": ["sms_opt_in"]
                }
            }
        ]
        
        created_campaigns = []
        
        for campaign_data in sample_campaigns:
            # Check if campaign already exists
            existing_campaign = await db.execute(
                f"SELECT * FROM campaigns WHERE name = '{campaign_data['name']}'"
            )
            if existing_campaign.first():
                logger.info(f"Campaign '{campaign_data['name']}' already exists, skipping...")
                continue
            
            # Create new campaign
            campaign = Campaign(
                name=campaign_data["name"],
                description=campaign_data["description"],
                campaign_type=campaign_data["campaign_type"],
                platform=campaign_data["platform"],
                configuration=campaign_data["configuration"],
                target_criteria=campaign_data["target_criteria"],
                status="draft",
                created_at=datetime.utcnow()
            )
            
            db.add(campaign)
            created_campaigns.append(campaign)
        
        await db.commit()
        
        logger.info(f"Created {len(created_campaigns)} sample campaigns")
        
        return created_campaigns


async def create_sample_activities():
    """Create sample campaign activities for demonstration"""
    logger.info("Creating sample campaign activities...")
    
    from app.models.campaign import CampaignActivity
    from sqlalchemy import select
    
    async with AsyncSessionLocal() as db:
        # Get some leads and campaigns
        leads_result = await db.execute(select(Lead).limit(3))
        leads = leads_result.scalars().all()
        
        from app.models.campaign import Campaign
        campaigns_result = await db.execute(select(Campaign).limit(2))
        campaigns = campaigns_result.scalars().all()
        
        if not leads or not campaigns:
            logger.warning("No leads or campaigns found, skipping activity creation")
            return
        
        sample_activities = []
        activity_types = ["sent", "delivered", "opened", "clicked"]
        
        for lead in leads:
            for campaign in campaigns:
                for activity_type in activity_types:
                    activity = CampaignActivity(
                        campaign_id=campaign.id,
                        lead_id=lead.id,
                        activity_type=activity_type,
                        activity_data={
                            "subject": f"Test {activity_type} activity",
                            "timestamp": datetime.utcnow().isoformat()
                        },
                        platform=campaign.platform,
                        created_at=datetime.utcnow()
                    )
                    sample_activities.append(activity)
                    db.add(activity)
        
        await db.commit()
        
        logger.info(f"Created {len(sample_activities)} sample activities")


async def main():
    """Main setup function"""
    logger.info("Starting sample data setup...")
    
    try:
        # Create database tables
        await create_tables()
        
        # Set up scoring rules
        await setup_scoring_rules()
        
        # Create sample data
        leads = await create_sample_leads()
        workflows = await create_sample_workflows()
        campaigns = await setup_sample_campaigns()
        await create_sample_activities()
        
        logger.info("Sample data setup completed successfully!")
        logger.info("=" * 50)
        logger.info("SETUP SUMMARY:")
        logger.info(f"✓ Created {len(leads)} sample leads")
        logger.info(f"✓ Created {len(workflows)} sample workflows")
        logger.info(f"✓ Created {len(campaigns)} sample campaigns")
        logger.info(f"✓ Configured {len(SAMPLE_SCORING_RULES)} scoring rules")
        logger.info("=" * 50)
        
        # Display some useful information
        logger.info("\nSample Leads Created:")
        for lead in leads:
            logger.info(f"  - {lead.email} ({lead.company}) - Score: {lead.score}")
        
        logger.info("\nSample Workflows Created:")
        for workflow in workflows:
            logger.info(f"  - {workflow.name} (Trigger: {workflow.trigger_type})")
        
        logger.info("\nYou can now:")
        logger.info("1. Start the FastAPI server: python main.py")
        logger.info("2. Access the API at http://localhost:8000")
        logger.info("3. View API docs at http://localhost:8000/docs")
        logger.info("4. Test workflows by triggering them via API")
        
    except Exception as e:
        logger.error(f"Error setting up sample data: {e}")
        raise


if __name__ == "__main__":
    # Configure logging
    logger.add("setup.log", rotation="10 MB")
    
    # Run the setup
    asyncio.run(main())