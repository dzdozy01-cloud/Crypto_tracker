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
    if not config.TELEGRAM_CHAT_IDS:
        return True
    return chat_id in config.TELEGRAM_CHAT_IDS

def _get_main_menu_keyboard() -> InlineKeyboardMarkup:
    """Minimalist inline keyboard for the main menu dashboard."""
    keyboard = [
        [InlineKeyboardButton("📋 Tracked Wallets", callback_data="menu_list")],
        [
            InlineKeyboardButton("➕ Add Wallet", callback_data="menu_add"),
            InlineKeyboardButton("🗑 Remove Wallet", callback_data="menu_remove")
        ],
        [
            InlineKeyboardButton("🌐 Networks", callback_data="menu_networks"),
            InlineKeyboardButton("📖 Help", callback_data="menu_help")
        ]
    ]
    return InlineKeyboardMarkup(keyboard)

def _get_back_keyboard() -> InlineKeyboardMarkup:
    """Minimalist back button to swap back to the main menu."""
    return InlineKeyboardMarkup([[InlineKeyboardButton("☰ Menu", callback_data="menu_main")]])

async def start_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handles the /start command."""
    chat_id = update.effective_chat.id
    if not _is_authorized(chat_id):
        return

    text = (
        "<b>Crypto Tracker</b>\n\n"
        "Real-time transaction alerts for BTC, ETH, BNB, SOL, and TRX.\n\n"
        "Type /menu to get started."
    )
    # Removed the inline menu on start, minimalist aesthetic
    await update.message.reply_text(text, parse_mode=ParseMode.HTML)

async def menu_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handles the /menu command to display the minimalist dashboard anytime."""
    chat_id = update.effective_chat.id
    if not _is_authorized(chat_id):
        return

    await update.message.reply_text(
        "<b>Menu</b>\nSelect an option to manage your tracked wallets:",
        parse_mode=ParseMode.HTML,
        reply_markup=_get_main_menu_keyboard()
    )

async def help_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handles the /help command."""
    chat_id = update.effective_chat.id
    if not _is_authorized(chat_id):
        return

    text = (
        "<b>Commands</b>\n"
        "• /add [network] [address] [label]\n"
        "• /remove [address]\n"
        "• /list\n"
        "• /menu\n\n"
        "<b>Networks:</b> BTC, ETH, BNB, SOL, TRX"
    )
    await update.message.reply_text(text, parse_mode=ParseMode.HTML)

async def add_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handles the /add command."""
    chat_id = update.effective_chat.id
    if not _is_authorized(chat_id):
        return

    args = context.args
    if not args or len(args) < 2:
        await update.message.reply_text("<b>Usage:</b> /add [network] [address] [label]", parse_mode=ParseMode.HTML)
        return

    network = args[0].upper()
    raw_address = args[1]
    label = " ".join(args[2:]) if len(args) > 2 else f"{network} Wallet"

    if network not in SUPPORTED_NETWORKS:
        await update.message.reply_text(f"<b>Unsupported network.</b> Use one of: {', '.join(SUPPORTED_NETWORKS)}", parse_mode=ParseMode.HTML)
        return

    if not validate_address(network, raw_address):
        await update.message.reply_text("<b>Invalid wallet address.</b> Please verify the format.", parse_mode=ParseMode.HTML)
        return

    address = normalize_address(network, raw_address)

    msg = await update.message.reply_text("Saving wallet...")

    init_tx_hash = ""
    try:
        fetcher = get_fetcher_for_network(network)
        latest_tx = await fetcher.get_latest_tx(address, network, label)
        if latest_tx:
            init_tx_hash = latest_tx.tx_hash
    except Exception as e:
        logger.warning(f"Initial sync failed: {e}")

    success = await db_manager.add_wallet(chat_id, network, address, label, init_tx_hash)

    if success:
        await msg.edit_text(f"<b>Tracked successfully:</b>\n{html.escape(label)} ({network})\n<code>{address}</code>", parse_mode=ParseMode.HTML)
    else:
        await msg.edit_text("<b>Failed to add wallet.</b> It may already be tracked.", parse_mode=ParseMode.HTML)

