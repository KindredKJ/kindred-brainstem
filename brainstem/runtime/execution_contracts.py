"""Native cross-pipeline evidence projection; no scheduler or external authority."""
from __future__ import annotations
from datetime import datetime, timezone
from pathlib import Path
import hashlib
import json
import sqlite3
from typing import Literal
from pydantic import BaseModel, ConfigDict

class PipelineStatus(BaseModel):
    model_config = ConfigDict(extra="forbid")
    pipeline: Literal["engineering","economic","intelligence"]
    status: str
    observed_at: str | None = None
    evidence_sha256: str | None = None
    evidence_scope: str
    external_effects_authorized: Literal[False] = False

def canonical(value):
    return json.dumps(value,sort_keys=True,separators=(",",":"),ensure_ascii=False,allow_nan=False).encode()

def digest(value):
    return hashlib.sha256(value).hexdigest()

def read_json(path, cap=4*1024*1024):
    with path.open("rb") as f:raw=f.read(cap+1)
    if len(raw)>cap:raise ValueError("artifact exceeds limit")
    return raw,json.loads(raw)

def engineering(root):
    path=root/".runtime/private-qualification/receipts"
    receipts=sorted(path.glob("qualification-*.json"),key=lambda p:p.stat().st_mtime,reverse=True)
    if not receipts:raise FileNotFoundError("qualification receipt missing")
    p=receipts[0];raw,record=read_json(p);e=record["evidence"]
    if p.with_suffix(".sha256").read_text().split()!=[digest(raw),p.name] or digest(canonical(e))!=record["evidence_sha256"]:
        raise ValueError("qualification receipt integrity")
    state=e.get("execution_contract",{});post=e.get("post_qualification",{})
    qualified=(state.get("pipeline")=="engineering" and state.get("status")=="PASS"
        and state.get("deployment_authorized") is False and set(post)==set(e["targets"])
        and all(x.get("status")=="PASS" for x in post.values()))
    return PipelineStatus(pipeline="engineering",status="QUALIFIED_AT_RECORDED_SHA" if qualified else "NOT_QUALIFIED_BY_CURRENT_CONTRACT",
        observed_at=record["execution"]["finished_at"],evidence_sha256=digest(raw),evidence_scope="receipt and canonical evidence hash; not a current remote-head check")

def economic(root):
    p=root.parent/".local/state/kindred-economy/economy.db"
    if not p.is_file():raise FileNotFoundError("native economy journal missing")
    with sqlite3.connect(p.as_uri()+"?mode=ro",uri=True,timeout=2) as c:
        c.row_factory=sqlite3.Row
        row=c.execute("SELECT * FROM journal WHERE kind='settlement_readiness' ORDER BY seq DESC LIMIT 1").fetchone()
        if not row:raise FileNotFoundError("settlement readiness receipt absent")
        data=json.loads(row["data"])
        actual=digest(canonical({"seq":row["seq"],"previous":row["previous"],"observed":row["observed"],"kind":row["kind"],"data":data}))
        if actual!=row["hash"] or data.get("schema")!="kindred.execution-contract.v1" or data.get("financial_execution_authorized") is not False or data.get("external_effects_authorized") is not False:
            raise ValueError("readiness journal entry invalid")
        previous=c.execute("SELECT hash FROM journal WHERE seq=?",(row["seq"]-1,)).fetchone()
        if (previous[0] if previous else "0"*64)!=row["previous"]:raise ValueError("journal predecessor mismatch")
        age=(datetime.now(timezone.utc)-datetime.fromisoformat(row["observed"])).total_seconds()
        status=data["status"] if 0<=age<=900 else "STALE"
        return PipelineStatus(pipeline="economic",status=status,observed_at=row["observed"],evidence_sha256=actual,evidence_scope="local hash-verified readiness entry and predecessor; no custody or transfer asserted")

def intelligence(root):
    p=root/".runtime/continuation-runtime/status.json";raw,d=read_json(p)
    age=(datetime.now(timezone.utc)-datetime.fromisoformat(d["timestamp_utc"].replace("Z","+00:00"))).total_seconds()
    c=d.get("execution_contract",{})
    state=c.get("status","LEGACY_STATUS") if 0<=age<=180 else "STALE"
    if c and (c.get("schema")!="kindred.execution-contract.v1" or c.get("external_effects_authorized") is not False):
        raise ValueError("intelligence contract scope")
    return PipelineStatus(pipeline="intelligence",status=state,observed_at=d["timestamp_utc"],evidence_sha256=digest(raw),evidence_scope="native status file observation; digest is not a model training attestation")

def snapshot(root: Path | None=None):
    root=root or Path(__file__).resolve().parents[3]
    results=[]
    for name,reader in (("engineering",engineering),("economic",economic),("intelligence",intelligence)):
        try: status=reader(root)
        except FileNotFoundError:
            status=PipelineStatus(pipeline=name,status="UNAVAILABLE",evidence_scope="native receipt not found")
        except (ValueError,KeyError,TypeError,AttributeError,IndexError,OSError,sqlite3.Error):
            status=PipelineStatus(pipeline=name,status="INVALID_OR_UNAVAILABLE",evidence_scope="native receipt could not be verified")
        results.append(status.model_dump())
    return {"schema":"kindred.execution-contract.v1","authority":"BRAINSTEM evidence coordination; native effects remain external","pipelines":results}
