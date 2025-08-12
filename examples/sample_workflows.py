"""
Sample workflow configurations for the automated lead nurturing system.
These examples demonstrate various lead nurturing scenarios.
"""

from datetime import datetime, timedelta

# Example 1: Welcome Email Sequence for New Leads
WELCOME_SEQUENCE_WORKFLOW = {
    "name": "Welcome Email Sequence",
    "description": "Multi-step welcome sequence for new leads with personalized follow-ups",
    "trigger_type": "lead_created",
    "trigger_config": {
        "min_score": 10,
        "sources": ["website_form", "landing_page", "webinar"]
    },
    "steps": [
        {
            "action_type": "add_to_mailchimp_list",
            "config": {
                "list_id": "welcome_sequence_list",
                "tags": ["new_lead", "welcome_sequence"]
            }
        },
        {
            "action_type": "send_email",
            "config": {
                "template": "welcome_email_1",
                "subject": "Welcome to {company_name}, {first_name}!",
                "list_id": "welcome_sequence_list",
                "from_name": "Customer Success Team",
                "reply_to": "success@company.com"
            }
        },
        {
            "action_type": "wait",
            "config": {
                "duration": 86400  # 1 day
            }
        },
        {
            "action_type": "send_email",
            "config": {
                "template": "welcome_email_2",
                "subject": "Getting Started Guide - {first_name}",
                "list_id": "welcome_sequence_list"
            }
        },
        {
            "action_type": "wait",
            "config": {
                "duration": 259200  # 3 days
            }
        },
        {
            "action_type": "send_email",
            "config": {
                "template": "welcome_email_3",
                "subject": "Success Stories from Companies Like {company}",
                "list_id": "welcome_sequence_list"
            }
        },
        {
            "action_type": "update_score",
            "config": {
                "action": "add",
                "value": 5
            }
        },
        {
            "action_type": "add_tag",
            "config": {
                "tag": "welcome_sequence_completed"
            }
        }
    ],
    "is_active": True,
    "max_retries": 3,
    "retry_delay": 300
}

# Example 2: Lead Scoring Based Nurturing
LEAD_SCORING_WORKFLOW = {
    "name": "Lead Scoring Nurturing",
    "description": "Advanced nurturing based on lead score changes with conditional branching",
    "trigger_type": "score_changed",
    "trigger_config": {
        "min_score": 50,
        "score_increase": True
    },
    "steps": [
        {
            "action_type": "condition",
            "config": {
                "condition": "lead.score >= 80",
                "true_path": [
                    {
                        "action_type": "update_lifecycle_stage",
                        "config": {
                            "stage": "marketing_qualified_lead"
                        }
                    },
                    {
                        "action_type": "create_deal",
                        "config": {
                            "deal_properties": {
                                "dealname": "{first_name} {last_name} - {company}",
                                "dealstage": "appointmentscheduled",
                                "amount": "5000",
                                "pipeline": "default"
                            }
                        }
                    },
                    {
                        "action_type": "send_sms",
                        "config": {
                            "message": "Hi {first_name}! You've shown great interest in our solution. A sales rep will contact you within 24 hours to schedule a demo."
                        },
                        "condition": "lead.phone is not None"
                    }
                ],
                "false_path": [
                    {
                        "action_type": "send_email",
                        "config": {
                            "template": "nurture_high_intent",
                            "subject": "Resources to help {company} succeed",
                            "list_id": "high_intent_nurture"
                        }
                    },
                    {
                        "action_type": "add_tag",
                        "config": {
                            "tag": "high_intent"
                        }
                    }
                ]
            }
        },
        {
            "action_type": "update_hubspot",
            "config": {
                "properties": {
                    "lead_status": "Marketing Qualified",
                    "last_marketing_contact": datetime.utcnow().isoformat(),
                    "lead_score": "{score}"
                }
            }
        },
        {
            "action_type": "webhook",
            "config": {
                "url": "https://api.company.com/webhooks/high-score-lead",
                "method": "POST",
                "headers": {
                    "Authorization": "Bearer webhook_token"
                }
            }
        }
    ],
    "is_active": True,
    "max_retries": 2,
    "retry_delay": 600
}

