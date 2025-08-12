from typing import Dict, List, Any, Optional
from datetime import datetime, timedelta
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from app.models.lead import Lead
from app.models.campaign import CampaignActivity
from loguru import logger


class ScoringRule:
    def __init__(self, name: str, condition: str, points: float, description: str = ""):
        self.name = name
        self.condition = condition
        self.points = points
        self.description = description
    
    def evaluate(self, lead: Lead, context: Dict[str, Any] = None) -> bool:
        """Evaluate if this rule applies to the lead"""
        context = context or {}
        
        # Create evaluation context with lead data
        eval_context = {
            'lead': lead,
            'email': lead.email,
            'first_name': lead.first_name,
            'last_name': lead.last_name,
            'company': lead.company,
            'job_title': lead.job_title,
            'score': lead.score,
            'lifecycle_stage': lead.lifecycle_stage,
            'source': lead.source,
            'tags': lead.tags or [],
            'custom_properties': lead.custom_properties or {},
            'created_at': lead.created_at,
            'last_activity_at': lead.last_activity_at,
            **context
        }
        
        try:
            # Safely evaluate the condition
            return eval(self.condition, {"__builtins__": {}}, eval_context)
        except Exception as e:
            logger.error(f"Error evaluating scoring rule '{self.name}': {e}")
            return False


