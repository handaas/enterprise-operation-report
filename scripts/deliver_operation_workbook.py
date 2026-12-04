#!/usr/bin/env python3
"""Generate 4-Sheet Enterprise Operation Pulse, Rankings & Financing Workbook (.xlsx)."""
from __future__ import annotations

import math
import pathlib
import unicodedata
from typing import Any, Mapping, Sequence

import openpyxl
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from operation_pulse_model import build_operation_pulse_model


_NAVY_FILL = PatternFill("solid", fgColor="FF0B3768")
_WHITE_FILL = PatternFill("solid", fgColor="FFFFFFFF")
_ZEBRA_FILL = PatternFill("solid", fgColor="FFF8FBFF")

_HEADER_FONT = Font(name="PingFang SC", size=10, bold=True, color="FFFFFFFF")
_TITLE_FONT = Font(name="PingFang SC", size=13, bold=True, color="FF0B3768")
_SEC_FONT = Font(name="PingFang SC", size=11, bold=True, color="FF0B3768")
_BODY_FONT = Font(name="PingFang SC", size=10, color="FF1E293B")
_BOLD_FONT = Font(name="PingFang SC", size=10, bold=True, color="FF0F172A")
_MUTED_FONT = Font(name="PingFang SC", size=9, color="FF64748B")

_THIN = Side(style="thin", color="FFCBD5E1")
_BORDER = Border(left=_THIN, right=_THIN, top=_THIN, bottom=_THIN)


def _vw(text: str) -> float:
    return sum(2.05 if unicodedata.east_asian_width(ch) in ("W", "F") else 1.0 for ch in text)


def _lines(text: str, width: float) -> int:
    if not text:
        return 1
    usable = max(8.0, width - 2.5)
    return max(1, sum(max(1, math.ceil((_vw(ln) * 1.08) / usable)) for ln in str(text).split("\n")))


def _banner(ws, max_col: int, title: str, subtitle: str) -> int:
    ws.views.sheetView[0].showGridLines = True
    ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=max_col)
    ws.merge_cells(start_row=2, start_column=1, end_row=2, end_column=max_col)
    ws.cell(1, 1, title).font = _TITLE_FONT
    ws.cell(2, 1, subtitle).font = _MUTED_FONT
    ws.row_dimensions[1].height = 28
    ws.row_dimensions[2].height = 24
    return 4


def _table(ws, start_row: int, headers: Sequence[str], rows: Sequence[Sequence[Any]], widths: Sequence[float], *, wrap_cols: set[int] | None = None, center_cols: set[int] | None = None, empty_msg: str = "当前未返回对应经营明细记录。") -> int:
    wrap_cols = wrap_cols or set()
    center_cols = center_cols or set()
    ws.row_dimensions[start_row].height = 26
    for idx, (h, w) in enumerate(zip(headers, widths), start=1):
        ws.column_dimensions[get_column_letter(idx)].width = w
        c = ws.cell(start_row, idx, h)
        c.fill = _NAVY_FILL
        c.font = _HEADER_FONT
        c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        c.border = _BORDER
    if not rows:
        ws.merge_cells(start_row=start_row + 1, start_column=1, end_row=start_row + 1, end_column=len(headers))
        c = ws.cell(start_row + 1, 1, empty_msg)
        c.fill = _ZEBRA_FILL
        c.font = _MUTED_FONT
        for idx in range(1, len(headers) + 1):
            ws.cell(start_row + 1, idx).border = _BORDER
        ws.row_dimensions[start_row + 1].height = 24
        return start_row + 3
    cur = start_row + 1
    for r_i, row in enumerate(rows):
        zebra = r_i % 2 == 1
        max_ln = 1
        for c_i, val in enumerate(row, start=1):
            cell = ws.cell(cur, c_i, val if val not in (None, "") else "-")
            cell.fill = _ZEBRA_FILL if zebra else _WHITE_FILL
            cell.font = _BOLD_FONT if c_i == 1 else _BODY_FONT
            horiz = "center" if c_i in center_cols else ("right" if isinstance(val, (int, float)) else "left")
            cell.alignment = Alignment(horizontal=horiz, vertical="top" if c_i in wrap_cols else "center", wrap_text=(c_i in wrap_cols))
            cell.border = _BORDER
            if c_i in wrap_cols:
                max_ln = max(max_ln, _lines(str(cell.value), widths[c_i - 1]))
        ws.row_dimensions[cur].height = max(22, min(110, max_ln * 15 + 8))
        cur += 1
    return cur + 1


