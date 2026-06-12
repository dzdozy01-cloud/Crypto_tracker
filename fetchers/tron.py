import aiohttp
import asyncio
from typing import Optional, Dict, Any
from config import config
from fetchers.base import BaseFetcher, TxAlertData, logger

def tron_base58_to_hex(b58_addr: str) -> str:
    """Converts a TRON Base58 address to its 42-character hex representation starting with 41."""
    alphabet = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"
    num = 0
    for char in b58_addr:
        num = num * 58 + alphabet.index(char)
    hex_str = hex(num)[2:].zfill(50)
    return hex_str[:42].lower()

class TRONFetcher(BaseFetcher):
    """
    TRON transaction fetcher using the TronGrid API.
    Monitors both standard TRX transactions and TRC20 token transfers concurrently.
    """
    def __init__(self):
        self.base_url = "https://api.trongrid.io"
        self.api_key = config.TRONGRID_API_KEY
        self.headers = {"TRON-PRO-API-KEY": self.api_key} if self.api_key else {}

    async def _fetch_endpoint(self, session: aiohttp.ClientSession, url: str) -> Optional[Dict[str, Any]]:
        try:
            async with session.get(url, headers=self.headers, timeout=10) as resp:
                if resp.status == 200:
                    data = await resp.json()
                    if data.get("success") and data.get("data") and isinstance(data.get("data"), list):
                        return data["data"][0]
                elif resp.status == 429:
                    logger.warning("TRONFetcher HTTP 429 Rate Limited.")
        except Exception as e:
            logger.error(f"TRONFetcher exception for url {url}: {e}")
        return None

    async def get_latest_tx(self, address: str, network: str, label: str) -> Optional[TxAlertData]:
        url_native = f"{self.base_url}/v1/accounts/{address}/transactions?only_confirmed=true&limit=1"
        url_trc20 = f"{self.base_url}/v1/accounts/{address}/transactions/trc20?limit=1"

        async with aiohttp.ClientSession() as session:
            native_tx, trc20_tx = await asyncio.gather(
                self._fetch_endpoint(session, url_native),
                self._fetch_endpoint(session, url_trc20)
            )

        if not native_tx and not trc20_tx:
            return None

        chosen_tx = None
        tx_mode = "native"

        if native_tx and trc20_tx:
            ts_native = int(native_tx.get("block_timestamp", 0))
            ts_trc20 = int(trc20_tx.get("block_timestamp", 0))
            if ts_trc20 > ts_native:
                chosen_tx = trc20_tx
                tx_mode = "trc20"
            else:
                chosen_tx = native_tx
                tx_mode = "native"
        elif native_tx:
            chosen_tx = native_tx
            tx_mode = "native"
        else:
            chosen_tx = trc20_tx
            tx_mode = "trc20"

        if tx_mode == "trc20":
            tx_hash = chosen_tx.get("transaction_id")
            if not tx_hash:
                return None
            
            from_addr = chosen_tx.get("from", "")
            tx_type = "Outbound" if from_addr == address else "Inbound"
            
            val_raw = float(chosen_tx.get("value", 0))
            token_info = chosen_tx.get("token_info", {})
            decimals = int(token_info.get("decimals", 6))
            symbol = token_info.get("symbol", "TOKEN")
            
            calc_val = val_raw / (10 ** decimals)
            num_str = f"{calc_val:.6f}".rstrip("0").rstrip(".")
            amount_str = f"{num_str if num_str else '0'} {symbol}"
        else:
            tx_hash = chosen_tx.get("txID")
            if not tx_hash:
                return None
            
            # Determine Inbound vs Outbound by checking owner_address
            my_hex = tron_base58_to_hex(address)
            raw_data = chosen_tx.get("raw_data", {})
            contracts = raw_data.get("contract", [])
            
            tx_type = "Interaction"
            amount_str = "0 TRX"
            
            if contracts and isinstance(contracts, list):
                contract = contracts[0]
                param = contract.get("parameter", {}).get("value", {})
                owner_addr = param.get("owner_address", "").lower()
                
                if owner_addr == my_hex:
                    tx_type = "Outbound"
                else:
                    tx_type = "Inbound"
                
                amount_sun = param.get("amount", 0)
                if amount_sun:
                    trx_val = amount_sun / 1e6
                    num_str = f"{trx_val:.6f}".rstrip("0").rstrip(".")
                    amount_str = f"{num_str if num_str else '0'} TRX"

        explorer_url = f"https://tronscan.org/#/transaction/{tx_hash}"

        return TxAlertData(
            tx_hash=tx_hash,
            network="TRON",
            wallet_address=address,
            wallet_label=label,
            tx_type=tx_type,
            amount=amount_str,
            explorer_url=explorer_url
        )
