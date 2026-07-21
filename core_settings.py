from zoneinfo import ZoneInfo

from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    API_KEY: str
    BASE_URL: str = "https://example.com"

    WEB_SERVER_HOST: str = "127.0.0.1"
    WEB_SERVER_PORT: int = 8081
    MAIN_BOT_PATH: str = "/webhook/main"
    OTHER_BOTS_PATH: str = "/webhook/bot/{bot_token}"
    REDIS_DSN: str = "redis://localhost:6379"
    REDIS_REPLICAS_DSN: str = "redis://localhost:6379"
    POSTING_REDIS_DSN: str = "redis://localhost:6379"
    STORE_REDIS_DSN: str = "redis://localhost:6379"
    CELERY_CORE_INTERVAL: bool = False
    CELERY_DB_URL: str = ""
    OTHER_BOTS_URL: str = f"{BASE_URL}{OTHER_BOTS_PATH}"
    DB_URL: str = ''
    SHARED_DB_URL: str = ''
    BOUNCER_DB_URL: str = ''
    STORE_DB_URL: str = ''
    POSTING_BOUNCER_DB_URL: str = ''
    MONGO_DB_URL: str = ''
    MONGO_DB_NAME: str = ''
    MONGOBETWEEN_DB_URL: str = ''
    IS_PROD: bool = False
    SKIP_INIT: bool = False
    SPACES_KEY: str = ''
    SPACES_SECRET: str = ''
    SPACES_REGION: str = 'fra1'
    SPACES_BUCKET: str = 'my-bucket'
    DEFAULT_TIMEZONE: ZoneInfo = ZoneInfo('Europe/Kyiv')
    MAIN_BOT_USERNAME: str = "my_traffic_bot"
    OFFICIAL_BOT_USERNAME: str = "my_official_bot"
    MAX_CREATIVES: int = 20
    FREE_SUBSCRIBE_DAYS: int = 30
    MAX_SUBS: int = 1000
    MAX_SIZE_WATERMARK: int = 20 * 1024 * 1024  # 20 mb
    MAX_SIZE_POST_FILE: int = 20 * 1024 * 1024  # 20 mb
    PAGINATION_ITEMS_PER_PAGE: int = 10
    MAX_GREETINGS: int = 10
    MAX_LINKS_IN_BRANCH: int = 5
    MAX_REGULAR_ACCEPT: int = 2
    MESSAGES_CHANNEL: str = "bot_messages"
    ACTIONS_CHANNEL: str = "bot_actions"
    BULK_REQUESTS_CHANNEL: str = "bot_bulk_requests"
    BULK_REQUESTS_ANALYZE_CHANNEL: str = "bot_bulk_analyze_requests"
    WORKER_MAX_CONCURRENCY: int = 5000
    ADMINS: list = []
    CRYPTOMUS_API_KEY: str = ''
    CRYPTOMUS_MERCHANT_ID: str = ''
    CRYPTOMUS_URL_WEBHOOK: str = ''
    LIQPAY_PUBLIC: str = ''
    LIQPAY_SECRET: str = ''
    LIQPAY_URL_WEBHOOK: str = ''
    SECRET_TOKEN: str = ''
    TELEGRAM_STARS_PRICE_MULTIPLIER: float = 1.6


settings = Settings(_env_file='.env', _env_file_encoding='utf-8')
