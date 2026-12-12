"""team/roles.yaml を編集したときに、定義の抜けや引継ぎ先の誤りを検出する。"""
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
REQUIRED = ("purpose", "scope", "inputs", "steps", "output", "done_when", "handoff_to", "handoff")


def test_roles_are_complete():
    data = yaml.safe_load((ROOT / "team/roles.yaml").read_text(encoding="utf-8"))
    roles = data["roles"]
    assert len(roles) == 28
    ids = [r["id"] for r in roles]
    assert len(set(ids)) == len(ids)
    for r in roles:
        missing = [k for k in REQUIRED if not r.get(k)]
        assert not missing, f"{r['id']} {r['name']}: {missing}"
        assert r["stage"] in data["stages"], r["id"]
        assert r["status"] in ("active", "renamed", "paused"), r["id"]
        for h in r["handoff_to"]:
            assert h in ids, f"{r['id']} の引継ぎ先 {h} が存在しない"
        if r["status"] == "paused":
            assert r.get("activate_when"), f"{r['id']} に再開条件がない"
        if r["status"] != "active":
            assert r.get("reason"), f"{r['id']} に理由がない"
