from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables or .env file."""

    # Database
    database_url: str = (
        "postgresql+asyncpg://taskuser:taskpass@localhost:5433/taskmanager"
    )

    # JWT
    secret_key: str = "dev-secret-key-change-in-production"
    algorithm: str = "HS256"
    access_token_expire_minutes: int = 60 * 24  # 24 hours

    # CORS
    cors_origins: str = "http://localhost:5173"

    @property
    def cors_origins_list(self) -> list[str]:
        """Return CORS origins as a parsed list.

        The `cors_origins` setting stores one or more origins as a comma-separated
        string (for example: "http://localhost:5173, https://example.com").
        This property splits that string on commas, strips surrounding whitespace
        from each entry, and returns a list of non-empty origin strings suitable
        for FastAPI's CORS configuration.

        Returns:
            list[str]: A list of origin URLs. If `cors_origins` is empty,
            an empty list is returned.

        Example:
            >>> settings.cors_origins = 'http://localhost:5173, https://app.example.com'
            >>> settings.cors_origins_list
            ['http://localhost:5173', 'https://app.example.com']
        """
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    model_config = SettingsConfigDict(
        env_file=".env",
        case_sensitive=False,
    )


settings = Settings()
