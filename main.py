import asyncio
import logging
import sys
from telegram import BotCommand
from telegram.ext import Application, CommandHandler, CallbackQueryHandler

from config import config
from database import db_manager
from bot import (
    start_handler,
    menu_handler,
    help_handler,
    add_handler,
    remove_handler,
    list_handler,
    menu_callback_handler,
    WalletTracker,
    start_health_server
)

# Configure Log Levels
logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO
)
logger = logging.getLogger("CryptoTrackerMain")

tracker = WalletTracker()

async def post_init(application: Application):
    """Lifecycle hook executed when the bot application starts up."""
    logger.info("Initializing PostgreSQL connection pool and verifying schema...")
    await db_manager.init_pool()

    logger.info("Setting permanent Telegram Bot Command Menu...")
    try:
        await application.bot.set_my_commands([
            BotCommand("start", "Launch bot & show welcome dashboard"),
            BotCommand("menu", "Summon interactive menu dashboard"),
            BotCommand("add", "Track a new crypto wallet address"),
            BotCommand("remove", "Delete a wallet from tracking"),
            BotCommand("list", "Display all your tracked wallets"),
            BotCommand("help", "View tracking syntax & guides")
        ])
        logger.info("Permanent Bot Command Menu configured successfully.")
    except Exception as e:
        logger.warning(f"Could not set permanent bot commands: {e}")

    logger.info("Starting background crypto wallet polling tracker...")
    # Spawn the background asynchronous worker
    asyncio.create_task(tracker.start(application.bot))

    logger.info("Starting embedded HTTP health check server for cloud platform probes...")
    asyncio.create_task(start_health_server())

async def post_stop(application: Application):
    """Lifecycle hook executed when the bot application shuts down."""
    logger.info("Stopping background tracker...")
    tracker.stop()
    await db_manager.close_pool()

def main():
    logger.info("Initializing Crypto Wallet Tracker Bot Application...")
    config.validate()

    if not config.TELEGRAM_BOT_TOKEN or config.TELEGRAM_BOT_TOKEN == "your_telegram_bot_token_here":
        logger.error("❌ TELEGRAM_BOT_TOKEN is missing or is set to placeholder in .env!")
        logger.error("Please create a Telegram Bot via @BotFather, obtain the token, and add it to your .env file.")
        sys.exit(1)

    # Build Telegram Application
    application = (
        Application.builder()
        .token(config.TELEGRAM_BOT_TOKEN)
        .post_init(post_init)
        .post_stop(post_stop)
        .build()
    )

    # Register Handlers
    application.add_handler(CommandHandler("start", start_handler))
    application.add_handler(CommandHandler("menu", menu_handler))
    application.add_handler(CommandHandler("help", help_handler))
    application.add_handler(CommandHandler("add", add_handler))
    application.add_handler(CommandHandler("remove", remove_handler))
    application.add_handler(CommandHandler("list", list_handler))
    application.add_handler(CallbackQueryHandler(menu_callback_handler, pattern="^menu_"))

    logger.info("Bot is built and ready! Starting polling...")
    try:
        application.run_polling(drop_pending_updates=True)
    except KeyboardInterrupt:
        logger.info("Keyboard interrupt received. Exiting...")
    except Exception as e:
        logger.error(f"Error running bot application: {e}", exc_info=True)

if __name__ == "__main__":
    main()
