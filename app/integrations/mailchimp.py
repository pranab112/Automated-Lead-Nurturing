import httpx
from typing import Dict, List, Optional, Any
from datetime import datetime
from app.core.config import settings
from loguru import logger
import base64


class MailchimpError(Exception):
    pass


class MailchimpClient:
    def __init__(self, api_key: Optional[str] = None, server_prefix: Optional[str] = None):
        self.api_key = api_key or settings.mailchimp_api_key
        self.server_prefix = server_prefix or settings.mailchimp_server_prefix
        self.base_url = f"https://{self.server_prefix}.api.mailchimp.com/3.0"
        
        if not self.api_key:
            logger.warning("Mailchimp API key not provided")
            return
            
        # Create basic auth header
        auth_string = f"anystring:{self.api_key}"
        auth_bytes = auth_string.encode('ascii')
        auth_b64 = base64.b64encode(auth_bytes).decode('ascii')
        
        self.headers = {
            "Authorization": f"Basic {auth_b64}",
            "Content-Type": "application/json"
        }
    
    async def _make_request(self, method: str, endpoint: str, **kwargs) -> Dict[str, Any]:
        url = f"{self.base_url}{endpoint}"
        
        async with httpx.AsyncClient() as client:
            try:
                response = await client.request(
                    method=method,
                    url=url,
                    headers=self.headers,
                    **kwargs
                )
                response.raise_for_status()
                return response.json()
            except httpx.HTTPError as e:
                logger.error(f"Mailchimp API error: {e}")
                raise MailchimpError(f"Mailchimp API error: {e}")
    
    async def get_lists(self) -> List[Dict[str, Any]]:
        """Get all mailing lists"""
        result = await self._make_request("GET", "/lists")
        return result.get("lists", [])
    
    async def add_subscriber(self, list_id: str, email: str, merge_fields: Dict[str, Any] = None, tags: List[str] = None) -> Dict[str, Any]:
        """Add or update a subscriber to a list"""
        payload = {
            "email_address": email,
            "status": "subscribed"
        }
        
        if merge_fields:
            payload["merge_fields"] = merge_fields
            
        if tags:
            payload["tags"] = tags
        
        try:
            # Try to add as new subscriber
            result = await self._make_request(
                "POST",
                f"/lists/{list_id}/members",
                json=payload
            )
            logger.info(f"Added new subscriber to Mailchimp: {email}")
        except MailchimpError:
            # If subscriber exists, update them instead
            subscriber_hash = self._get_subscriber_hash(email)
            payload["status"] = "subscribed"  # Ensure they're subscribed
            
            result = await self._make_request(
                "PUT",
                f"/lists/{list_id}/members/{subscriber_hash}",
                json=payload
            )
            logger.info(f"Updated existing subscriber in Mailchimp: {email}")
        
        return result
    
    async def update_subscriber(self, list_id: str, email: str, merge_fields: Dict[str, Any] = None, tags: List[str] = None) -> Dict[str, Any]:
        """Update an existing subscriber"""
        subscriber_hash = self._get_subscriber_hash(email)
        
        payload = {}
        if merge_fields:
            payload["merge_fields"] = merge_fields
        if tags:
            payload["tags"] = tags
        
        result = await self._make_request(
            "PATCH",
            f"/lists/{list_id}/members/{subscriber_hash}",
            json=payload
        )
        
        logger.info(f"Updated Mailchimp subscriber: {email}")
        return result
    
    async def get_subscriber(self, list_id: str, email: str) -> Optional[Dict[str, Any]]:
        """Get subscriber information"""
        subscriber_hash = self._get_subscriber_hash(email)
        
        try:
            result = await self._make_request(
                "GET",
                f"/lists/{list_id}/members/{subscriber_hash}"
            )
            return result
        except MailchimpError:
            return None
    
    async def create_campaign(self, campaign_data: Dict[str, Any]) -> Dict[str, Any]:
        """Create an email campaign"""
        result = await self._make_request(
            "POST",
            "/campaigns",
            json=campaign_data
        )
        
        logger.info(f"Created Mailchimp campaign: {result['id']}")
        return result
    
    async def send_campaign(self, campaign_id: str) -> Dict[str, Any]:
        """Send a campaign"""
        result = await self._make_request(
            "POST",
            f"/campaigns/{campaign_id}/actions/send"
        )
        
        logger.info(f"Sent Mailchimp campaign: {campaign_id}")
        return result
    
    async def create_automation(self, automation_data: Dict[str, Any]) -> Dict[str, Any]:
        """Create an automation workflow"""
        result = await self._make_request(
            "POST",
            "/automations",
            json=automation_data
        )
        
        logger.info(f"Created Mailchimp automation: {result['id']}")
        return result
    
    async def add_subscriber_to_automation(self, workflow_id: str, email: str) -> Dict[str, Any]:
        """Add a subscriber to an automation workflow"""
        payload = {
            "email_address": email
        }
        
        result = await self._make_request(
            "POST",
            f"/automations/{workflow_id}/emails/{workflow_id}/queue",
            json=payload
        )
        
        logger.info(f"Added subscriber to Mailchimp automation: {email}")
        return result
    
    async def get_campaign_reports(self, campaign_id: str) -> Dict[str, Any]:
        """Get campaign performance reports"""
        result = await self._make_request(
            "GET",
            f"/reports/{campaign_id}"
        )
        return result
    
    async def get_list_activity(self, list_id: str, count: int = 10) -> List[Dict[str, Any]]:
        """Get recent list activity"""
        result = await self._make_request(
            "GET",
            f"/lists/{list_id}/activity",
            params={"count": count}
        )
        return result.get("activity", [])
    
    async def add_tags_to_subscriber(self, list_id: str, email: str, tags: List[str]) -> Dict[str, Any]:
        """Add tags to a subscriber"""
        subscriber_hash = self._get_subscriber_hash(email)
        
        payload = {
            "tags": [{"name": tag, "status": "active"} for tag in tags]
        }
        
        result = await self._make_request(
            "POST",
            f"/lists/{list_id}/members/{subscriber_hash}/tags",
            json=payload
        )
        
        logger.info(f"Added tags to Mailchimp subscriber {email}: {tags}")
        return result
    
    def _get_subscriber_hash(self, email: str) -> str:
        """Generate MD5 hash of email for Mailchimp API"""
        import hashlib
        return hashlib.md5(email.lower().encode()).hexdigest()


# Singleton instance
mailchimp_client = MailchimpClient()