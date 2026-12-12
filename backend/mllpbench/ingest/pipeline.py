"""接收管线：MLLP 解帧 → HL7 扫描 → OBR 集号组守卫 → 路由 → 落册。

切口 mllpbench-08 口径（甲路径，单选）：同组 HL7 化验报文只要任一帧
OBR 集号字节段断层跳号，整组连坐作废——正式落地册零增、断链单段不放行，
全组逐帧进拒收廊留证计数；合规组照常落册，两册账目互不串行。
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field

from mllpbench.framing.mllp_codec import MllpFrameError, unwrap_lenient, wrap_hl7_body
from mllpbench.framing.stream_scanner import scan_stream
from mllpbench.hl7.scanner import Hl7Message, Hl7ScanError, scan_message
from mllpbench.hl7.validators import (
    audit_obr_sets,
    validate_ack_code,
    validate_pid_registered,
    validate_structure,
    validate_version,
)
from mllpbench.ingest.storm_guard import StormMemoryError, ensure_memory_budget, memory_snapshot
from mllpbench.ledger.book import LandingBook
from mllpbench.ledger.obr_guard import (
    REJECT_REASON,
    GroupMember,
    ObrGroupVerdict,
    adjudicate_group,
    build_group,
)
from mllpbench.ledger.status_codes import IN_TRANSIT, LANDED, REJECTED
from mllpbench.router.engine import RouterEngine
from mllpbench.settings import GROUP_FRAME_LIMIT, QUEUE_HARD_LIMIT, QUEUE_SOFT_LIMIT
from mllpbench.store.repos import PatientRepo, QueueStatsRepo, RejectRepo, dumps_issues


@dataclass
class IngestReport:
    frames: int = 0
    message_id: int | None = None
    control_id: str = ""
    status: str = ""
    issues: list[str] = field(default_factory=list)
    route_profile: str = ""
    next_hop: str = ""
    # 切口 08：集号连续面证据 + 组级处置标记
    obr_set_ids: list[str] = field(default_factory=list)
    obr_complete: bool | None = None
    group_purged: bool = False
    reject_reason: str = ""
    rss_mb: float | None = None


class IngestPipeline:
    def __init__(self, store) -> None:
        self.store = store
        self.book = LandingBook(store)
        self.patients = PatientRepo(store)
        self.rejects = RejectRepo(store)
        self.queue = QueueStatsRepo(store)
        self.router = RouterEngine()

    # ---------- 字节流入口：一次 MLLP 推送即一个同组化验链 ----------

    def ingest_bytes(self, blob: bytes, *, source_facility: str = "LAB") -> list[IngestReport]:
        try:
            rss_mb = ensure_memory_budget()
        except StormMemoryError as err:
            return [self._storm_reject(str(err))]
        scan = scan_stream(blob, max_frames=GROUP_FRAME_LIMIT)
        reports: list[IngestReport] = []
        parsed: list[tuple[Hl7Message, str]] = []
        for frame in scan.frames:
            text = frame.text()
            try:
                msg = scan_message(text)
            except Hl7ScanError as err:
                reports.append(self._scan_failure_report(str(err), rss_mb))
                continue
            parsed.append((msg, text))
        if scan.issues and not parsed and not reports:
            rep = IngestReport(issues=list(scan.issues), rss_mb=rss_mb)
            reports.append(rep)
        if parsed:
            members = build_group(parsed)
            verdict = adjudicate_group(members)
            if verdict.purged:
                # 甲路径：整组连坐，事务内逐帧留证，落地册零增
                reports.extend(self._purge_group(members, verdict, rss_mb))
            else:
                for member in members:
                    reports.append(self._process_member(member, source_facility, rss_mb))
        if len(scan.frames) >= GROUP_FRAME_LIMIT and scan.leftover:
            reports[-1].issues.append("group_frame_cap")
        return reports

    # ---------- 单文本入口：单帧自成一组，断层同样连坐 ----------

    def ingest_text(self, text: str, *, source_facility: str = "LAB") -> IngestReport:
        try:
            rss_mb = ensure_memory_budget()
        except StormMemoryError as err:
            return self._storm_reject(str(err))
        try:
            msg = scan_message(text)
        except Hl7ScanError as err:
            return self._scan_failure_report(str(err), rss_mb)
        members = build_group([(msg, text)])
        verdict = adjudicate_group(members)
        if verdict.purged:
            return self._purge_group(members, verdict, rss_mb)[0]
        return self._process_member(members[0], source_facility, rss_mb)

    # ---------- 甲路径：整组连坐作废 ----------

    def _purge_group(
        self,
        members: list[GroupMember],
        verdict: ObrGroupVerdict,
        rss_mb: float,
    ) -> list[IngestReport]:
        reports: list[IngestReport] = []
        # 组级原子写：并发投递争用时 BEGIN IMMEDIATE 串行化，杜绝半组落册
        with self.store.transaction():
            for member in members:
                detail = json.dumps(
                    {
                        "break_codes": verdict.break_codes,
                        "obr_set_ids": member.obr_audit.set_ids,
                        "member_count": verdict.member_count,
                        "policy": "group_purge",
                    },
                    ensure_ascii=False,
                )
                self.rejects.add(
                    member.control_id,
                    REJECT_REASON,
                    detail,
                )
                reports.append(
                    IngestReport(
                        control_id=member.control_id,
                        status=REJECTED,
                        issues=list(verdict.break_codes) + ["obr_group_purged"],
                        obr_set_ids=list(member.obr_audit.set_ids),
                        obr_complete=False,
                        group_purged=True,
                        reject_reason=REJECT_REASON,
                        rss_mb=round(rss_mb, 2),
                    )
                )
        return reports

    # ---------- 合规组：逐帧走原有路由落册 ----------

    def _process_member(
        self,
        member: GroupMember,
        source_facility: str,
        rss_mb: float,
    ) -> IngestReport:
        msg = member.message
        text = member.text
        report = IngestReport(
            control_id=member.control_id,
            obr_set_ids=list(member.obr_audit.set_ids),
            obr_complete=member.obr_audit.complete if member.obr_audit.has_obr else None,
            rss_mb=round(rss_mb, 2),
        )
        report.issues.extend(msg.issues)
        report.issues.extend(validate_structure(msg))
        report.issues.extend(validate_version(msg))
        report.issues.extend(validate_pid_registered(msg, self.patients.all_ids()))
        report.issues.extend(member.obr_audit.issues)
        decision = self.router.decide(msg, source_facility=source_facility)
        report.route_profile = decision.profile_code
        report.next_hop = decision.next_hop
        report.issues.extend(decision.issues)
        depth = self.book.messages.count_in_transit()
        self.queue.bump_depth(depth + 1)
        if depth >= QUEUE_SOFT_LIMIT:
            report.issues.append("quota_soft")
        if depth >= QUEUE_HARD_LIMIT:
            report.issues.append("quota_hard")
        status = IN_TRANSIT if decision.accepted else REJECTED
        if decision.accepted and not report.issues:
            status = LANDED
        with self.store.transaction():
            message_id = self.book.record_inbound(
                control_id=member.control_id or f"anon-{len(text)}",
                message_type=msg.message_type(),
                payload_text=text,
                route_profile=decision.profile_code,
                status=status,
                issues_json=dumps_issues(report.issues),
            )
            if status == REJECTED:
                self.rejects.add(
                    member.control_id,
                    "route_or_validate",
                    json.dumps(report.issues, ensure_ascii=False),
                )
        report.message_id = message_id
        report.status = status
        return report

    # ---------- 拒收留证辅助 ----------

    def _scan_failure_report(self, err_text: str, rss_mb: float) -> IngestReport:
        report = IngestReport(
            issues=[err_text],
            status=REJECTED,
            reject_reason="hl7_scan",
            rss_mb=round(rss_mb, 2),
        )
        self.rejects.add("", "hl7_scan", err_text)
        return report

    def _storm_reject(self, err_text: str) -> IngestReport:
        self.rejects.add("", "storm_memory_breach", err_text)
        return IngestReport(
            issues=[err_text],
            status=REJECTED,
            reject_reason="storm_memory_breach",
            rss_mb=memory_snapshot()["rss_mb"],
        )

    def ingest_ack_only(self, text: str) -> IngestReport:
        report = IngestReport()
        try:
            msg = scan_message(text)
        except Hl7ScanError as err:
            report.issues.append(str(err))
            return report
        msa = msg.segment("MSA")
        if msa is None:
            report.issues.append("ack_without_msa")
        else:
            code = msa.fields[1] if len(msa.fields) > 1 else ""
            report.issues.extend(validate_ack_code(code))
        control_id = msg.control_id()
        report.control_id = control_id
        parent = self.book.by_control(control_id)
        if parent is None:
            report.issues.append("ack_without_msg")
        return report

    def wrap_preview(self, text: str) -> dict:
        try:
            raw = wrap_hl7_body(text)
        except MllpFrameError as err:
            return {"ok": False, "error": str(err)}
        frame, rest, warnings = unwrap_lenient(raw)
        return {
            "ok": True,
            "byte_length": len(raw),
            "warnings": warnings,
            "rest_length": len(rest),
            "frame_bytes": len(frame.payload) if frame else 0,
        }
