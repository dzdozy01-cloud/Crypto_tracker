import html
import logging
from telegram import Update
from telegram.ext import ContextTypes
from telegram.constants import ParseMode

from config import config
from database import db_manager
from utils.validators import validate_address, normalize_address, SUPPORTED_NETWORKS
from fetchers import get_fetcher_for_network

logger = logging.getLogger("TelegramHandlers")

def _is_authorized(chat_id: int) -> bool:
    """Checks if the user chat_id is allowed to use the bot."""
    if not config.TELEGRAM_CHAT_IDS:
        return True
    return chat_id in config.TELEGRAM_CHAT_IDS

async def start_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handles the /start command."""
    chat_id = update.effective_chat.id
    if not _is_authorized(chat_id):
        await update.message.reply_text("⛔️ You are not authorized to use this bot.")
        return

    welcome_text = (
        "🤖 <b>Welcome to Crypto Wallet Tracker Bot!</b> 📈\n\n"
        "I monitor specific cryptocurrency wallet addresses across multiple blockchains and send you <b>real-time alerts</b> the moment any transaction occurs.\n\n"
        "<b>Supported Networks:</b>\n"
        "• <code>BTC</code> - Bitcoin\n"
        "• <code>ETH</code> - Ethereum\n"
        "• <code>BNB</code> - Binance Smart Chain\n"
        "• <code>SOL</code> - Solana\n"
        "• <code>TRX</code> - TRON\n\n"
        "<b>Available Commands:</b>\n"
        "🟢 /add [network] [address] [optional_label] - Add a wallet to track\n"
        "🔴 /remove [address] - Stop tracking a wallet\n"
        "📋 /list - View your tracked wallets\n"
        "❓ /help - Show comprehensive instructions\n\n"
        "<i>Example:</i>\n"
        "<code>/add ETH 0x1234567890123456789012345678901234567890 Whale Wallet</code>"
    )
    await update.message.reply_text(welcome_text, parse_mode=ParseMode.HTML)

async def help_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handles the /help command."""
    chat_id = update.effective_chat.id
    if not _is_authorized(chat_id):
        return

    help_text = (
        "📖 <b>Crypto Tracker Bot Instructions</b>\n\n"
        "<b>Adding a Wallet:</b>\n"
        "Use <code>/add [network] [wallet_address] [label]</code>\n"
        "• Network must be one of: <code>BTC</code>, <code>ETH</code>, <code>BNB</code>, <code>SOL</code>, <code>TRX</code>.\n"
        "• Address is verified for exact format.\n"
        "• Label helps you recognize the wallet in alerts.\n\n"
        "<b>Removing a Wallet:</b>\n"
        "Use <code>/remove [wallet_address]</code> to delete it from your tracking list.\n\n"
        "<b>Listing Wallets:</b>\n"
        "Use <code>/list</code> to display all active tracking subscriptions.\n\n"
        "<b>Alerts:</b>\n"
        "Our background worker polls every 60 seconds to guarantee you never miss an inbound or outbound transfer! 🚀"
    )
    await update.message.reply_text(help_text, parse_mode=ParseMode.HTML)

