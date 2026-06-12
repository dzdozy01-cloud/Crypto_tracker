import aiohttp
from typing import Optional
from fetchers.base import BaseFetcher, TxAlertData, logger

class BTCFetcher(BaseFetcher):
    """
    Bitcoin transaction fetcher using the Blockstream API.
    Handles UTXO logic to accurately calculate net inbound/outbound amounts.
    """
    def __init__(self):
        self.base_url = "https://blockstream.info/api"

    async def get_latest_tx(self, address: str, network: str, label: str) -> Optional[TxAlertData]:
        url = f"{self.base_url}/address/{address}/txs"
        async with aiohttp.ClientSession() as session:
            try:
                async with session.get(url, timeout=10) as resp:
                    if resp.status == 200:
                        txs = await resp.json()
                        if not txs or not isinstance(txs, list):
                            return None
                        
                        # The first tx is the latest
                        latest_tx = txs[0]
                        tx_id = latest_tx.get("txid")
                        if not tx_id:
                            return None

                        # Calculate net amount by inspecting vin and vout
                        sent_sats = 0
                        received_sats = 0

                        # Calculate sats sent from our address
                        for vin in latest_tx.get("vin", []):
                            prevout = vin.get("prevout") or {}
                            if prevout.get("scriptpubkey_address") == address:
                                sent_sats += prevout.get("value", 0)

                        # Calculate sats received to our address
                        for vout in latest_tx.get("vout", []):
                            if vout.get("scriptpubkey_address") == address:
                                received_sats += vout.get("value", 0)

                        # Determine Transaction Type and exact Amount
                        if sent_sats > received_sats:
                            tx_type = "Outbound"
                            net_sats = sent_sats - received_sats
                        else:
                            tx_type = "Inbound"
                            net_sats = received_sats - sent_sats

                        btc_amount = net_sats / 100000000.0
                        num_str = f"{btc_amount:.6f}".rstrip("0").rstrip(".")
                        if not num_str:
                            num_str = "0"
                        amount_str = f"{num_str} BTC"

                        explorer_url = f"https://mempool.space/tx/{tx_id}"

                        return TxAlertData(
                            tx_hash=tx_id,
                            network="Bitcoin",
                            wallet_address=address,
                            wallet_label=label,
                            tx_type=tx_type,
                            amount=amount_str,
                            explorer_url=explorer_url
                        )
                    elif resp.status == 429:
                        logger.warning("BTC Fetcher rate limited (429).")
                    else:
                        logger.error(f"BTC Fetcher returned {resp.status} for {address}")
            except Exception as e:
                logger.error(f"BTC Fetcher exception for {address}: {e}")
        return None
