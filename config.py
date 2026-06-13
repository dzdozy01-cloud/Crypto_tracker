import os
import logging
from typing import List
from dotenv import load_dotenv

# Load environment variables from .env file if present
load_dotenv()

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO
)
logger = logging.getLogger("CryptoTrackerConfig")

class Config:
    # Telegram
    TELEGRAM_BOT_TOKEN: str = os.getenv("TELEGRAM_BOT_TOKEN", "")
    _chat_ids_str: str = os.getenv("TELEGRAM_CHAT_IDS", "")
    TELEGRAM_CHAT_IDS: List[int] = [
        int(cid.strip()) for cid in _chat_ids_str.split(",") if cid.strip().isdigit()
    ]

    # Database
    # Support Northflank Postgres injected variables, DATABASE_URL, or DATABASE_URI
    DATABASE_URL: str = (
        os.getenv("DATABASE_URL") or 
        os.getenv("POSTGRES_URL") or 
        os.getenv("POSTGRESQL_URL") or 
        os.getenv("DATABASE_URI") or 
        ""
    )

    # Blockchain Explorer APIs
    BTC_API_PROVIDER: str = os.getenv("BTC_API_PROVIDER", "blockstream").lower()
    
    ETHERSCAN_API_KEY: str = os.getenv("ETHERSCAN_API_KEY", "")
    BSCSCAN_API_KEY: str = os.getenv("BSCSCAN_API_KEY", "")

    SOLANA_RPC_URL: str = os.getenv("SOLANA_RPC_URL", "https://api.mainnet-beta.solana.com")
    HELIUS_API_KEY: str = os.getenv("HELIUS_API_KEY", "")

    TRONGRID_API_KEY: str = os.getenv("TRONGRID_API_KEY", "")

    # Bot logic
    POLLING_INTERVAL: int = int(os.getenv("POLLING_INTERVAL", "60"))

    @classmethod
    def validate(cls):
        """Validates critical environment variables."""
        if not cls.TELEGRAM_BOT_TOKEN or cls.TELEGRAM_BOT_TOKEN == "your_telegram_bot_token_here":
            logger.warning("TELEGRAM_BOT_TOKEN is not set or is set to placeholder.")
        
        if not cls.DATABASE_URL or cls.DATABASE_URL == "postgresql://postgres:password@db.your-project-ref.supabase.co:5432/postgres":
            logger.warning("DATABASE_URL is missing or set to placeholder. Will use local JSON fallback storage for testing.")

config = Config()