async def add_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handles the /add command."""
    chat_id = update.effective_chat.id
    if not _is_authorized(chat_id):
        await update.message.reply_text("⛔️ You are not authorized to use this bot.")
        return

    args = context.args
    if not args or len(args) < 2:
        usage = (
            "⚠️ <b>Invalid Usage!</b>\n\n"
            "<b>Correct Syntax:</b>\n"
            "<code>/add [network] [wallet_address] [optional_label]</code>\n\n"
            "<b>Example:</b>\n"
            "<code>/add BTC 1A1zP1eP5QGefi2DMPTfTL5SLmv7DivfNa Satoshi</code>"
        )
        await update.message.reply_text(usage, parse_mode=ParseMode.HTML)
        return

    network = args[0].upper()
    raw_address = args[1]
    label = " ".join(args[2:]) if len(args) > 2 else f"{network} Wallet"

    if network not in SUPPORTED_NETWORKS:
        nets = ", ".join(SUPPORTED_NETWORKS)
        await update.message.reply_text(
            f"❌ <b>Unsupported Network:</b> <code>{html.escape(network)}</code>\n"
            f"Supported networks are: <b>{nets}</b>.",
            parse_mode=ParseMode.HTML
        )
        return

    if not validate_address(network, raw_address):
        await update.message.reply_text(
            f"❌ <b>Invalid {network} Wallet Address format!</b>\n"
            f"Please verify the address: <code>{html.escape(raw_address)}</code>",
            parse_mode=ParseMode.HTML
        )
        return

    address = normalize_address(network, raw_address)

    # Let user know we are validating & fetching initial state
    msg = await update.message.reply_text("⏳ Saving wallet and syncing latest transaction state...")

    # Fetch initial latest transaction to prevent old alerts
    init_tx_hash = ""
    try:
        fetcher = get_fetcher_for_network(network)
        latest_tx = await fetcher.get_latest_tx(address, network, label)
        if latest_tx:
            init_tx_hash = latest_tx.tx_hash
    except Exception as e:
        logger.warning(f"Could not fetch initial tx hash for {address} on {network}: {e}")

    success = await db_manager.add_wallet(chat_id, network, address, label, init_tx_hash)

    if success:
        await msg.edit_text(
            f"✅ <b>Successfully Tracked Wallet!</b> 🎉\n\n"
            f"• <b>Network:</b> <code>{network}</code>\n"
            f"• <b>Address:</b> <code>{html.escape(address)}</code>\n"
            f"• <b>Label:</b> <b>{html.escape(label)}</b>\n\n"
            f"You will receive an alert automatically when a new transaction occurs.",
            parse_mode=ParseMode.HTML
        )
    else:
        await msg.edit_text(
            f"⚠️ <b>Failed to track wallet.</b>\n"
            f"It may already be tracked in your list, or a database error occurred.",
            parse_mode=ParseMode.HTML
        )

async def remove_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handles the /remove command."""
    chat_id = update.effective_chat.id
    if not _is_authorized(chat_id):
        await update.message.reply_text("⛔️ You are not authorized to use this bot.")
        return

    args = context.args
    if not args or len(args) < 1:
        await update.message.reply_text(
            "⚠️ <b>Please provide the wallet address to remove.</b>\n\n"
            "<b>Syntax:</b> <code>/remove [wallet_address]</code>",
            parse_mode=ParseMode.HTML
        )
        return

    address = args[0].strip()
    success = await db_manager.remove_wallet(chat_id, address)

    if success:
        await update.message.reply_text(
            f"🗑 <b>Removed wallet from tracking:</b>\n<code>{html.escape(address)}</code>",
            parse_mode=ParseMode.HTML
        )
    else:
        await update.message.reply_text(
            f"❌ <b>Wallet not found</b> in your tracked list:\n<code>{html.escape(address)}</code>",
            parse_mode=ParseMode.HTML
        )

async def list_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handles the /list command."""
    chat_id = update.effective_chat.id
    if not _is_authorized(chat_id):
        await update.message.reply_text("⛔️ You are not authorized to use this bot.")
        return

    wallets = await db_manager.get_user_wallets(chat_id)

    if not wallets:
        await update.message.reply_text(
            "📋 <b>You are currently not tracking any wallets.</b>\n\n"
            "Use <code>/add [network] [address] [label]</code> to get started!",
            parse_mode=ParseMode.HTML
        )
        return

    response = f"📋 <b>Your Tracked Wallets ({len(wallets)}):</b>\n\n"
    for idx, w in enumerate(wallets, start=1):
        net = html.escape(w.get("network", "UNKNOWN"))
        addr = html.escape(w.get("address", ""))
        label = html.escape(w.get("label", ""))
        response += (
            f"<b>{idx}. {label}</b> (<code>{net}</code>)\n"
            f"<code>{addr}</code>\n\n"
        )

    await update.message.reply_text(response, parse_mode=ParseMode.HTML)