# Example 3: Email Engagement Re-engagement Campaign
EMAIL_ENGAGEMENT_WORKFLOW = {
    "name": "Email Engagement Re-engagement",
    "description": "Re-engage leads based on email interaction patterns",
    "trigger_type": "email_opened",
    "trigger_config": {
        "campaigns": ["newsletter", "product_updates"]
    },
    "steps": [
        {
            "action_type": "update_score",
            "config": {
                "action": "add",
                "value": 3
            }
        },
        {
            "action_type": "condition",
            "config": {
                "condition": "context.get('clicked', False)",
                "true_path": [
                    {
                        "action_type": "update_score",
                        "config": {
                            "action": "add",
                            "value": 7
                        }
                    },
                    {
                        "action_type": "add_tag",
                        "config": {
                            "tag": "highly_engaged"
                        }
                    },
                    {
                        "action_type": "send_email",
                        "config": {
                            "template": "high_engagement_follow_up",
                            "subject": "Thanks for your interest, {first_name}!"
                        }
                    }
                ],
                "false_path": [
                    {
                        "action_type": "add_tag",
                        "config": {
                            "tag": "email_opener"
                        }
                    }
                ]
            }
        }
    ],
    "is_active": True,
    "max_retries": 1,
    "retry_delay": 300
}

# Example 4: Abandoned Cart Recovery (E-commerce)
ABANDONED_CART_WORKFLOW = {
    "name": "Abandoned Cart Recovery",
    "description": "Multi-channel recovery sequence for abandoned shopping carts",
    "trigger_type": "tag_added",
    "trigger_config": {
        "tag": "abandoned_cart"
    },
    "steps": [
        {
            "action_type": "wait",
            "config": {
                "duration": 3600  # 1 hour
            }
        },
        {
            "action_type": "send_email",
            "config": {
                "template": "abandoned_cart_email_1",
                "subject": "You left something behind, {first_name}",
                "list_id": "abandoned_cart_recovery"
            }
        },
        {
            "action_type": "wait",
            "config": {
                "duration": 86400  # 1 day
            }
        },
        {
            "action_type": "send_email",
            "config": {
                "template": "abandoned_cart_email_2",
                "subject": "Don't miss out - 10% off your cart",
                "list_id": "abandoned_cart_recovery"
            }
        },
        {
            "action_type": "wait",
            "config": {
                "duration": 172800  # 2 days
            }
        },
        {
            "action_type": "send_sms",
            "config": {
                "message": "Hi {first_name}! Your cart is expiring soon. Complete your purchase with code SAVE10 for 10% off."
            },
            "condition": "lead.phone is not None and 'sms_opt_in' in lead.tags"
        },
        {
            "action_type": "wait",
            "config": {
                "duration": 259200  # 3 days
            }
        },
        {
            "action_type": "send_email",
            "config": {
                "template": "abandoned_cart_email_final",
                "subject": "Last chance - Your items are going fast!",
                "list_id": "abandoned_cart_recovery"
            }
        },
        {
            "action_type": "remove_tag",
            "config": {
                "tag": "abandoned_cart"
            }
        },
        {
            "action_type": "add_tag",
            "config": {
                "tag": "cart_recovery_completed"
            }
        }
    ],
    "is_active": True,
    "max_retries": 3,
    "retry_delay": 1800
}

