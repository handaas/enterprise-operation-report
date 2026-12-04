#!/usr/bin/env python3
"""L3 + L4 Deep Operation & Capital Forensics for enterprise-operation-skill."""
from __future__ import annotations

import datetime as dt
import re
from collections import Counter
from typing import Any, Dict, List, Mapping, Optional


def _parse_date(val: Any) -> Optional[dt.date]:
    m = re.search(r"(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})", str(val or ""))
    if not m:
        return None
    try:
        return dt.date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
    except ValueError:
        return None


def build_operation_forensics(
    model: Mapping[str, Any],
    *,
    probe_result: Optional[Mapping[str, Any]] = None,
    deep_probe_enabled: bool = True,
    dry_run: bool = False,
) -> Dict[str, Any]:
    financing = list(model.get("financing") or [])
    rankings = list(model.get("rankings") or [])
    sent_trend = list(model.get("sentiment_trend") or [])

    # L3: Financing cadence & repeat investor stickiness
    dated_fin = sorted(
        [(d, f) for f in financing for d in [_parse_date(f.get("date"))] if d is not None],
        key=lambda x: x[0],
    )
    intervals: List[int] = [
        (dated_fin[i][0] - dated_fin[i - 1][0]).days
        for i in range(1, len(dated_fin))
        if (dated_fin[i][0] - dated_fin[i - 1][0]).days > 0
    ]
    avg_interval_months = round((sum(intervals) / len(intervals)) / 30.0, 1) if intervals else None
    latest_round = dated_fin[-1][1].get("round", "-") if dated_fin else (financing[0].get("round", "-") if financing else "-")

    inv_counter: Counter[str] = Counter()
    for f in financing:
        raw_inv = str(f.get("investors") or "")
        for part in re.split(r"[,，、;；/]+", raw_inv):
            nm = part.strip()
            if nm and nm not in ("-", "未披露", "不详"):
                inv_counter[nm] += 1
    repeat_investors = [{"investor": k, "rounds": v} for k, v in inv_counter.most_common(8) if v >= 2]

    # L3: Ranking prestige & recency
    rank_years = sorted({str(r.get("year") or "")[:4] for r in rankings if str(r.get("year") or "")[:4].isdigit()})
    national_ranks = sum(1 for r in rankings if any(k in str(r.get("level") or r.get("list_name") or "") for k in ("国家", "全国", "中国", "世界", "全球", "500强")))

    # L3: Sentiment negative spike inflection
    neg_months = [(str(t.get("month") or "-"), int(t.get("neg") or 0)) for t in sent_trend]
    peak_neg_month, peak_neg_val = max(neg_months, key=lambda x: x[1]) if neg_months else ("-", 0)
    total_neg = sum(v for _, v in neg_months)

    # L4: Capital vs Risk divergence cross-check
    l4_cross: List[Dict[str, str]] = []
    if deep_probe_enabled:
        if dry_run and not probe_result:
            probe_result = {
                "probed": True,
                "reg_capital": "10,000 万元（样例）",
                "paid_capital": "10,000 万元（样例）",
                "holder_count": 6,
                "risk_score": "86",
                "risk_level": "低风险（样例）",
                "mortgage_count": 1,
                "executed_count": 0,
                "dishonest_count": 0,
                "court_count": 3,
            }
        pr = dict(probe_result or {})
        if pr.get("probed"):
            mort = int(pr.get("mortgage_count") or 0)
            ex = int(pr.get("executed_count") or 0)
            sx = int(pr.get("dishonest_count") or 0)
            kt = int(pr.get("court_count") or 0)
            l4_cross.append({
                "dimension": "工商资本底座核验",
                "signal": f"注册资本 {pr.get('reg_capital', '-')}｜实缴 {pr.get('paid_capital', '-')}｜股东 {pr.get('holder_count', 0)} 名",
                "severity": "提示参考",
                "note": "对比公开融资轮次与工商实缴资本变化，核查融资到位率。",
            })
            div_sev = "高关注" if (sx > 0 or ex > 0) else ("中关注" if (mort > 0 and financing) else "提示参考")
            l4_cross.append({
                "dimension": "资本扩张 vs 司法/抵质押背离校验",
                "signal": f"风险评分 {pr.get('risk_score', '-')}({pr.get('risk_level', '-')})｜动产抵押 {mort} 笔｜被执行 {ex} / 失信 {sx} / 开庭 {kt}",
                "severity": div_sev,
                "note": "融资/上榜表象与资产抵押或司法暴露并列核验，避免单一经营热度误判。",
            })

    return {
        "deep_probe_enabled": bool(deep_probe_enabled),
        "dry_run": bool(dry_run),
        "methodology": "L3 域内融资节奏、复投机构、榜单含金量与负面拐点拆解" + (" + L4 跨工商/风控资本背离校验。" if deep_probe_enabled else "。"),
        "summary_kpis": {
            "financing_count": len(financing),
            "avg_interval_months": f"{avg_interval_months} 个月" if avg_interval_months is not None else "-",
            "latest_round": latest_round,
            "repeat_investors_count": len(repeat_investors),
            "national_rankings": national_ranks,
            "rank_years_span": f"{rank_years[0]}–{rank_years[-1]}" if len(rank_years) >= 2 else (rank_years[0] if rank_years else "-"),
            "peak_neg_month": f"{peak_neg_month}（{peak_neg_val} 条）" if peak_neg_val > 0 else "无负面峰值",
            "total_neg_12m": total_neg,
            "l4_checks": len(l4_cross),
        },
        "repeat_investors": repeat_investors,
        "l4_cross_checks": l4_cross,
    }
