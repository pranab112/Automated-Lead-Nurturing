from pydantic_settings import BaseSettings
from pydantic import Field
from typing import Optional


class Settings(BaseSettings):
    # Database
    database_url: str = Field(..., env="DATABASE_URL")
    
    # Redis
    redis_url: str = Field(..., env="REDIS_URL")
    
    # HubSpot
    hubspot_api_key: Optional[str] = Field(None, env="HUBSPOT_API_KEY")
    hubspot_base_url: str = Field("https://api.hubapi.com", env="HUBSPOT_BASE_URL")
    
    # Mailchimp
    mailchimp_api_key: Optional[str] = Field(None, env="MAILCHIMP_API_KEY")
    mailchimp_server_prefix: str = Field("us1", env="MAILCHIMP_SERVER_PREFIX")
    
    # Twilio
    twilio_account_sid: Optional[str] = Field(None, env="TWILIO_ACCOUNT_SID")
    twilio_auth_token: Optional[str] = Field(None, env="TWILIO_AUTH_TOKEN")
    twilio_phone_number: Optional[str] = Field(None, env="TWILIO_PHONE_NUMBER")
    
    # Application
    secret_key: str = Field(..., env="SECRET_KEY")
    debug: bool = Field(False, env="DEBUG")
    log_level: str = Field("INFO", env="LOG_LEVEL")
    
    class Config:
        env_file = ".env"


settings = Settings()