# Example 5: Lifecycle Stage Progression
LIFECYCLE_PROGRESSION_WORKFLOW = {
    "name": "Lifecycle Stage Progression",
    "description": "Automated progression through lifecycle stages with targeted content",
    "trigger_type": "lifecycle_changed",
    "trigger_config": {},
    "steps": [
        {
            "action_type": "condition",
            "config": {
                "condition": "context.get('new_stage') == 'marketing_qualified_lead'",
                "true_path": [
                    {
                        "action_type": "send_email",
                        "config": {
                            "template": "mql_welcome",
                            "subject": "Ready to see our solution in action, {first_name}?",
                            "list_id": "mql_nurture"
                        }
                    },
                    {
                        "action_type": "create_deal",
                        "config": {
                            "deal_properties": {
                                "dealname": "{first_name} {last_name} - MQL",
                                "dealstage": "appointmentscheduled",
                                "amount": "10000"
                            }
                        }
                    },
                    {
                        "action_type": "webhook",
                        "config": {
                            "url": "https://api.company.com/webhooks/new-mql",
                            "method": "POST"
                        }
                    }
                ],
                "false_path": [
                    {
                        "action_type": "send_email",
                        "config": {
                            "template": "lifecycle_change_general",
                            "subject": "Your journey with us continues, {first_name}"
                        }
                    }
                ]
            }
        },
        {
            "action_type": "update_hubspot",
            "config": {
                "properties": {
                    "lifecyclestage": "{new_stage}",
                    "hs_lead_status": "In Progress"
                }
            }
        },
        {
            "action_type": "add_tag",
            "config": {
                "tag": "lifecycle_updated"
            }
        }
    ],
    "is_active": True,
    "max_retries": 2,
    "retry_delay": 300
}

# Example 6: Product Interest Based Nurturing
PRODUCT_INTEREST_WORKFLOW = {
    "name": "Product Interest Nurturing",
    "description": "Targeted nurturing based on product interest and behavior",
    "trigger_type": "tag_added",
    "trigger_config": {
        "tags": ["product_a_interest", "product_b_interest", "enterprise_interest"]
    },
    "steps": [
        {
            "action_type": "condition",
            "config": {
                "condition": "'enterprise_interest' in lead.tags",
                "true_path": [
                    {
                        "action_type": "send_email",
                        "config": {
                            "template": "enterprise_solution_overview",
                            "subject": "Enterprise Solutions for {company}",
                            "list_id": "enterprise_prospects"
                        }
                    },
                    {
                        "action_type": "update_score",
                        "config": {
                            "action": "add",
                            "value": 20
                        }
                    },
                    {
                        "action_type": "create_deal",
                        "config": {
                            "deal_properties": {
                                "dealname": "{company} - Enterprise Opportunity",
                                "dealstage": "qualifiedtobuy",
                                "amount": "50000",
                                "deal_type": "Enterprise"
                            }
                        }
                    }
                ],
                "false_path": [
                    {
                        "action_type": "send_email",
                        "config": {
                            "template": "product_specific_nurture",
                            "subject": "See how {company} can benefit from our solution"
                        }
                    },
                    {
                        "action_type": "update_score",
                        "config": {
                            "action": "add",
                            "value": 10
                        }
                    }
                ]
            }
        },
        {
            "action_type": "wait",
            "config": {
                "duration": 604800  # 7 days
            }
        },
        {
            "action_type": "send_email",
            "config": {
                "template": "case_study_relevant",
                "subject": "How companies like {company} achieved success",
                "list_id": "product_interest_nurture"
            }
        },
        {
            "action_type": "add_tag",
            "config": {
                "tag": "product_nurture_sent"
            }
        }
    ],
    "is_active": True,
    "max_retries": 2,
    "retry_delay": 600
}

# Collection of all sample workflows
SAMPLE_WORKFLOWS = [
    WELCOME_SEQUENCE_WORKFLOW,
    LEAD_SCORING_WORKFLOW,
    EMAIL_ENGAGEMENT_WORKFLOW,
    ABANDONED_CART_WORKFLOW,
    LIFECYCLE_PROGRESSION_WORKFLOW,
    PRODUCT_INTEREST_WORKFLOW
]

