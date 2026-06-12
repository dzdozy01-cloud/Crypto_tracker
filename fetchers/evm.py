import aiohttp
import asyncio
from typing import Optional, Dict, Any
from config import config
from fetchers.base import BaseFetcher, TxAlertData, logger

class EVMFetcher(BaseFetcher):
    """
    Unified EVM transaction fetcher for Ethereum (ETH) and Binance Smart Chain (BNB).
    Queries both native transaction lists and ERC20/BEP20 token transfers to ensure 100% real-time accuracy.
    """
    def __init__(self, network: str):
        self.network_code = network.upper()
        if self.network_code == "ETH":
            self.base_url = "https://api.etherscan.io"
            self.api_key = config.ETHERSCAN_API_KEY
            self.net_name = "Ethereum"
            self.native_symbol = "ETH"
            self.explorer = "https://etherscan.io/tx"
        elif self.network_code == "BNB":
            self.base_url = "https://api.bscscan.com"
            self.api_key = config.BSCSCAN_API_KEY
            self.net_name = "Binance Smart Chain"
            self.native_symbol = "BNB"
            self.explorer = "https://bscscan.com/tx"
        else:
            raise ValueError(f"Unsupported EVM network: {network}")

    async def _fetch_tx_type(self, session: aiohttp.ClientSession, address: str, action: str) -> Optional[Dict[str, Any]]:
        """Fetches the single latest transaction for a specific module/action."""
        # Use an API key if configured, but Etherscan/BscScan public APIs often allow free requests with lower rate limits
        key_param = f"&apikey={self.api_key}" if self.api_key else ""
        url = f"{self.base_url}/api?module=account&action={action}&address={address}&page=1&offset=1&sort=desc{key_param}"
        
        try:
            async with session.get(url, timeout=10) as resp:
                if resp.status == 200:
                    data = await resp.json()
                    # Return code 1 means OK, 0 means No transactions found or Error
                    if data.get("status") == "1" and data.get("result") and isinstance(data.get("result"), list):
                        return data["result"][0]
                    elif data.get("message") == "NOTOK":
                        logger.warning(f"EVMFetcher ({self.network_code}) rate limit / key issue: {data.get('result')}")
                elif resp.status == 429:
                    logger.warning(f"EVMFetcher ({self.network_code}) HTTP 429 Rate Limited.")
        except Exception as e:
            logger.error(f"EVMFetcher exception for {address} ({action}): {e}")
        return None

    async def get_latest_tx(self, address: str, network: str, label: str) -> Optional[TxAlertData]:
        async with aiohttp.ClientSession() as session:
            # Concurrently fetch latest native tx and latest token tx
            native_tx, token_tx = await asyncio.gather(
                self._fetch_tx_type(session, address, "txlist"),
                self._fetch_tx_type(session, address, "tokentx")
            )

        if not native_tx and not token_tx:
            return None

        # Determine which transaction is more recent
        chosen_tx = None
        tx_mode = "native"

        if native_tx and token_tx:
            ts_native = int(native_tx.get("timeStamp", 0))
            ts_token = int(token_tx.get("timeStamp", 0))
            if ts_token > ts_native:
                chosen_tx = token_tx
                tx_mode = "token"
            else:
                chosen_tx = native_tx
                tx_mode = "native"
        elif native_tx:
            chosen_tx = native_tx
            tx_mode = "native"
        else:
            chosen_tx = token_tx
            tx_mode = "token"

        tx_hash = chosen_tx.get("hash")
        if not tx_hash:
            return None

        # Determine Inbound vs Outbound
        from_addr = chosen_tx.get("from", "").lower()
        to_addr = chosen_tx.get("to", "").lower()

        if from_addr == address.lower():
            tx_type = "Outbound"
        else:
            tx_type = "Inbound"

        # Format Amount
        if tx_mode == "token":
            decimals = int(chosen_tx.get("tokenDecimal", 18))
            symbol = chosen_tx.get("tokenSymbol", "TOKEN")
            raw_val = float(chosen_tx.get("value", 0))
            calc_val = raw_val / (10 ** decimals)
            num_str = f"{calc_val:.6f}".rstrip("0").rstrip(".")
            amount_str = f"{num_str if num_str else '0'} {symbol}"
        else:
            raw_val = float(chosen_tx.get("value", 0))
            calc_val = raw_val / 1e18
            num_str = f"{calc_val:.6f}".rstrip("0").rstrip(".")
            amount_str = f"{num_str if num_str else '0'} {self.native_symbol}"

        explorer_url = f"{self.explorer}/{tx_hash}"

        return TxAlertData(
            tx_hash=tx_hash,
            network=self.net_name,
            wallet_address=address,
            wallet_label=label,
            tx_type=tx_type,
            amount=amount_str,
            explorer_url=explorer_url
        )