class LeadScoringEngine:
    def __init__(self):
        self.rules: List[ScoringRule] = []
        self._load_default_rules()
    
    def _load_default_rules(self):
        """Load default scoring rules"""
        default_rules = [
            ScoringRule(
                name="Email Domain - Business",
                condition="email and not any(domain in email.split('@')[1] for domain in ['gmail.com', 'yahoo.com', 'hotmail.com', 'outlook.com'])",
                points=10,
                description="Business email domain (not personal email)"
            ),
            ScoringRule(
                name="Job Title - Decision Maker",
                condition="job_title and any(title in job_title.lower() for title in ['ceo', 'cto', 'vp', 'director', 'manager', 'head'])",
                points=15,
                description="Decision maker job title"
            ),
            ScoringRule(
                name="Company Provided",
                condition="company and len(company.strip()) > 0",
                points=5,
                description="Company information provided"
            ),
            ScoringRule(
                name="Complete Profile",
                condition="first_name and last_name and company and job_title",
                points=20,
                description="Complete profile information"
            ),
            ScoringRule(
                name="Recent Activity",
                condition="last_activity_at and (datetime.now() - last_activity_at).days <= 7",
                points=10,
                description="Activity within last 7 days"
            ),
            ScoringRule(
                name="High Value Company Size",
                condition="custom_properties.get('company_size', '').lower() in ['enterprise', 'large', '1000+', '500-1000']",
                points=15,
                description="Large company size"
            ),
            ScoringRule(
                name="Marketing Qualified Tag",
                condition="'mql' in [tag.lower() for tag in tags]",
                points=25,
                description="Marketing qualified lead tag"
            ),
            ScoringRule(
                name="Enterprise Industry",
                condition="custom_properties.get('industry', '').lower() in ['technology', 'software', 'saas', 'fintech', 'healthcare']",
                points=10,
                description="High-value industry"
            )
        ]
        
        self.rules.extend(default_rules)
    
    def add_rule(self, rule: ScoringRule):
        """Add a custom scoring rule"""
        self.rules.append(rule)
        logger.info(f"Added scoring rule: {rule.name}")
    
    def remove_rule(self, rule_name: str):
        """Remove a scoring rule by name"""
        self.rules = [rule for rule in self.rules if rule.name != rule_name]
        logger.info(f"Removed scoring rule: {rule_name}")
    
    async def calculate_score(self, lead: Lead, db: AsyncSession, context: Dict[str, Any] = None) -> float:
        """Calculate the score for a lead"""
        total_score = 0.0
        applied_rules = []
        
        # Get additional context (campaign activities, etc.)
        enhanced_context = await self._get_lead_context(lead, db)
        if context:
            enhanced_context.update(context)
        
        # Evaluate each rule
        for rule in self.rules:
            try:
                if rule.evaluate(lead, enhanced_context):
                    total_score += rule.points
                    applied_rules.append(rule.name)
                    logger.debug(f"Applied rule '{rule.name}' (+{rule.points} points) to lead {lead.email}")
            except Exception as e:
                logger.error(f"Error applying rule '{rule.name}' to lead {lead.email}: {e}")
        
        logger.info(f"Calculated score for lead {lead.email}: {total_score} (applied {len(applied_rules)} rules)")
        return total_score
    
    async def _get_lead_context(self, lead: Lead, db: AsyncSession) -> Dict[str, Any]:
        """Get additional context for scoring"""
        context = {}
        
        try:
            # Get recent campaign activities
            stmt = select(CampaignActivity).where(
                CampaignActivity.lead_id == lead.id
            ).order_by(CampaignActivity.created_at.desc()).limit(10)
            
            result = await db.execute(stmt)
            activities = result.scalars().all()
            
            # Add activity-based context
            context.update({
                'email_opens_30d': len([a for a in activities if a.activity_type == 'opened' and (datetime.now() - a.created_at).days <= 30]),
                'email_clicks_30d': len([a for a in activities if a.activity_type == 'clicked' and (datetime.now() - a.created_at).days <= 30]),
                'recent_activities': [a.activity_type for a in activities[:5]],
                'total_activities': len(activities)
            })
            
        except Exception as e:
            logger.error(f"Error getting lead context for {lead.email}: {e}")
        
        return context
    
    async def score_lead(self, lead_id: int, db: AsyncSession) -> float:
        """Score a specific lead and update their record"""
        stmt = select(Lead).where(Lead.id == lead_id)
        result = await db.execute(stmt)
        lead = result.scalar_one_or_none()
        
        if not lead:
            raise ValueError(f"Lead with ID {lead_id} not found")
        
        # Calculate new score
        new_score = await self.calculate_score(lead, db)
        
        # Update lead record
        lead.score = new_score
        lead.updated_at = datetime.utcnow()
        
        # Update lifecycle stage based on score
        if new_score >= 80 and lead.lifecycle_stage in ['subscriber', 'lead']:
            lead.lifecycle_stage = 'marketing_qualified_lead'
        elif new_score >= 60 and lead.lifecycle_stage == 'subscriber':
            lead.lifecycle_stage = 'lead'
        
        await db.commit()
        
        logger.info(f"Updated lead {lead.email} score: {new_score} (stage: {lead.lifecycle_stage})")
        return new_score
    
    async def score_all_leads(self, db: AsyncSession, batch_size: int = 100) -> int:
        """Score all active leads in batches"""
        offset = 0
        total_scored = 0
        
        while True:
            stmt = select(Lead).where(
                Lead.is_active == True
            ).offset(offset).limit(batch_size)
            
            result = await db.execute(stmt)
            leads = result.scalars().all()
            
            if not leads:
                break
            
            for lead in leads:
                try:
                    await self.score_lead(lead.id, db)
                    total_scored += 1
                except Exception as e:
                    logger.error(f"Error scoring lead {lead.email}: {e}")
            
            offset += batch_size
        
        logger.info(f"Scored {total_scored} leads")
        return total_scored
    
    def get_rule_definitions(self) -> List[Dict[str, Any]]:
        """Get all scoring rules as dictionaries"""
        return [
            {
                "name": rule.name,
                "condition": rule.condition,
                "points": rule.points,
                "description": rule.description
            }
            for rule in self.rules
        ]
    
    def load_rules_from_config(self, rules_config: List[Dict[str, Any]]):
        """Load rules from configuration"""
        self.rules.clear()
        
        for rule_config in rules_config:
            rule = ScoringRule(
                name=rule_config["name"],
                condition=rule_config["condition"],
                points=rule_config["points"],
                description=rule_config.get("description", "")
            )
            self.rules.append(rule)
        
        logger.info(f"Loaded {len(self.rules)} scoring rules from configuration")


# Singleton instance
scoring_engine = LeadScoringEngine()