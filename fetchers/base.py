from dataclasses import dataclass
from typing import Optional, Tuple
import logging

logger = logging.getLogger("BlockchainFetchers")

@dataclass
class TxAlertData:
    tx_hash: str
    network: str
    wallet_address: str
    wallet_label: str
    tx_type: str  # "Inbound" or "Outbound"
    amount: str   # Formatted amount, e.g., "1.25 ETH"
    explorer_url: str

class BaseFetcher:
    """Base class for all blockchain API fetchers."""
    
    async def get_latest_tx(self, address: str, network: str, label: str) -> Optional[TxAlertData]:
        """
        Fetches the latest transaction for a given address.
        Returns TxAlertData if a transaction exists, otherwise None.
        """
        raise NotImplementedError("Each blockchain fetcher must implement get_latest_tx.")
