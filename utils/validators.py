import re

SUPPORTED_NETWORKS = {"BTC", "ETH", "BNB", "SOL", "TRX"}

def is_valid_evm_address(address: str) -> bool:
    """Validates Ethereum and Binance Smart Chain addresses."""
    return bool(re.fullmatch(r"0x[a-fA-F0-9]{40}", address))

def is_valid_btc_address(address: str) -> bool:
    """Validates Bitcoin addresses (Legacy, P2SH, Bech32/SegWit)."""
    # Regex covers standard 1..., 3..., and bc1... addresses, as well as testnet tb1...
    return bool(re.fullmatch(r"^(1|3)[1-9A-HJ-NP-Za-km-z]{25,39}$|^(bc1|tb1)[a-zA-HJ-NP-Z0-9]{8,87}$", address))

def is_valid_solana_address(address: str) -> bool:
    """Validates Solana Base58 addresses."""
    # Base58 alphabet (no 0, O, I, l) and typical Solana address length 32-44
    return bool(re.fullmatch(r"[1-9A-HJ-NP-Za-km-z]{32,44}", address))

def is_valid_tron_address(address: str) -> bool:
    """Validates TRON Base58 addresses."""
    # TRON addresses start with T and are 34 characters in Base58
    return bool(re.fullmatch(r"^T[1-9A-HJ-NP-Za-km-z]{33}$", address))

def validate_address(network: str, address: str) -> bool:
    """
    Validates an address against its stated network.
    Returns True if valid, False otherwise.
    """
    net = network.upper()
    address = address.strip()

    if net not in SUPPORTED_NETWORKS:
        return False

    if net in ("ETH", "BNB"):
        return is_valid_evm_address(address)
    elif net == "BTC":
        return is_valid_btc_address(address)
    elif net == "SOL":
        return is_valid_solana_address(address)
    elif net == "TRX":
        return is_valid_tron_address(address)
    
    return False

def normalize_address(network: str, address: str) -> str:
    """Normalizes address casing based on network."""
    net = network.upper()
    address = address.strip()
    if net in ("ETH", "BNB"):
        return address.lower()  # Standardize EVM addresses to lowercase
    return address
