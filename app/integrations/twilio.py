import httpx
from typing import Dict, Optional, Any
from datetime import datetime
from app.core.config import settings
from loguru import logger
import base64


class TwilioError(Exception):
    pass


class TwilioClient:
    def __init__(self, account_sid: Optional[str] = None, auth_token: Optional[str] = None, phone_number: Optional[str] = None):
        self.account_sid = account_sid or settings.twilio_account_sid
        self.auth_token = auth_token or settings.twilio_auth_token
        self.phone_number = phone_number or settings.twilio_phone_number
        self.base_url = f"https://api.twilio.com/2010-04-01/Accounts/{self.account_sid}"
        
        if not all([self.account_sid, self.auth_token, self.phone_number]):
            logger.warning("Twilio credentials not fully provided")
            return
        
        # Create basic auth header
        auth_string = f"{self.account_sid}:{self.auth_token}"
        auth_bytes = auth_string.encode('ascii')
        auth_b64 = base64.b64encode(auth_bytes).decode('ascii')
        
        self.headers = {
            "Authorization": f"Basic {auth_b64}",
            "Content-Type": "application/x-www-form-urlencoded"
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
                logger.error(f"Twilio API error: {e}")
                raise TwilioError(f"Twilio API error: {e}")
    
    async def send_sms(self, to: str, message: str, from_number: Optional[str] = None) -> Dict[str, Any]:
        """Send an SMS message"""
        data = {
            "To": to,
            "From": from_number or self.phone_number,
            "Body": message
        }
        
        result = await self._make_request(
            "POST",
            "/Messages.json",
            data=data
        )
        
        logger.info(f"Sent SMS to {to}: {result['sid']}")
        return result
    
    async def send_mms(self, to: str, message: str, media_url: str, from_number: Optional[str] = None) -> Dict[str, Any]:
        """Send an MMS message with media"""
        data = {
            "To": to,
            "From": from_number or self.phone_number,
            "Body": message,
            "MediaUrl": media_url
        }
        
        result = await self._make_request(
            "POST",
            "/Messages.json",
            data=data
        )
        
        logger.info(f"Sent MMS to {to}: {result['sid']}")
        return result
    
    async def make_call(self, to: str, twiml_url: str, from_number: Optional[str] = None) -> Dict[str, Any]:
        """Make a voice call"""
        data = {
            "To": to,
            "From": from_number or self.phone_number,
            "Url": twiml_url
        }
        
        result = await self._make_request(
            "POST",
            "/Calls.json",
            data=data
        )
        
        logger.info(f"Made call to {to}: {result['sid']}")
        return result
    
    async def get_message_status(self, message_sid: str) -> Dict[str, Any]:
        """Get the status of a message"""
        result = await self._make_request(
            "GET",
            f"/Messages/{message_sid}.json"
        )
        return result
    
    async def get_call_status(self, call_sid: str) -> Dict[str, Any]:
        """Get the status of a call"""
        result = await self._make_request(
            "GET",
            f"/Calls/{call_sid}.json"
        )
        return result
    
    async def list_messages(self, to: Optional[str] = None, from_number: Optional[str] = None, date_sent: Optional[str] = None, limit: int = 50) -> Dict[str, Any]:
        """List messages with optional filters"""
        params = {"PageSize": limit}
        
        if to:
            params["To"] = to
        if from_number:
            params["From"] = from_number
        if date_sent:
            params["DateSent"] = date_sent
        
        result = await self._make_request(
            "GET",
            "/Messages.json",
            params=params
        )
        return result
    
    async def validate_phone_number(self, phone_number: str) -> Dict[str, Any]:
        """Validate and lookup phone number information"""
        # Note: This uses Twilio Lookup API which has a different endpoint
        lookup_url = f"https://lookups.twilio.com/v1/PhoneNumbers/{phone_number}"
        
        async with httpx.AsyncClient() as client:
            try:
                response = await client.get(
                    lookup_url,
                    headers=self.headers
                )
                response.raise_for_status()
                return response.json()
            except httpx.HTTPError as e:
                logger.error(f"Twilio Lookup API error: {e}")
                raise TwilioError(f"Phone validation failed: {e}")
    
    async def create_messaging_service(self, friendly_name: str) -> Dict[str, Any]:
        """Create a messaging service for better delivery rates"""
        data = {
            "FriendlyName": friendly_name
        }
        
        result = await self._make_request(
            "POST",
            "/Messaging/Services.json",
            data=data
        )
        
        logger.info(f"Created Twilio messaging service: {result['sid']}")
        return result
    
    async def send_bulk_sms(self, recipients: list, message: str, from_number: Optional[str] = None) -> list:
        """Send SMS to multiple recipients"""
        results = []
        
        for recipient in recipients:
            try:
                result = await self.send_sms(recipient, message, from_number)
                results.append({"recipient": recipient, "success": True, "result": result})
            except TwilioError as e:
                logger.error(f"Failed to send SMS to {recipient}: {e}")
                results.append({"recipient": recipient, "success": False, "error": str(e)})
        
        logger.info(f"Sent bulk SMS to {len(recipients)} recipients")
        return results


# Singleton instance
twilio_client = TwilioClient()