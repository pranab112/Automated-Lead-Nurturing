import httpx
from typing import Dict, List, Optional, Any
from datetime import datetime
from app.core.config import settings
from loguru import logger


class HubSpotError(Exception):
    pass


class HubSpotClient:
    def __init__(self, api_key: Optional[str] = None):
        self.api_key = api_key or settings.hubspot_api_key
        self.base_url = settings.hubspot_base_url
        self.headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json"
        }
        
        if not self.api_key:
            logger.warning("HubSpot API key not provided")
    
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
                logger.error(f"HubSpot API error: {e}")
                raise HubSpotError(f"HubSpot API error: {e}")
    
    async def create_contact(self, contact_data: Dict[str, Any]) -> Dict[str, Any]:
        """Create a new contact in HubSpot"""
        payload = {
            "properties": contact_data
        }
        
        result = await self._make_request(
            "POST", 
            "/crm/v3/objects/contacts",
            json=payload
        )
        
        logger.info(f"Created HubSpot contact: {result['id']}")
        return result
    
    async def update_contact(self, contact_id: str, contact_data: Dict[str, Any]) -> Dict[str, Any]:
        """Update an existing contact in HubSpot"""
        payload = {
            "properties": contact_data
        }
        
        result = await self._make_request(
            "PATCH",
            f"/crm/v3/objects/contacts/{contact_id}",
            json=payload
        )
        
        logger.info(f"Updated HubSpot contact: {contact_id}")
        return result
    
    async def get_contact_by_email(self, email: str) -> Optional[Dict[str, Any]]:
        """Get a contact by email address"""
        try:
            result = await self._make_request(
                "GET",
                f"/crm/v3/objects/contacts/{email}",
                params={"idProperty": "email"}
            )
            return result
        except HubSpotError:
            return None
    
    async def get_contact(self, contact_id: str) -> Optional[Dict[str, Any]]:
        """Get a contact by ID"""
        try:
            result = await self._make_request(
                "GET",
                f"/crm/v3/objects/contacts/{contact_id}"
            )
            return result
        except HubSpotError:
            return None
    
    async def list_contacts(self, limit: int = 100, after: Optional[str] = None) -> Dict[str, Any]:
        """List contacts with pagination"""
        params = {"limit": limit}
        if after:
            params["after"] = after
            
        return await self._make_request(
            "GET",
            "/crm/v3/objects/contacts",
            params=params
        )
    
    async def add_contact_to_list(self, list_id: str, contact_ids: List[str]) -> Dict[str, Any]:
        """Add contacts to a static list"""
        payload = {
            "objectIds": contact_ids
        }
        
        return await self._make_request(
            "PUT",
            f"/contacts/v1/lists/{list_id}/add",
            json=payload
        )
    
    async def create_deal(self, deal_data: Dict[str, Any], contact_id: Optional[str] = None) -> Dict[str, Any]:
        """Create a deal in HubSpot"""
        payload = {
            "properties": deal_data
        }
        
        if contact_id:
            payload["associations"] = [
                {
                    "to": {"id": contact_id},
                    "types": [{"associationCategory": "HUBSPOT_DEFINED", "associationTypeId": 3}]
                }
            ]
        
        result = await self._make_request(
            "POST",
            "/crm/v3/objects/deals",
            json=payload
        )
        
        logger.info(f"Created HubSpot deal: {result['id']}")
        return result
    
    async def log_activity(self, contact_id: str, activity_type: str, activity_data: Dict[str, Any]) -> Dict[str, Any]:
        """Log an activity/engagement for a contact"""
        payload = {
            "engagement": {
                "active": True,
                "type": activity_type.upper(),
                "timestamp": int(datetime.now().timestamp() * 1000)
            },
            "associations": {
                "contactIds": [contact_id]
            },
            "metadata": activity_data
        }
        
        result = await self._make_request(
            "POST",
            "/engagements/v1/engagements",
            json=payload
        )
        
        logger.info(f"Logged HubSpot activity for contact {contact_id}: {activity_type}")
        return result
    
    async def get_contact_timeline(self, contact_id: str) -> List[Dict[str, Any]]:
        """Get contact's activity timeline"""
        result = await self._make_request(
            "GET",
            f"/contacts/v1/contact/vid/{contact_id}/profile"
        )
        
        return result.get("timeline", [])
    
    async def update_contact_score(self, contact_id: str, score: float) -> Dict[str, Any]:
        """Update contact's lead score"""
        return await self.update_contact(contact_id, {"hubspotscore": str(score)})


# Singleton instance
hubspot_client = HubSpotClient()