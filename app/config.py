from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "Pagsmile Payment Gateway API"
    database_url: str = "sqlite:///./payments.db"
    pagsmile_base_url: str = "https://gateway-test.pagsmile.com"
    pagsmile_app_id: str = "test_app_id"
    pagsmile_security_key: str = "test_security_key"
    pagsmile_notify_url: str = "https://example.com/webhooks/pagsmile"
    pagsmile_mock_mode: bool = True

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")


settings = Settings()