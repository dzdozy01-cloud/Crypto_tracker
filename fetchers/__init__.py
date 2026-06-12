from fetchers.base import BaseFetcher, TxAlertData, logger
from fetchers.btc import BTCFetcher
from fetchers.evm import EVMFetcher
from fetchers.solana import SolanaFetcher
from fetchers.tron import TRONFetcher

def get_fetcher_for_network(network: str) -> BaseFetcher:
    """Returns the appropriate BaseFetcher instance for the given network."""
    net = network.upper().strip()
    if net == "BTC":
        return BTCFetcher()
    elif net in ("ETH", "BNB"):
        return EVMFetcher(net)
    elif net == "SOL":
        return SolanaFetcher()
    elif net == "TRX":
        return TRONFetcher()
    else:
        raise ValueError(f"No fetcher available for network: {network}")
