from datetime import datetime, timezone, timedelta
import json
from brainstem.runtime.execution_contracts import snapshot, canonical, digest

def test_missing_native_receipts_are_not_qualified(tmp_path):
    result=snapshot(tmp_path/"KindredLabs")
    assert len(result["pipelines"])==3
    assert all(x["status"]=="UNAVAILABLE" and x["external_effects_authorized"] is False for x in result["pipelines"])

def test_intelligence_stale_and_no_authority(tmp_path):
    root=tmp_path/"KindredLabs";p=root/".runtime/continuation-runtime/status.json";p.parent.mkdir(parents=True)
    d={"timestamp_utc":(datetime.now(timezone.utc)-timedelta(hours=1)).isoformat(),"execution_contract":{"schema":"kindred.execution-contract.v1","status":"OBSERVED","external_effects_authorized":False}}
    p.write_text(json.dumps(d))
    assert snapshot(root)["pipelines"][2]["status"]=="STALE"
    d["execution_contract"]["external_effects_authorized"]=True;p.write_text(json.dumps(d))
    assert snapshot(root)["pipelines"][2]["status"]=="INVALID_OR_UNAVAILABLE"

def test_engineering_receipt_tampering(tmp_path):
    root=tmp_path/"KindredLabs";p=root/".runtime/private-qualification/receipts/qualification-test.json";p.parent.mkdir(parents=True)
    e={"targets":{"unit":{}},"post_qualification":{"unit":{"status":"PASS"}},"execution_contract":{"pipeline":"engineering","status":"PASS","deployment_authorized":False}}
    raw=canonical({"evidence":e,"evidence_sha256":digest(canonical(e)),"execution":{"finished_at":datetime.now(timezone.utc).isoformat()}})
    p.write_bytes(raw);p.with_suffix(".sha256").write_text(digest(raw)+"  "+p.name+"\n")
    assert snapshot(root)["pipelines"][0]["status"]=="QUALIFIED_AT_RECORDED_SHA"
    p.write_bytes(raw+b" ")
    assert snapshot(root)["pipelines"][0]["status"]=="INVALID_OR_UNAVAILABLE"