# Sample leads for testing
SAMPLE_LEADS = [
    {
        "email": "john.doe@techcorp.com",
        "first_name": "John",
        "last_name": "Doe",
        "company": "TechCorp",
        "job_title": "CTO",
        "phone": "+1-555-0123",
        "source": "website_form",
        "custom_properties": {
            "company_size": "Enterprise",
            "industry": "Technology",
            "annual_revenue": "10M-50M"
        },
        "tags": ["enterprise_interest", "high_intent"]
    },
    {
        "email": "sarah.johnson@startupxyz.com",
        "first_name": "Sarah",
        "last_name": "Johnson",
        "company": "StartupXYZ",
        "job_title": "Marketing Director",
        "phone": "+1-555-0124",
        "source": "landing_page",
        "custom_properties": {
            "company_size": "Small",
            "industry": "SaaS",
            "annual_revenue": "1M-5M"
        },
        "tags": ["product_a_interest", "newsletter_subscriber"]
    },
    {
        "email": "mike.chen@growth.io",
        "first_name": "Mike",
        "last_name": "Chen",
        "company": "Growth.io",
        "job_title": "VP of Sales",
        "phone": "+1-555-0125",
        "source": "webinar",
        "custom_properties": {
            "company_size": "Medium",
            "industry": "Marketing",
            "annual_revenue": "5M-10M"
        },
        "tags": ["webinar_attendee", "high_engagement"]
    },
    {
        "email": "lisa.martinez@retailplus.com",
        "first_name": "Lisa",
        "last_name": "Martinez",
        "company": "RetailPlus",
        "job_title": "CEO",
        "phone": "+1-555-0126",
        "source": "referral",
        "custom_properties": {
            "company_size": "Large",
            "industry": "Retail",
            "annual_revenue": "50M+"
        },
        "tags": ["abandoned_cart", "email_opener"]
    },
    {
        "email": "david.wilson@consulting.biz",
        "first_name": "David",
        "last_name": "Wilson",
        "company": "Wilson Consulting",
        "job_title": "Principal Consultant",
        "source": "google_ads",
        "custom_properties": {
            "company_size": "Small",
            "industry": "Consulting",
            "annual_revenue": "500K-1M"
        },
        "tags": ["newsletter_subscriber"]
    }
]

# Scoring rules configuration
SAMPLE_SCORING_RULES = [
    {
        "name": "Enterprise Email Domain",
        "condition": "email and not any(domain in email.split('@')[1] for domain in ['gmail.com', 'yahoo.com', 'hotmail.com'])",
        "points": 10,
        "description": "Business email domain (not personal)"
    },
    {
        "name": "Decision Maker Title",
        "condition": "job_title and any(title in job_title.lower() for title in ['ceo', 'cto', 'vp', 'director', 'head'])",
        "points": 15,
        "description": "Senior decision maker role"
    },
    {
        "name": "Enterprise Company Size",
        "condition": "custom_properties.get('company_size') in ['Large', 'Enterprise']",
        "points": 20,
        "description": "Large company size"
    },
    {
        "name": "High Revenue Company",
        "condition": "custom_properties.get('annual_revenue') in ['50M+', '10M-50M']",
        "points": 15,
        "description": "High annual revenue"
    },
    {
        "name": "Technology Industry",
        "condition": "custom_properties.get('industry') in ['Technology', 'SaaS', 'Software']",
        "points": 10,
        "description": "Technology-focused industry"
    },
    {
        "name": "High Intent Tags",
        "condition": "any(tag in ['enterprise_interest', 'high_intent', 'demo_request'] for tag in tags)",
        "points": 25,
        "description": "High purchase intent indicators"
    },
    {
        "name": "Engagement Tags",
        "condition": "any(tag in ['email_opener', 'webinar_attendee', 'content_downloaded'] for tag in tags)",
        "points": 8,
        "description": "Engagement activity indicators"
    },
    {
        "name": "Complete Profile",
        "condition": "first_name and last_name and company and job_title and phone",
        "points": 12,
        "description": "Complete contact information"
    }
]