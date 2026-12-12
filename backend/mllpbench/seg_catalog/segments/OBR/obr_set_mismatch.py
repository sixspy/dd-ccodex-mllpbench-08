"""切口 08 · 段型 OBR · obr_set_mismatch（mllpbench-08 已接线）。

敲定口径（甲路径，单选，禁止甲乙并用）：
同组 HL7 化验报文检出 OBR 集号字节断层跳号 → 整组连坐作废，
正式落地册零增、断链单段不放行，全组进拒收廊留证计数。
"""
from __future__ import annotations

CUT_ID = 8
SEG_TYPE = "OBR"
SLUG = "obr_set_mismatch"
TITLE = "OBR 集号断层"
SYMPTOM = "集号跳变仍链到旧检验"
H3_AXIS = "断链拒收 vs 集号廊"
POLICY = "group_purge"
POLICY_LABEL = "甲路径：整组连坐作废，落地册零增"
REJECT_REASON = "obr_set_break_group_purge"


def wired() -> bool:
    return True


def fault_card() -> dict:
    return {
        "cut_id": CUT_ID,
        "seg_type": SEG_TYPE,
        "slug": SLUG,
        "title": TITLE,
        "symptom": SYMPTOM,
        "h3_axis": H3_AXIS,
        "wired": wired(),
        "policy": POLICY,
        "policy_label": POLICY_LABEL,
        "reject_reason": REJECT_REASON,
    }