def build_operation_workbook(payload: Mapping[str, Any], output_path: str | pathlib.Path) -> pathlib.Path:
    """Write 4-Sheet Enterprise Operation Pulse Workbook (.xlsx)."""
    core = payload.get("core_analysis") or {}
    model = core.get("operation_pulse") or build_operation_pulse_model(
        payload, dry_run=bool((payload.get("data_source") or {}).get("dry_run"))
    )
    wb = openpyxl.Workbook()

    # Sheet 1: 经营动态总览
    ws1 = wb.active
    ws1.title = "经营动态总览"
    r = _banner(ws1, 3, f"{model['subject_name']} · 经营脉搏与资本运作总览", f"生成时间：{model['generated_at']} | 规模区间属算法归集，不作财务审计依据")
    ws1.cell(r, 1, "核心经营与动态 KPI").font = _SEC_FONT
    r = _table(ws1, r + 1, ["指标名称", "当前值", "口径说明"], [[k["label"], k["value"], k["hint"]] for k in model["kpis"]], [24, 24, 54], wrap_cols={3})
    ws1.cell(r, 1, "口径披露与经营研判").font = _SEC_FONT
    disc_rows = [["边界声明", d, "严格单列负面与区划口径"] for d in model["disclosures"]]
    ins_rows = [[i.get("feature"), i.get("evidence"), i.get("interpretation")] for i in model["insights"]]
    _table(ws1, r + 1, ["维度", "事实依据", "经营研判"], disc_rows + ins_rows, [22, 44, 50], wrap_cols={2, 3})
    ws1.freeze_panes = "A6"

    # Sheet 2: 榜单资质与纳税信用
    ws2 = wb.create_sheet("榜单与税务资质")
    r2 = _banner(ws2, 6, f"{model['subject_name']} · 行业榜单排名与税务认定资质", "榜单排名数值越小表示名次越靠前")
    ws2.cell(r2, 1, "企业上榜明细").font = _SEC_FONT
    r2 = _table(
        ws2, r2 + 1,
        ["榜单名称", "榜单类型", "排名", "年份", "级别", "发布单位"],
        [[r["list_name"], r["list_type"], r["rank_display"], r["year"], r["level"], r["issuer"]] for r in model["rankings"]],
        [30, 18, 10, 10, 12, 26],
        wrap_cols={1, 6}, center_cols={3, 4, 5},
    )
    ws2.cell(r2, 1, "税务认定资质清单").font = _SEC_FONT
    _table(
        ws2, r2 + 1,
        ["资质全称", "纳税人名称", "纳税人识别号", "有效期起", "有效期止"],
        [[t["qual_name"], t["taxpayer"], t["tax_id"], t["valid_from"], t["valid_to"]] for t in model["tax_quals"]],
        [24, 28, 22, 14, 14],
        center_cols={4, 5},
    )
    ws2.freeze_panes = "A5"

    # Sheet 3: 融资与品牌产品
    ws3 = wb.create_sheet("融资与品牌产品")
    r3 = _banner(ws3, 4, f"{model['subject_name']} · 融资历程、品牌与动向标签", f"融资记录 {len(model['financing'])} 笔")
    ws3.cell(r3, 1, "融资历程明细").font = _SEC_FONT
    r3 = _table(ws3, r3 + 1, ["融资时间", "融资轮次", "融资金额", "投资方"], [[f["date"], f["round"], f["amount"], f["investors"]] for f in model["financing"]], [16, 16, 22, 48], wrap_cols={4}, center_cols={1, 2})
    ws3.cell(r3, 1, "品牌概况与经营标签集").font = _SEC_FONT
    tag_rows = (
        [["品牌概况", kv["label"], kv["value"]] for kv in model["brand_kv"]]
        + [["产品标签", f"共 {len(model['product_tags'])} 项", "、".join(model["product_tags"]) or "-"]]
        + [["公司趋势标签", f"共 {len(model['trend_tags'])} 项", "、".join(model["trend_tags"]) or "-"]]
        + [["近期新获资质", f"共 {len(model['recent_quals'])} 项", "、".join(model["recent_quals"]) or "-"]]
    )
    _table(ws3, r3 + 1, ["分类", "摘要", "标签内容"], tag_rows, [18, 18, 72], wrap_cols={3})
    ws3.freeze_panes = "A5"

    # Sheet 4: 舆情趋势与相似项目
    ws4 = wb.create_sheet("舆情趋势与相似项目")
    r4 = _banner(ws4, 4, f"{model['subject_name']} · 舆情月度趋势与相似赛道项目", "消极舆情保持独立计数，不以积极条目平滑")
    ws4.cell(r4, 1, "舆情月度趋势（近 12 个月）").font = _SEC_FONT
    r4 = _table(ws4, r4 + 1, ["月份", "积极舆情数", "消极舆情数(单列)", "观测备注"], [[t["month"], t["pos"], t["neg"], "按月独立计数"] for t in model["sentiment_trend"]], [18, 16, 18, 36])
    ws4.cell(r4, 1, "相似竞品/参照项目").font = _SEC_FONT
    _table(ws4, r4 + 1, ["项目名称", "所属企业", "最新轮次", "项目概述"], [[s["project"], s["company"], s["round"], s["summary"]] for s in model["similar_projects"]], [22, 26, 14, 54], wrap_cols={4}, center_cols={3})
    ws4.freeze_panes = "A5"

    # Sheet 5: 深度资本节奏与背离核验（L4关闭时彻底隐藏L4背离校验子表）
    from operation_forensics import build_operation_forensics
    forensics = core.get("operation_forensics") or build_operation_forensics(
        model, deep_probe_enabled=bool(((payload.get("data_source") or {}).get("enabled_modules") or {}).get("deep_probe_enabled", True)),
        dry_run=bool((payload.get("data_source") or {}).get("dry_run")),
    )
    deep_on = bool(forensics.get("deep_probe_enabled", True))
    fkpis = forensics.get("summary_kpis") or {}
    ws5 = wb.create_sheet("资本节奏与风险背离核验" if deep_on else "资本节奏与复投深度拆解")
    r5 = _banner(ws5, 4, f"{model['subject_name']} · 融资节奏、复投机构" + ("及跨工商/风控背离核验" if deep_on else "（L3）"), str(forensics.get("methodology") or ""))
    ws5.cell(r5, 1, "一、融资节奏、榜单含金量与负面拐点（L3）").font = _SEC_FONT
    r5 = _table(
        ws5, r5 + 1,
        ["分析指标", "观测值", "对比指标", "观测值"],
        [
            ["平均融资间隔", fkpis.get("avg_interval_months", "-"), "最新融资轮次", fkpis.get("latest_round", "-")],
            ["复投投资机构数", str(fkpis.get("repeat_investors_count", 0)), "国家/全球级榜单数", str(fkpis.get("national_rankings", 0))],
            ["近12月负面峰值月", fkpis.get("peak_neg_month", "-"), "近12月负面总计", str(fkpis.get("total_neg_12m", 0))],
        ],
        [24, 24, 24, 28], center_cols={2, 4},
    )
    rep_invs = forensics.get("repeat_investors") or []
    if rep_invs:
        ws5.cell(r5, 1, "复投机构黏性清单").font = _SEC_FONT
        r5 = _table(ws5, r5 + 1, ["投资机构", "参与轮次"], [[x["investor"], x["rounds"]] for x in rep_invs], [42, 16], center_cols={2})
    if deep_on:
        ws5.cell(r5, 1, "二、跨工商资本底座与司法/抵质押背离校验（L4）").font = _SEC_FONT
        l4_rows = [[x["dimension"], x["severity"], x["signal"], x["note"]] for x in (forensics.get("l4_cross_checks") or [])]
        _table(ws5, r5 + 1, ["核验维度", "关注级", "客观跨源信号", "核验说明"], l4_rows, [26, 14, 42, 44], wrap_cols={3, 4}, center_cols={2})
    ws5.freeze_panes = "A5"

    out = pathlib.Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    wb.save(out)
    return out
