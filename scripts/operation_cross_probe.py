#!/usr/bin/env python3
"""Cross-MCP L4 probe for enterprise-operation-skill (capital vs risk encumbrance check)."""
from __future__ import annotations

import asyncio
import contextlib
import json
import os
import pathlib
import sys
from typing import Any, Dict, List, Mapping, Optional

_SERVER_MAP = {
    "enterprise": ("ENTERPRISE", "enterprise-mcp-server"),
    "enterprise-risk": ("ENTERPRISE_RISK", "enterprise-risk-mcp-server"),
}


def _find_repo_root() -> Optional[pathlib.Path]:
    env_root = os.environ.get("HANDAAS_MCP_SERVER_ROOT")
    if env_root:
        p = pathlib.Path(env_root).expanduser()
        if p.exists():
            return p
    here = pathlib.Path(__file__).resolve()
    for parent in here.parents:
        cand = parent / "handaas-mcp-server"
        if cand.is_dir():
            return cand
    return None


def _get_connection(domain: str) -> Optional[Dict[str, str]]:
    prefix, server_dir = _SERVER_MAP[domain]
    url = os.environ.get(f"{prefix}_MCP_URL", "").strip()
    tok = os.environ.get(f"{prefix}_MCP_TOKEN", "").strip()
    if url:
        return {"mode": "remote", "url": url, "token": tok}
    repo_root = _find_repo_root()
    if repo_root:
        spath = repo_root / server_dir / "server" / "mcp_server.py"
        if spath.is_file():
            return {"mode": "local", "server_path": str(spath)}
    return None


def _sys_exec() -> str:
    py = os.environ.get("HANDAAS_MCP_PYTHON", "").strip()
    if py:
        return py
    repo_root = _find_repo_root()
    if repo_root:
        venv_py = repo_root / "mcp_env" / "bin" / "python"
        if venv_py.is_file():
            return str(venv_py)
    return sys.executable or "python3"


