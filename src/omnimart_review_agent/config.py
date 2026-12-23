from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    omnimart_site_base_url: str = Field(default="http://localhost:8080")
    omnimart_internal_base_url: str = Field(default="http://localhost:8081")
    omnimart_internal_api_key: str = Field(default="dev-internal-key")

    gateway_base_url: str | None = None
    gateway_api_key: str | None = None
    model_name: str = Field(default="gemini-2.5-flash")
    fallback_model_name: str = Field(default="gpt-4.1-mini")
    demo_mock_mode: bool = Field(default=True)

    google_api_key: str | None = None
    gcp_project_id: str | None = None
    bq_dataset_id: str | None = None


def load_settings() -> Settings:
    return Settings()
