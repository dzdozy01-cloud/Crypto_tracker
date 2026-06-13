import asyncio
import logging
import html
from typing import Dict, Any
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
        self._is_running = True
        logger.info(f"Starting WalletTracker loop. Polling every {self.polling_interval}s.")
        while self._is_running:
            try:
                await self._poll_all_wallets(bot)
            except Exception as e:
                logger.error(f"Worker exception: {e}", exc_info=True)
            await asyncio.sleep(self.polling_interval)

    def stop(self):
        self._is_running = False
        logger.info("WalletTracker loop stopped.")

    async def _poll_all_wallets(self, bot: Bot):
        wallets = await db_manager.get_all_active_wallets()
        if not wallets:
            return

        for wallet in wallets:
            try:
                await self._check_wallet(bot, wallet)
            except Exception as e:
                logger.error(f"Error checking wallet: {e}")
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
        except ValueError:
            return

        latest_tx = await fetcher.get_latest_tx(address, network, label)
        if not latest_tx:
            return

        if latest_tx.tx_hash != last_tx_hash:
            logger.info(f"New transaction for {address} ({label}) on {network}: {latest_tx.tx_hash}")

            await db_manager.update_last_tx(wallet_id, latest_tx.tx_hash)
            await self._send_alert(bot, chat_id, latest_tx)

    async def _send_alert(self, bot: Bot, chat_id: int, tx_data: TxAlertData):
        """Builds and sends a clean, minimalist real-time alert message."""
        if tx_data.tx_type.lower() == "inbound":
            tx_type = "Inbound 🟢"
        elif tx_data.tx_type.lower() == "outbound":
            tx_type = "Outbound 🔴"
        else:
            tx_type = "Interaction 🔄"

        net = html.escape(tx_data.network)
        label = html.escape(tx_data.wallet_label)
        addr = html.escape(tx_data.wallet_address)
        amount = html.escape(tx_data.amount)
        url = tx_data.explorer_url

        alert_msg = (
            f"<b>Transaction Detected</b>\n\n"
            f"<b>Wallet:</b> {label}\n"
            f"<b>Network:</b> {net}\n"
            f"<b>Address:</b> <code>{addr}</code>\n"
            f"<b>Type:</b> {tx_type}\n"
            f"<b>Amount:</b> {amount}\n\n"
            f"<a href='{url}'>View Explorer</a>"
        )

        try:
            await bot.send_message(
                chat_id=chat_id,
                text=alert_msg,
                parse_mode=ParseMode.HTML,
                disable_web_page_preview=True
            )
        except Exception as e:
            logger.error(f"Alert send failed: {e}")
