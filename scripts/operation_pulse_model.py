#!/usr/bin/env python3
"""Domain data model for enterprise-operation-skill deliverables (4-Sheet Workbook & Growth Pulse HTML)."""
from __future__ import annotations

import re
from typing import Any, Dict, List, Mapping


def _num(val: Any) -> float | None:
    if val is None or isinstance(val, bool):
        return None
    text = str(val).replace(",", "").strip()
    m = re.search(r"-?\d+(?:\.\d+)?", text)
    if not m:
        return None
    try:
        return float(m.group(0))
    except ValueError:
        return None


def _text(val: Any, default: str = "-") -> str:
    if val is None:
        return default
    t = " ".join(str(val).split())
    return t if t else default


def _split_tags(val: Any) -> List[str]:
    if isinstance(val, list):
        out = [str(x).strip() for x in val if str(x).strip()]
    else:
        raw = str(val or "").strip()
        if not raw or raw == "-":
            out = []
        else:
            out = [p.strip() for p in re.split(r"[、,，;；\n]+", raw) if p.strip()]
    # Deduplicate while preserving order
    seen = set()
    uniq = []
    for item in out:
        if item not in seen:
            seen.add(item)
            uniq.append(item)
    return uniq


def build_operation_pulse_model(payload: Mapping[str, Any], *, dry_run: bool = False) -> Dict[str, Any]:
    """Build normalized Operation Scale, Rankings, Financing, Tax Credit, Sentiment & Peers model."""
    subject = dict(payload.get("subject") or {})
    core = dict(payload.get("core_analysis") or {})
    ds = dict(payload.get("data_source") or {})

    subject_name = _text(subject.get("enterprise") or subject.get("match_raw"), "目标企业")
    scale = dict(core.get("business_scale") or {}) if isinstance(core.get("business_scale"), Mapping) else {}
    brand = dict(core.get("brand_profile") or {}) if isinstance(core.get("brand_profile"), Mapping) else {}

    product_tags = _split_tags(core.get("product_tags"))
    trend_tags = _split_tags(core.get("company_trends"))
    recent_quals = _split_tags(core.get("recent_qualifications"))

    rankings = [dict(r) for r in (core.get("enterprise_rankings") or []) if isinstance(r, Mapping)]
    financing = [dict(r) for r in (core.get("financing_info") or []) if isinstance(r, Mapping)]
    tax_quals = [dict(r) for r in (core.get("tax_qualifications") or []) if isinstance(r, Mapping)]
    similar = [dict(r) for r in (core.get("similar_projects") or []) if isinstance(r, Mapping)]
    sentiment = [dict(r) for r in (core.get("news_sentiment") or []) if isinstance(r, Mapping)]
    sent_trend = [dict(r) for r in (core.get("news_sentiment_trend") or []) if isinstance(r, Mapping)]
    metrics = [dict(r) for r in (payload.get("metrics") or []) if isinstance(r, Mapping)]
    insights = [dict(r) for r in (payload.get("insights") or []) if isinstance(r, Mapping)]

    sent_counts = {str(r.get("情感类型")): int(_num(r.get("数量")) or 0) for r in sentiment if r.get("情感类型")}
    neg_count = sent_counts.get("消极")
    pos_count = sent_counts.get("积极")

    rank_rows = []
    for r in rankings:
        rk_num = _num(r.get("排名"))
        rank_rows.append({
            "list_name": _text(r.get("榜单名称")),
            "list_type": _text(r.get("榜单类型")),
            "rank_display": _text(r.get("排名")),
            "rank_num": int(rk_num) if rk_num is not None else None,
            "year": _text(r.get("发布年份")),
            "level": _text(r.get("榜单级别")),
            "issuer": _text(r.get("发布单位")),
        })

    fin_rows = [
        {
            "date": _text(f.get("融资时间")),
            "round": _text(f.get("融资轮次")),
            "amount": _text(f.get("融资金额")),
            "investors": _text(f.get("投资方")),
        }
        for f in financing
    ]

    tax_rows = [
        {
            "tax_id": _text(t.get("纳税人识别号")),
            "taxpayer": _text(t.get("纳税人名称")),
            "qual_name": _text(t.get("资质全称")),
            "valid_from": _text(t.get("有效期起")),
            "valid_to": _text(t.get("有效期止")),
        }
        for t in tax_quals
    ]

    sim_rows = [
        {
            "project": _text(s.get("项目名称")),
            "company": _text(s.get("所属企业")),
            "round": _text(s.get("最新轮次")),
            "summary": _text(s.get("项目概述")),
        }
        for s in similar
    ]

    trend_rows = [
        {
            "month": _text(t.get("月份")),
            "pos": int(_num(t.get("积极")) or 0),
            "neg": int(_num(t.get("消极")) or 0),
        }
        for t in sent_trend
    ]

    disclosures: List[str] = [
        "人员规模与年营业额属于算法/公开归集区间，排名榜单数值越小代表名次越靠前；不得把排名数或估算区间作为经审计财务凭证。",
        "舆情消极计数按上游原始值单列披露，禁止用积极声量直接平滑或抵消负面记录。",
    ]
    if dry_run or ds.get("dry_run"):
        disclosures.append("当前为 dry-run 样例模式，用于校验 4-Sheet 经营动态台账与看板结构。")

    kpis = [
        {"label": "人员规模区间", "value": _text(scale.get("人员规模")), "hint": "算法识别人员规模"},
        {"label": "年营业额区间", "value": _text(scale.get("年营业额")), "hint": "公开统计营业额参考区间"},
        {"label": "上榜 / 融资次数", "value": f"{len(rank_rows)} 榜 / {len(fin_rows)} 轮", "hint": f"近期新获资质 {len(recent_quals)} 项"},
        {"label": "税务资质 / 相似项目", "value": f"{len(tax_rows)} 项 / {len(sim_rows)} 个", "hint": "企业税务认定与同赛道参照项目"},
        {"label": "消极舆情单列计数", "value": str(neg_count) if neg_count is not None else "-", "hint": f"积极舆情 {pos_count}（禁止净额抵消）" if pos_count is not None else "舆情情感统计"},
    ]

    return {
        "subject_name": subject_name,
        "generated_at": _text(ds.get("generated_at")),
        "dry_run": bool(dry_run or ds.get("dry_run")),
        "kpis": kpis,
        "scale_kv": [{"label": str(k), "value": _text(v)} for k, v in scale.items()],
        "brand_kv": [{"label": str(k), "value": _text(v)} for k, v in brand.items()],
        "product_tags": product_tags,
        "trend_tags": trend_tags,
        "recent_quals": recent_quals,
        "rankings": rank_rows,
        "financing": fin_rows,
        "tax_quals": tax_rows,
        "similar_projects": sim_rows,
        "sentiment": [{"type": _text(s.get("情感类型")), "count": int(_num(s.get("数量")) or 0)} for s in sentiment],
        "sentiment_trend": trend_rows,
        "metrics": metrics,
        "insights": insights,
        "disclosures": disclosures,
    }