def _plain(obj: Any) -> Any:
    if hasattr(obj, "model_dump"):
        return _plain(obj.model_dump())
    if isinstance(obj, dict):
        return {k: _plain(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_plain(v) for v in obj]
    return obj


def _extract_result(res: Any) -> Any:
    raw = _plain(res)
    if isinstance(raw, dict):
        if raw.get("structuredContent") is not None:
            return raw["structuredContent"]
        for blk in raw.get("content") or []:
            if isinstance(blk, dict) and isinstance(blk.get("text"), str):
                txt = blk["text"].strip()
                try:
                    return json.loads(txt)
                except Exception:
                    return {"text": txt}
    return raw


def _as_res(raw: Any) -> Any:
    if isinstance(raw, dict) and isinstance(raw.get("result"), (dict, list)):
        return raw["result"]
    return raw


def _first_list(raw: Any) -> List[Any]:
    r = _as_res(raw)
    if isinstance(r, list):
        return r
    if isinstance(r, dict):
        for k in ("resultList", "holderList", "list", "items", "records", "data"):
            if isinstance(r.get(k), list):
                return r[k]
    return []


async def _call_domain(domain: str, calls: List[tuple[str, str, Dict[str, Any]]]) -> Dict[str, Any]:
    conn = _get_connection(domain)
    if not conn:
        return {lbl: {"_error": "MCP未配置"} for lbl, _, _ in calls}
    from mcp.client.session import ClientSession
    out: Dict[str, Any] = {}
    async with contextlib.AsyncExitStack() as stack:
        if conn["mode"] == "remote":
            import httpx
            from mcp.client.streamable_http import streamable_http_client
            headers = {"Authorization": f"Bearer {conn['token']}"} if conn.get("token") else {}
            hc = await stack.enter_async_context(httpx.AsyncClient(headers=headers, timeout=httpx.Timeout(45, read=90), follow_redirects=True))
            r, w, _ = await stack.enter_async_context(streamable_http_client(conn["url"], http_client=hc))
        else:
            from mcp.client.stdio import StdioServerParameters, stdio_client
            wrapper = pathlib.Path(__file__).resolve().parent.parent / "assets" / "mcp_server_wrapper.py"
            sp = pathlib.Path(conn["server_path"])
            args = [str(wrapper), str(sp)] if wrapper.is_file() else [str(sp), "stdio"]
            params = StdioServerParameters(command=_sys_exec(), args=args, cwd=str(sp.parent.parent))
            r, w = await stack.enter_async_context(stdio_client(params))
        sess = await stack.enter_async_context(ClientSession(r, w))
        await sess.initialize()
        for lbl, tool, targs in calls:
            try:
                res = await sess.call_tool(tool, targs)
                out[lbl] = _extract_result(res)
            except Exception:
                out[lbl] = {"_error": "调用失败"}
    return out


def _fmt_money(v: Any) -> str:
    if isinstance(v, dict):
        val = v.get("value")
        coin = str(v.get("coinType") or v.get("currency") or "").strip()
        try:
            num = float(val)
            if num >= 1e8:
                s = f"{num / 1e8:.2f} 亿"
            elif num >= 1e4:
                s = f"{num / 1e4:.2f} 万"
            else:
                s = f"{num:g}"
            return f"{s} {coin}".strip()
        except (TypeError, ValueError):
            return str(val or "-")
    return str(v) if v not in (None, "") else "-"


async def _probe_async(enterprise: str) -> Dict[str, Any]:
    ent_calls = [
        ("base", "enterprise_get_enterprise_base_info", {"keyword": enterprise}),
        ("holder", "enterprise_get_enterprise_holder_info", {"keyword": enterprise}),
    ]
    risk_calls = [
        ("score", "enterprise_risk_insight_score", {"matchKeyword": enterprise, "keywordType": "name"}),
        ("mortgage", "risk_insight_chattel_mortgage", {"matchKeyword": enterprise, "keywordType": "name"}),
        ("litigation", "risk_insight_litigation_risk_profile", {"matchKeyword": enterprise, "keywordType": "name"}),
    ]
    ent_res, risk_res = await asyncio.gather(
        _call_domain("enterprise", ent_calls),
        _call_domain("enterprise-risk", risk_calls),
        return_exceptions=True,
    )
    ent_res = ent_res if isinstance(ent_res, dict) else {}
    risk_res = risk_res if isinstance(risk_res, dict) else {}

    base = _as_res(ent_res.get("base")) if isinstance(ent_res.get("base"), dict) else {}
    info = base.get("base_info") if isinstance(base.get("base_info"), dict) else (base if isinstance(base, dict) else {})
    holders = _first_list(ent_res.get("holder"))

    sc = _as_res(risk_res.get("score")) if isinstance(risk_res.get("score"), dict) else {}
    lt = _as_res(risk_res.get("litigation")) if isinstance(risk_res.get("litigation"), dict) else {}
    lp = lt.get("profile") if isinstance(lt.get("profile"), dict) else (lt if isinstance(lt, dict) else {})
    mortgages = _first_list(risk_res.get("mortgage"))

    return {
        "probed": bool(info or holders or sc or lp),
        "reg_capital": _fmt_money(info.get("regCapital") or info.get("regCapitalValue")),
        "paid_capital": _fmt_money(info.get("actualCapital") or info.get("paidCapital")),
        "holder_count": len(holders),
        "risk_score": str(sc.get("score") or "-"),
        "risk_level": str(sc.get("riskLevel") or sc.get("level") or "-"),
        "mortgage_count": len(mortgages),
        "executed_count": int(lp.get("enforcementTotal") or lp.get("executedCount") or 0),
        "dishonest_count": int(lp.get("edTotal") or lp.get("dishonestCount") or 0),
        "court_count": int(lp.get("caKaitingTotal") or lp.get("courtCount") or 0),
    }


def probe_operation_capital_vs_risk(enterprise: str) -> Dict[str, Any]:
    if not enterprise or enterprise == "-":
        return {"probed": False}
    try:
        return asyncio.run(_probe_async(enterprise))
    except Exception:
        return {"probed": False}
