import asyncio
import logging
import html
from typing import List, Dict, Any
from telegram import Bot
from telegram.constants import ParseMode

from config import config
from database import db_manager
from fetchers import get_fetcher_for_network, TxAlertData

logger = logging.getLogger("TrackerWorker")

class WalletTracker:
    """
    Background asynchronous worker that periodically polls blockchain APIs
    for new transactions on all tracked wallets.
    """
    def __init__(self):
        self.polling_interval = config.POLLING_INTERVAL
        self._is_running = False

    async def start(self, bot: Bot):
        """Starts the background polling loop."""
        self._is_running = True
        logger.info(f"Starting WalletTracker background loop. Polling every {self.polling_interval} seconds.")
        while self._is_running:
            try:
                await self._poll_all_wallets(bot)
            except Exception as e:
                logger.error(f"Unexpected exception in background polling worker: {e}", exc_info=True)
            
            # Wait for the next polling cycle
            await asyncio.sleep(self.polling_interval)

    def stop(self):
        """Stops the background worker."""
        self._is_running = False
        logger.info("WalletTracker background loop stopped.")

    async def _poll_all_wallets(self, bot: Bot):
        """Fetches all active wallets and checks them sequentially to respect rate limits."""
        wallets = await db_manager.get_all_active_wallets()
        if not wallets:
            return

        logger.info(f"Polling {len(wallets)} active tracked wallets...")

        for wallet in wallets:
            try:
                await self._check_wallet(bot, wallet)
            except Exception as e:
                addr = wallet.get("address", "UNKNOWN")
                logger.error(f"Error checking wallet {addr}: {e}")
            
            # Brief pause between individual wallet queries to gracefully spread API load
            await asyncio.sleep(0.5)

    async def _check_wallet(self, bot: Bot, wallet: Dict[str, Any]):
        wallet_id = wallet.get("id")
        chat_id = wallet.get("chat_id")
        network = wallet.get("network", "").upper()
        address = wallet.get("address", "")
        label = wallet.get("label", "")
        last_tx_hash = wallet.get("last_tx_hash", "")

        if not chat_id or not network or not address:
            return

        try:
            fetcher = get_fetcher_for_network(network)
        except ValueError as ve:
            logger.error(f"Invalid fetcher for network {network}: {ve}")
            return

        # Fetch latest transaction data
        latest_tx: TxAlertData = await fetcher.get_latest_tx(address, network, label)
        
        if not latest_tx:
            return

        # Check if transaction is new
        if latest_tx.tx_hash != last_tx_hash:
            logger.info(f"New transaction detected for {address} ({label}) on {network}: {latest_tx.tx_hash}")

            # 1. Update Database
            success = await db_manager.update_last_tx(wallet_id, latest_tx.tx_hash)
            if not success:
                logger.warning(f"Failed to update last_tx_hash for wallet {wallet_id} in database.")

            # 2. Send Telegram Alert
            await self._send_alert(bot, chat_id, latest_tx)

    async def _send_alert(self, bot: Bot, chat_id: int, tx_data: TxAlertData):
        """Builds and sends an elegant HTML real-time alert message to the user."""
        # Visual type formatting
        if tx_data.tx_type.lower() == "inbound":
            type_formatted = "🟢 <b>INBOUND</b> (Received)"
        elif tx_data.tx_type.lower() == "outbound":
            type_formatted = "🔴 <b>OUTBOUND</b> (Sent)"
        else:
            type_formatted = "🔄 <b>INTERACTION</b> (Contract / Swap)"

        # Safe HTML escaping
        net = html.escape(tx_data.network)
        label = html.escape(tx_data.wallet_label)
        addr = html.escape(tx_data.wallet_address)
        amount = html.escape(tx_data.amount)
        url = tx_data.explorer_url

        alert_msg = (
            "🚨 <b>NEW CRYPTO TRANSACTION DETECTED!</b> 🚨\n\n"
            f"🌐 <b>Network:</b> <code>{net}</code>\n"
            f"🏷 <b>Wallet Label:</b> <b>{label}</b>\n"
            f"🪙 <b>Address:</b> <code>{addr}</code>\n"
            f"🔄 <b>Type:</b> {type_formatted}\n"
            f"💰 <b>Amount:</b> <b>{amount}</b>\n\n"
            f"🔍 <a href='{url}'>View Details on Blockchain Explorer</a>"
        )

        try:
            # Note: link_preview_options is used in modern PTB v20+, but we can use disable_web_page_preview for compatibility
            await bot.send_message(
                chat_id=chat_id,
                text=alert_msg,
                parse_mode=ParseMode.HTML,
                disable_web_page_preview=True
            )
            logger.info(f"Alert sent successfully to chat {chat_id} for tx {tx_data.tx_hash}")
        except Exception as e:
            logger.error(f"Failed to send Telegram alert message to {chat_id}: {e}")
