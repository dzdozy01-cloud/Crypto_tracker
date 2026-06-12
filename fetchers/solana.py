import aiohttp
from typing import Optional, Dict, Any
from config import config
from fetchers.base import BaseFetcher, TxAlertData, logger

class SolanaFetcher(BaseFetcher):
    """
    Solana transaction fetcher. Supports both Helius API and standard Solana JSON-RPC.
    Uses account pre/post balance comparisons to accurately detect net balance changes across any DeFi interaction.
    """
    def __init__(self):
        self.rpc_url = config.SOLANA_RPC_URL
        self.helius_key = config.HELIUS_API_KEY

    async def _fetch_helius(self, session: aiohttp.ClientSession, address: str, label: str) -> Optional[TxAlertData]:
        url = f"https://api.helius.xyz/v0/addresses/{address}/transactions?api-key={self.helius_key}&limit=1"
        try:
            async with session.get(url, timeout=10) as resp:
                if resp.status == 200:
                    txs = await resp.json()
                    if not txs or not isinstance(txs, list):
                        return None
                    
                    latest = txs[0]
                    sig = latest.get("signature")
                    if not sig:
                        return None

                    # Parse Helius rich transaction data
                    desc = latest.get("description", "")
                    fee_payer = latest.get("feePayer", "")
                    tx_type = "Outbound" if fee_payer.lower() == address.lower() else "Inbound"
                    
                    amount_str = "0 SOL"
                    # Inspect native transfers
                    for nt in latest.get("nativeTransfers", []):
                        if nt.get("fromUserAccount") == address or nt.get("toUserAccount") == address:
                            sols = nt.get("amount", 0) / 1e9
                            amount_str = f"{sols:.6f}".rstrip("0").rstrip(".") + " SOL"
                            if nt.get("fromUserAccount") == address:
                                tx_type = "Outbound"
                            else:
                                tx_type = "Inbound"
                            break
                    
                    # Inspect token transfers if native amount is 0
                    if amount_str == "0 SOL" or not amount_str.replace(" SOL", "").replace(".", "").isdigit():
                        for tt in latest.get("tokenTransfers", []):
                            if tt.get("fromUserAccount") == address or tt.get("toUserAccount") == address:
                                val = tt.get("tokenAmount", 0)
                                sym = tt.get("mint", "TOKEN")[:6]  # Use mint prefix or actual symbol if present
                                amount_str = f"{val} {sym}"
                                if tt.get("fromUserAccount") == address:
                                    tx_type = "Outbound"
                                else:
                                    tx_type = "Inbound"
                                break

                    explorer_url = f"https://solscan.io/tx/{sig}"
                    return TxAlertData(
                        tx_hash=sig,
                        network="Solana",
                        wallet_address=address,
                        wallet_label=label,
                        tx_type=tx_type,
                        amount=amount_str,
                        explorer_url=explorer_url
                    )
        except Exception as e:
            logger.error(f"Solana Helius Exception for {address}: {e}")
        return None

    async def _fetch_rpc(self, session: aiohttp.ClientSession, address: str, label: str) -> Optional[TxAlertData]:
        # 1. Get latest signature
        payload_sig = {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "getSignaturesForAddress",
            "params": [address, {"limit": 1}]
        }
        
        try:
            async with session.post(self.rpc_url, json=payload_sig, timeout=10) as resp:
                if resp.status != 200:
                    return None
                data = await resp.json()
                res = data.get("result")
                if not res or not isinstance(res, list):
                    return None
                
                sig = res[0].get("signature")
                if not sig:
                    return None

                # 2. Get parsed transaction details to calculate exact pre/post balance changes
                payload_tx = {
                    "jsonrpc": "2.0",
                    "id": 2,
                    "method": "getTransaction",
                    "params": [
                        sig, 
                        {
                            "encoding": "jsonParsed", 
                            "maxSupportedTransactionVersion": 0
                        }
                    ]
                }

                async with session.post(self.rpc_url, json=payload_tx, timeout=10) as tx_resp:
                    if tx_resp.status != 200:
                        explorer_url = f"https://solscan.io/tx/{sig}"
                        return TxAlertData(sig, "Solana", address, label, "Interaction", "Unknown SOL", explorer_url)
                    
                    tx_data = await tx_resp.json()
                    result = tx_data.get("result")
                    if not result:
                        explorer_url = f"https://solscan.io/tx/{sig}"
                        return TxAlertData(sig, "Solana", address, label, "Interaction", "Unknown SOL", explorer_url)

                    meta = result.get("meta") or {}
                    transaction = result.get("transaction") or {}
                    message = transaction.get("message") or {}
                    account_keys = message.get("accountKeys", [])

                    # Find our address index
                    addr_idx = -1
                    for idx, acc in enumerate(account_keys):
                        pubkey = acc.get("pubkey")
                        if pubkey == address:
                            addr_idx = idx
                            break
                    
                    tx_type = "Interaction"
                    sols = 0.0
                    if addr_idx != -1:
                        pre_bal = meta.get("preBalances", [])
                        post_bal = meta.get("postBalances", [])
                        if addr_idx < len(pre_bal) and addr_idx < len(post_bal):
                            diff = post_bal[addr_idx] - pre_bal[addr_idx]
                            if diff > 0:
                                tx_type = "Inbound"
                                sols = diff / 1e9
                            elif diff < 0:
                                tx_type = "Outbound"
                                sols = abs(diff) / 1e9

                    num_str = f"{sols:.6f}".rstrip("0").rstrip(".")
                    amount_str = f"{num_str if num_str else '0'} SOL"

                    explorer_url = f"https://solscan.io/tx/{sig}"

                    return TxAlertData(
                        tx_hash=sig,
                        network="Solana",
                        wallet_address=address,
                        wallet_label=label,
                        tx_type=tx_type,
                        amount=amount_str,
                        explorer_url=explorer_url
                    )

        except Exception as e:
            logger.error(f"Solana RPC Exception for {address}: {e}")
        return None

    async def get_latest_tx(self, address: str, network: str, label: str) -> Optional[TxAlertData]:
        async with aiohttp.ClientSession() as session:
            if self.helius_key:
                tx_data = await self._fetch_helius(session, address, label)
                if tx_data:
                    return tx_data
            
            # Fallback to standard RPC
            return await self._fetch_rpc(session, address, label)
