import html
import logging
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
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

def _get_main_menu_keyboard() -> InlineKeyboardMarkup:
    """Builds an elegant interactive inline keyboard menu dashboard."""
    keyboard = [
        [
            InlineKeyboardButton("📋 My Tracked Wallets", callback_data="menu_list")
        ],
        [
            InlineKeyboardButton("➕ Track New Wallet", callback_data="menu_add"),
            InlineKeyboardButton("🗑 Remove Wallet", callback_data="menu_remove")
        ],
        [
            InlineKeyboardButton("🌐 Supported Networks", callback_data="menu_networks"),
            InlineKeyboardButton("📖 Help & Guides", callback_data="menu_help")
        ]
    ]
    return InlineKeyboardMarkup(keyboard)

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
        "Use the interactive menu below or open the Telegram command menu to get started:"
    )
    await update.message.reply_text(welcome_text, parse_mode=ParseMode.HTML, reply_markup=_get_main_menu_keyboard())

async def menu_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handles the /menu command to display the interactive dashboard anytime."""
    chat_id = update.effective_chat.id
    if not _is_authorized(chat_id):
        await update.message.reply_text("⛔️ You are not authorized to use this bot.")
        return

    dashboard_text = (
        "🎛 <b>Crypto Tracker Main Dashboard</b> 📊\n\n"
        "Select an option below to manage your monitored crypto wallet addresses or view interactive tracking guides:"
    )
    await update.message.reply_text(dashboard_text, parse_mode=ParseMode.HTML, reply_markup=_get_main_menu_keyboard())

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
        "<b>Interactive Dashboard:</b>\n"
        "Type <code>/menu</code> anytime to manage your tracking list via interactive buttons!"
    )
    await update.message.reply_text(help_text, parse_mode=ParseMode.HTML, reply_markup=_get_main_menu_keyboard())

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

    msg = await update.message.reply_text("⏳ Saving wallet and syncing latest transaction state...")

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
            parse_mode=ParseMode.HTML,
            reply_markup=_get_main_menu_keyboard()
        )
    else:
        await msg.edit_text(
            f"⚠️ <b>Failed to track wallet.</b>\n"
            f"It may already be tracked in your list, or a database error occurred.",
            parse_mode=ParseMode.HTML,
            reply_markup=_get_main_menu_keyboard()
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
            parse_mode=ParseMode.HTML,
            reply_markup=_get_main_menu_keyboard()
        )
        return

    address = args[0].strip()
    success = await db_manager.remove_wallet(chat_id, address)

    if success:
        await update.message.reply_text(
            f"🗑 <b>Removed wallet from tracking:</b>\n<code>{html.escape(address)}</code>",
            parse_mode=ParseMode.HTML,
            reply_markup=_get_main_menu_keyboard()
        )
    else:
        await update.message.reply_text(
            f"❌ <b>Wallet not found</b> in your tracked list:\n<code>{html.escape(address)}</code>",
            parse_mode=ParseMode.HTML,
            reply_markup=_get_main_menu_keyboard()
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
            "Click <b>[➕ Track New Wallet]</b> below to get started!",
            parse_mode=ParseMode.HTML,
            reply_markup=_get_main_menu_keyboard()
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

    await update.message.reply_text(response, parse_mode=ParseMode.HTML, reply_markup=_get_main_menu_keyboard())

async def menu_callback_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handles clicks on the interactive inline keyboard menu buttons."""
    query = update.callback_query
    await query.answer()
    chat_id = update.effective_chat.id

    if not _is_authorized(chat_id):
        await query.edit_message_text("⛔️ You are not authorized to use this bot.")
        return

    data = query.data

    if data == "menu_list":
        wallets = await db_manager.get_user_wallets(chat_id)
        if not wallets:
            response = (
                "📋 <b>You are currently not tracking any wallets.</b>\n\n"
                "Click <b>[➕ Track New Wallet]</b> below to get started!"
            )
        else:
            response = f"📋 <b>Your Tracked Wallets ({len(wallets)}):</b>\n\n"
            for idx, w in enumerate(wallets, start=1):
                net = html.escape(w.get("network", "UNKNOWN"))
                addr = html.escape(w.get("address", ""))
                label = html.escape(w.get("label", ""))
                response += (
                    f"<b>{idx}. {label}</b> (<code>{net}</code>)\n"
                    f"<code>{addr}</code>\n\n"
                )
        await query.edit_message_text(response, parse_mode=ParseMode.HTML, reply_markup=_get_main_menu_keyboard())

    elif data == "menu_add":
        add_text = (
            "➕ <b>How to Track a New Wallet</b> 🎯\n\n"
            "To add a wallet to your real-time monitoring list, simply copy and paste the command below with your details:\n\n"
            "<b>Syntax:</b>\n"
            "<code>/add [network] [address] [optional_label]</code>\n\n"
            "<b>Quick Copy Examples:</b>\n"
            "• <b>Ethereum / BSC:</b>\n"
            "<code>/add ETH 0x71C7656EC7ab88b098defB751B7401B5f6d8976F Vault</code>\n\n"
            "• <b>Bitcoin:</b>\n"
            "<code>/add BTC bc1qar0srrr7xfkvy5l643lydnw9re59gtzzwf5mdq Whale</code>\n\n"
            "• <b>Solana:</b>\n"
            "<code>/add SOL 5Q544fKrFoe6tsEbD7S8EmxGTJYAKtTVhAW5Q5pge4j1 Sol</code>"
        )
        await query.edit_message_text(add_text, parse_mode=ParseMode.HTML, reply_markup=_get_main_menu_keyboard())

    elif data == "menu_remove":
        remove_text = (
            "🗑 <b>How to Stop Tracking a Wallet</b> 🛑\n\n"
            "To remove a wallet from your active monitoring list, copy and paste the command below with the exact wallet address:\n\n"
            "<b>Syntax:</b>\n"
            "<code>/remove [wallet_address]</code>\n\n"
            "<b>Example:</b>\n"
            "<code>/remove 0x71C7656EC7ab88b098defB751B7401B5f6d8976F</code>"
        )
        await query.edit_message_text(remove_text, parse_mode=ParseMode.HTML, reply_markup=_get_main_menu_keyboard())

    elif data == "menu_networks":
        net_text = (
            "🌐 <b>Supported Blockchains & APIs</b> ⚡️\n\n"
            "Our background worker polls real-time ledger states across the following highly reliable networks:\n\n"
            "• <code>BTC</code> : <b>Bitcoin</b> (Blockstream API / Mempool)\n"
            "• <code>ETH</code> : <b>Ethereum</b> (Etherscan Native & ERC-20 Tokens)\n"
            "• <code>BNB</code> : <b>Binance Smart Chain</b> (BscScan Native & BEP-20 Tokens)\n"
            "• <code>SOL</code> : <b>Solana</b> (Solana RPC Pre/Post Deltas & Helius)\n"
            "• <code>TRX</code> : <b>TRON</b> (TronGrid Native TRX & TRC-20 USDT)"
        )
        await query.edit_message_text(net_text, parse_mode=ParseMode.HTML, reply_markup=_get_main_menu_keyboard())

    elif data == "menu_help":
        help_text = (
            "📖 <b>Crypto Tracker Bot Instructions</b>\n\n"
            "<b>Background Polling:</b>\n"
            "Every 60 seconds, our asynchronous worker accurately inspects ledger balances to deliver instant Inbound 🟢, Outbound 🔴, and Swap 🔄 alerts.\n\n"
            "<b>Managing Lists:</b>\n"
            "You can use the native Telegram Menu button or summon this interactive dashboard anytime by typing <code>/menu</code>!"
        )
        await query.edit_message_text(help_text, parse_mode=ParseMode.HTML, reply_markup=_get_main_menu_keyboard())
