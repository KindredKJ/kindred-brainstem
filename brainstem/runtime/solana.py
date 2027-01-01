"""Explicit local observation only. No signing, settlement or registry writes."""
import json
import hashlib
import subprocess
import re
from datetime import datetime, timezone
from pathlib import Path

GENESIS = "5eykt4UsFv8P8NJdTREpY1vzqKqZKvdpKuc147dw2N9d"
TOKEN = ("TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA",
         "TokenzQdBNbLqP5VEhdkAS6EPFLC1PHnBqCXEpPxuEb")
FINAL = {"commitment": "finalized"}
PARSED = dict(FINAL, encoding="jsonParsed")

def observe(address: str, root: Path) -> Path:
    if not re.fullmatch("[1-9A-HJ-NP-Za-km-z]{32,44}", address):
        raise ValueError("Expected a public Solana address")
    run = root / datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    run.mkdir(mode=0o700, parents=True)

    def rpc(label, method, params):
        request = dict(jsonrpc="2.0", id=1, method=method, params=params)
        response = subprocess.run(
            ["curl", "-q", "-sS", "--max-time", "22", "--retry", "1",
             "-H", "Content-Type: application/json", "--data-binary", "@-",
             "https://api.mainnet-beta.solana.com"],
            input=json.dumps(request), capture_output=True, text=True)
        try:
            body = json.loads(response.stdout)
        except ValueError:
            body = {"error": "Invalid response", "exit": response.returncode}
        record = dict(utc=datetime.now(timezone.utc).isoformat(), request=request,
                      response=body)
        (run / (label + ".json")).write_text(json.dumps(record))
        return body.get("result")

    if rpc("genesis", "getGenesisHash", []) != GENESIS:
        raise RuntimeError("Cannot confirm mainnet")
    rpc("epoch", "getEpochInfo", [FINAL])
    rpc("wallet", "getAccountInfo", [address, PARSED])
    history = rpc("history", "getSignaturesForAddress", [address, dict(FINAL, limit=100)])
    mints = set()
    for i, program in enumerate(TOKEN):
        tokens = rpc(f"tokens{i}", "getTokenAccountsByOwner",
                     [address, {"programId": program}, PARSED])
        for row in (tokens or {}).get("value", []):
            info = row["account"]["data"]["parsed"]["info"]
            if info["owner"] == address:
                mints.add(info["mint"])
    programs = set()
    for i, item in enumerate((history or [])[:2]):
        tx = rpc(f"tx{i}", "getTransaction",
                 [item["signature"], dict(PARSED, maxSupportedTransactionVersion=0)])
        if tx:
            programs.update(tx.get("transaction", {}).get("message", {}).get("accountKeys", []))
    return run