async def remove_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handles the /remove command."""
    chat_id = update.effective_chat.id
    if not _is_authorized(chat_id):
        return

    args = context.args
    if not args or len(args) < 1:
        await update.message.reply_text("<b>Usage:</b> /remove [address]", parse_mode=ParseMode.HTML)
        return

    address = args[0].strip()
    success = await db_manager.remove_wallet(chat_id, address)

    if success:
        await update.message.reply_text(f"<b>Removed:</b>\n<code>{html.escape(address)}</code>", parse_mode=ParseMode.HTML)
    else:
        await update.message.reply_text("<b>Wallet not found.</b>", parse_mode=ParseMode.HTML)

async def list_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handles the /list command."""
    chat_id = update.effective_chat.id
    if not _is_authorized(chat_id):
        return

    wallets = await db_manager.get_user_wallets(chat_id)

    if not wallets:
        await update.message.reply_text("<b>No tracked wallets.</b> Use /add or /menu to get started.", parse_mode=ParseMode.HTML)
        return

    response = f"<b>Tracked Wallets ({len(wallets)}):</b>\n\n"
    for idx, w in enumerate(wallets, start=1):
        net = html.escape(w.get("network", ""))
        addr = html.escape(w.get("address", ""))
        label = html.escape(w.get("label", ""))
        response += f"<b>{idx}. {label}</b> (<code>{net}</code>)\n<code>{addr}</code>\n\n"

    await update.message.reply_text(response, parse_mode=ParseMode.HTML)

async def menu_callback_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handles clicks on the minimalist inline keyboard menu buttons."""
    query = update.callback_query
    await query.answer()
    chat_id = update.effective_chat.id

    if not _is_authorized(chat_id):
        return

    data = query.data

    if data == "menu_main":
        await query.edit_message_text(
            "<b>Menu</b>\nSelect an option to manage your tracked wallets:",
            parse_mode=ParseMode.HTML,
            reply_markup=_get_main_menu_keyboard()
        )

    elif data == "menu_list":
        wallets = await db_manager.get_user_wallets(chat_id)
        if not wallets:
            response = "<b>No tracked wallets.</b> Click below to add one."
        else:
            response = f"<b>Tracked Wallets ({len(wallets)}):</b>\n\n"
            for idx, w in enumerate(wallets, start=1):
                net = html.escape(w.get("network", ""))
                addr = html.escape(w.get("address", ""))
                label = html.escape(w.get("label", ""))
                response += f"<b>{idx}. {label}</b> (<code>{net}</code>)\n<code>{addr}</code>\n\n"
        await query.edit_message_text(response, parse_mode=ParseMode.HTML, reply_markup=_get_back_keyboard())

    elif data == "menu_add":
        add_text = (
            "<b>Add a Wallet</b>\n"
            "Copy and paste the command below with your details:\n\n"
            "<code>/add [network] [address] [label]</code>\n\n"
            "<b>Networks:</b> BTC, ETH, BNB, SOL, TRX\n\n"
            "<i>Example:</i>\n"
            "<code>/add ETH 0x71C7656EC7ab88b098defB751B7401B5f6d8976F Vault</code>"
        )
        await query.edit_message_text(add_text, parse_mode=ParseMode.HTML, reply_markup=_get_back_keyboard())

    elif data == "menu_remove":
        remove_text = (
            "<b>Remove a Wallet</b>\n"
            "Copy and paste the command below with the address:\n\n"
            "<code>/remove [address]</code>\n\n"
            "<i>Example:</i>\n"
            "<code>/remove 0x71C7656EC7ab88b098defB751B7401B5f6d8976F</code>"
        )
        await query.edit_message_text(remove_text, parse_mode=ParseMode.HTML, reply_markup=_get_back_keyboard())

    elif data == "menu_networks":
        net_text = (
            "<b>Supported Networks:</b>\n"
            "• BTC (Bitcoin)\n"
            "• ETH (Ethereum)\n"
            "• BNB (Binance Smart Chain)\n"
            "• SOL (Solana)\n"
            "• TRX (TRON)"
        )
        await query.edit_message_text(net_text, parse_mode=ParseMode.HTML, reply_markup=_get_back_keyboard())

    elif data == "menu_help":
        help_text = (
            "<b>Instructions</b>\n"
            "The bot polls every 60 seconds to detect new transactions.\n\n"
            "Commands:\n"
            "• /add [network] [address] [label]\n"
            "• /remove [address]\n"
            "• /list\n"
            "• /menu"
        )
        await query.edit_message_text(help_text, parse_mode=ParseMode.HTML, reply_markup=_get_back_keyboard())
