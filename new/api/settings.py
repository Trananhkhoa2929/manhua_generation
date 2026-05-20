from pathlib import Path
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(Path(__file__).resolve().parent / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # RunPod — Common
    runpod_api_key: str = Field(default="", validation_alias="RUNPOD_API_KEY")
    runpod_base_url: str = Field(default="https://api.runpod.ai/v2", validation_alias="RUNPOD_BASE_URL")
    runpod_poll_interval: float = Field(default=1.5, validation_alias="RUNPOD_POLL_INTERVAL")
    runpod_max_wait: int = Field(default=600, validation_alias="RUNPOD_MAX_WAIT")
    runpod_timeout: float = Field(default=30.0, validation_alias="RUNPOD_TIMEOUT")

    # RunPod — Per-model Endpoint IDs
    # Fallback: if a specific endpoint is empty, use the default one
    runpod_endpoint_id: str = Field(default="", validation_alias="RUNPOD_ENDPOINT_ID")
    flux_endpoint_id: str = Field(default="", validation_alias="FLUX_ENDPOINT_ID")
    zimage_turbo_endpoint_id: str = Field(default="", validation_alias="ZIMAGE_TURBO_ENDPOINT_ID")
    zimage_endpoint_id: str = Field(default="", validation_alias="ZIMAGE_ENDPOINT_ID")
    qwen_endpoint_id: str = Field(default="", validation_alias="QWEN_ENDPOINT_ID")
    comfyui_endpoint_id: str = Field(default="", validation_alias="COMFYUI_ENDPOINT_ID")
    lora_trainer_endpoint_id: str = Field(default="", validation_alias="LORA_TRAINER_ENDPOINT_ID")

    # Dev / Mock
    dev_mock_mode: bool = Field(default=True, validation_alias="DEV_MOCK_MODE")

    # Frontend CORS
    frontend_urls_raw: str = Field(default="http://localhost:3001", validation_alias="FRONTEND_URLS")

    @property
    def frontend_urls(self) -> list[str]:
        return [u.strip() for u in self.frontend_urls_raw.split(",") if u.strip()]

    def get_endpoint_id(self, model: str) -> str:
        """Resolve the RunPod endpoint ID for a given model name."""
        mapping = {
            "flux": self.flux_endpoint_id,
            "zimage-turbo": self.zimage_turbo_endpoint_id,
            "zimage": self.zimage_endpoint_id,
            "qwen": self.qwen_endpoint_id,
            "comfyui": self.comfyui_endpoint_id,
            "refine": self.zimage_endpoint_id,
        }
        specific = mapping.get(model, "")
        return specific or self.runpod_endpoint_id

    @property
    def runpod_mock_mode(self) -> bool:
        if not self.dev_mock_mode:
            return False
        if not self.runpod_api_key:
            return True
        has_any_endpoint = any([
            self.runpod_endpoint_id,
            self.qwen_endpoint_id,
            self.zimage_turbo_endpoint_id,
            self.zimage_endpoint_id,
            self.comfyui_endpoint_id,
        ])
        if not has_any_endpoint:
            return True
        placeholders = {"your-runpod-api-key", "your-endpoint-id"}
        return self.runpod_api_key in placeholders or self.runpod_endpoint_id in placeholders


settings = Settings()
