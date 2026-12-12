"""消息合法性检查。"""

from __future__ import annotations

from dataclasses import dataclass, field

from mllpbench.hl7.constants import ACK_CODES
from mllpbench.hl7.scanner import Hl7Message, Hl7Segment


def validate_structure(msg: Hl7Message) -> list[str]:
    errors: list[str] = []
    if msg.segment("MSH") is None:
        errors.append("missing_msh")
    types = [seg.name for seg in msg.segments]
    if types.count("MSH") > 1:
        errors.append("duplicate_msh")
    return errors


def validate_version(msg: Hl7Message, *, expected: str = "2.5.1") -> list[str]:
    msh = msg.segment("MSH")
    if msh is None:
        return ["missing_msh"]
    if len(msh.fields) <= 11:
        return ["version_gap"]
    version = msh.fields[11]
    if not version:
        return ["version_empty"]
    if version != expected:
        return [f"version_mismatch:{version}"]
    return []


def validate_pid_registered(msg: Hl7Message, known_ids: set[str]) -> list[str]:
    pid = msg.segment("PID")
    if pid is None:
        return []
    if len(pid.fields) <= 3:
        return ["pid_missing_id"]
    token = pid.fields[3].split("^")[0]
    if token and token not in known_ids:
        return [f"pid_unknown:{token}"]
    return []


def validate_ack_code(code: str) -> list[str]:
    if code not in ACK_CODES:
        return [f"ack_unknown:{code}"]
    return []


@dataclass
class ObrSetAudit:
    """单条消息内 OBR 集号字节段的审计结果。"""

    set_ids: list[str] = field(default_factory=list)
    complete: bool = True
    issues: list[str] = field(default_factory=list)

    @property
    def has_obr(self) -> bool:
        return bool(self.set_ids)


def audit_obr_sets(msg: Hl7Message) -> ObrSetAudit:
    """审计 OBR-1 集号：必须从 1 起逐段 +1，缺号/跳号/重复/非数字均判断层。

    甲路径口径下，集号序列只允许 1,2,3… 严格连续；
    任何缺口（如 1 直跳 3）都是 OBR 集号断层，触发整组连坐。
    """
    audit = ObrSetAudit()
    obr_segments = [seg for seg in msg.segments if seg.name == "OBR"]
    audit.set_ids = [
        seg.fields[1] if len(seg.fields) > 1 else "" for seg in obr_segments
    ]
    if not obr_segments:
        return audit
    prev: int | None = None
    for raw_id in audit.set_ids:
        if not raw_id:
            audit.complete = False
            audit.issues.append("obr_set_empty")
            prev = None
            continue
        try:
            value = int(raw_id)
        except ValueError:
            audit.complete = False
            audit.issues.append("obr_set_non_numeric")
            prev = None
            continue
        if value <= 0:
            audit.complete = False
            audit.issues.append(f"obr_set_non_positive:{raw_id}")
            prev = value
            continue
        if prev is None:
            if value != 1:
                audit.complete = False
                audit.issues.append(f"obr_set_start:{raw_id}")
        elif value != prev + 1:
            audit.complete = False
            audit.issues.append(f"obr_set_jump:{prev}->{raw_id}")
        prev = value
    return audit


def validate_obr_chain(msg: Hl7Message) -> list[str]:
    """兼容旧调用：返回 OBR 集号断层问题码列表。"""
    return audit_obr_sets(msg).issues
