"""Đọc cấu hình từ file backend/.env."""

from pydantic import Field
from pydantic_settings import BaseSettings


class Configuration(BaseSettings):
    db_host: str  # = "127.0.0.1"
    db_port: int  # = 3307
    db_name: str  # = "DADN261"
    db_user: str  # = "app"
    db_password: str  # = ""
    cors_origins: str  # = "http://localhost:5173"

    # Cấu hình JWT xác thực.
    jwt_secret_key: str = Field(min_length=32)
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 480
    auth_via_header: bool = False

    # Cấu hình Adafruit IO
    aio_username: str = ""
    aio_key: str = ""
    aio_mqtt_host: str = "io.adafruit.com"
    aio_mqtt_port: int = 8883
    aio_feed_limit: int = 10
    aio_feed_phan_hoi: str = "phan-hoi"
    aio_feed_trang_thai: str = "trang-thai"
    aio_feed_canh_bao: str = "canh-bao"
    command_timeout_seconds: float = 30.0
    alert_escalate_minutes: int = 15

    model_config = {"env_file": ".env", "extra": "ignore"}


config = Configuration()
