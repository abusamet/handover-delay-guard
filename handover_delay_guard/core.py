# SPDX-License-Identifier: MIT
# Author: Abu Samet Ibna Haque
"""Offline handover-delay audit for Bangladesh plot/flat buyers and developers.

Arithmetic only, from the user's own sheet: promised handover date, grace and
agreed extension months, amount actually paid, the compensation rate written
in the agreement (or a configurable default), rent paid while waiting, and
refund/cancellation state. It is not legal advice and never decides what a
court, arbitrator or developer must pay; every rate and window is a policy
input the user confirms against their own agreement.
"""
from __future__ import annotations

import calendar
import csv
import io
import re
from dataclasses import asdict, dataclass, field
from datetime import date
from typing import Dict, Iterable, List, Optional

DAYS_PER_MONTH = 30.4375


@dataclass
class Policy:
    default_compensation_pct: float = 15.0
    cancel_deduction_pct: float = 10.0
    refund_deadline_months: int = 6
    cancel_refund_months: int = 3
    max_refund_instalments: int = 3
    due_soon_days: int = 90


@dataclass
class UnitAudit:
    unit_id: str
    buyer_name: str
    buyer_phone_masked: str
    project: str
    unit_type: str
    verdict: str
    promised_handover_date: Optional[str]
    effective_deadline: Optional[str]
    delay_days: int = 0
    delay_months: float = 0.0
    amount_paid_taka: float = 0.0
    compensation_rate_pct: float = 0.0
    compensation_rate_source: str = "default"
    compensation_taka: float = 0.0
    rent_during_delay_taka: float = 0.0
    refund_balance_taka: float = 0.0
    refund_deadline: Optional[str] = None
    cancel_deduction_taka: float = 0.0
    cancel_refund_balance_taka: float = 0.0
    cancel_refund_deadline: Optional[str] = None
    flags: List[str] = field(default_factory=list)
    draft_en: str = ""
    draft_bn: str = ""


def add_months(d: date, months: int) -> date:
    total = d.year * 12 + (d.month - 1) + months
    year, month = divmod(total, 12)
    month += 1
    day = min(d.day, calendar.monthrange(year, month)[1])
    return date(year, month, day)


def parse_date(value: object) -> Optional[date]:
    text = str(value or "").strip()
    if not text:
        return None
    for fmt_len in (10,):
        try:
            return date.fromisoformat(text[:fmt_len])
        except ValueError:
            return None
    return None


def parse_float(value: object) -> float:
    text = str(value or "").strip().replace(",", "").replace("%", "")
    text = text.translate(str.maketrans("০১২৩৪৫৬৭৮৯", "0123456789"))
    if not text:
        return 0.0
    try:
        return float(text)
    except ValueError:
        return 0.0


def parse_int(value: object) -> int:
    return int(parse_float(value))


def parse_bool(value: object) -> bool:
    return str(value or "").strip().lower() in {"yes", "y", "true", "1", "হ্যাঁ", "ha", "hmm"}


def mask_phone(value: object) -> str:
    digits = re.sub(r"\D", "", str(value or ""))
    if len(digits) < 7:
        return "***" if digits else ""
    return digits[:4] + "****" + digits[-3:]


def _money(value: float) -> str:
    return f"Tk {value:,.0f}"


def audit_unit(row: Dict[str, str], as_of: date, policy: Policy) -> UnitAudit:
    unit_id = str(row.get("unit_id") or "").strip() or "(no id)"
    promised = parse_date(row.get("promised_handover_date"))
    actual = parse_date(row.get("actual_handover_date"))
    notice = parse_date(row.get("notice_sent_date"))
    cancel_app = parse_date(row.get("cancel_application_date"))
    grace = max(0, parse_int(row.get("grace_months")))
    extension = max(0, parse_int(row.get("extension_months")))
    paid = max(0.0, parse_float(row.get("amount_paid_taka")))
    refund_paid = max(0.0, parse_float(row.get("refund_paid_taka")))
    instalments = parse_int(row.get("refund_instalments_paid"))
    rent = max(0.0, parse_float(row.get("monthly_rent_taka")))
    choice = str(row.get("buyer_choice") or "undecided").strip().lower()
    agreement_rate_raw = str(row.get("agreement_compensation_pct") or "").strip()

    audit = UnitAudit(
        unit_id=unit_id,
        buyer_name=str(row.get("buyer_name") or "").strip(),
        buyer_phone_masked=mask_phone(row.get("buyer_phone")),
        project=str(row.get("project") or "").strip(),
        unit_type=str(row.get("unit_type") or "").strip(),
        verdict="ON_TRACK",
        promised_handover_date=promised.isoformat() if promised else None,
        effective_deadline=None,
        amount_paid_taka=paid,
    )

    if promised is None or paid <= 0:
        audit.verdict = "MISSING_DATA"
        if promised is None:
            audit.flags.append("missing promised_handover_date")
        if paid <= 0:
            audit.flags.append("missing or zero amount_paid_taka")
        return audit

    effective = add_months(promised, grace + extension)
    audit.effective_deadline = effective.isoformat()
    reference = actual or as_of
    audit.delay_days = max(0, (reference - effective).days)
    audit.delay_months = round(audit.delay_days / DAYS_PER_MONTH, 1)

    if agreement_rate_raw:
        audit.compensation_rate_pct = parse_float(agreement_rate_raw)
        audit.compensation_rate_source = "agreement"
    else:
        audit.compensation_rate_pct = policy.default_compensation_pct
        audit.compensation_rate_source = "default"
        if audit.delay_days > 0:
            audit.flags.append("no agreement compensation rate on sheet; default rate applied")

    if extension > 0 and not parse_bool(row.get("extension_compensation_agreed")):
        audit.flags.append("extension recorded without compensation agreed")
    if instalments > policy.max_refund_instalments:
        audit.flags.append(
            f"refund paid in {instalments} instalments, above policy maximum {policy.max_refund_instalments}"
        )
    if refund_paid > paid and choice != "refund":
        audit.flags.append("refund_paid exceeds amount paid")

    if audit.delay_days > 0:
        audit.compensation_taka = round(paid * audit.compensation_rate_pct / 100.0, 2)
        audit.rent_during_delay_taka = round(rent * audit.delay_days / DAYS_PER_MONTH, 2)

    # Voluntary cancellation path takes precedence over delay verdicts.
    if choice == "cancel" or cancel_app is not None:
        audit.cancel_deduction_taka = round(paid * policy.cancel_deduction_pct / 100.0, 2)
        due = paid - audit.cancel_deduction_taka
        audit.cancel_refund_balance_taka = round(max(0.0, due - refund_paid), 2)
        if cancel_app is not None:
            deadline = add_months(cancel_app, policy.cancel_refund_months)
            audit.cancel_refund_deadline = deadline.isoformat()
            if audit.cancel_refund_balance_taka <= 0:
                audit.verdict = "CANCEL_REFUNDED"
            elif as_of > deadline:
                audit.verdict = "CANCEL_REFUND_OVERDUE"
                audit.flags.append(f"cancel refund deadline {deadline.isoformat()} passed")
            else:
                audit.verdict = "CANCEL_REFUND_DUE"
        else:
            audit.verdict = "CANCEL_REFUND_DUE"
            audit.flags.append("cancel choice without cancel_application_date; deadline unknown")
        _attach_drafts(audit)
        return audit

    if actual is not None:
        audit.verdict = "HANDED_OVER_LATE" if audit.delay_days > 0 else "HANDED_OVER_ON_TIME"
        _attach_drafts(audit)
        return audit

    if audit.delay_days > 0:
        if choice == "refund":
            audit.verdict = "OVERDUE_REFUND_DUE"
            total = paid + audit.compensation_taka
            audit.refund_balance_taka = round(max(0.0, total - refund_paid), 2)
            base = notice or effective
            deadline = add_months(base, policy.refund_deadline_months)
            audit.refund_deadline = deadline.isoformat()
            if notice is None:
                audit.flags.append("no notice_sent_date; refund deadline counted from effective handover deadline")
            if audit.refund_balance_taka > 0 and as_of > deadline:
                audit.flags.append(f"refund deadline {deadline.isoformat()} passed")
        else:
            audit.verdict = "OVERDUE_WAITING"
            if choice not in {"wait", "undecided", ""}:
                audit.flags.append(f"unrecognised buyer_choice '{choice}' treated as waiting")
            if notice is None:
                audit.flags.append("overdue with no notice_sent_date on sheet")
    elif (effective - as_of).days <= policy.due_soon_days:
        audit.verdict = "DUE_SOON"
    else:
        audit.verdict = "ON_TRACK"

    _attach_drafts(audit)
    return audit


def _attach_drafts(a: UnitAudit) -> None:
    if a.verdict == "OVERDUE_REFUND_DUE":
        a.draft_en = (
            f"Dear Sir/Madam, unit {a.unit_id} ({a.project}) was due for handover by "
            f"{a.effective_deadline} and is {a.delay_days} days late. Amount paid {_money(a.amount_paid_taka)}; "
            f"compensation at {a.compensation_rate_pct:g}% ({a.compensation_rate_source}) is "
            f"{_money(a.compensation_taka)}. Please confirm the refund schedule for the balance "
            f"{_money(a.refund_balance_taka)} by {a.refund_deadline} in writing."
        )
        a.draft_bn = (
            f"সম্মানিত স্যার/ম্যাডাম, {a.project}-এর {a.unit_id} ইউনিটের হস্তান্তরের শেষ তারিখ ছিল "
            f"{a.effective_deadline}, এখন {a.delay_days} দিন বিলম্ব। পরিশোধিত {_money(a.amount_paid_taka)}, "
            f"{a.compensation_rate_pct:g}% হারে ক্ষতিপূরণ {_money(a.compensation_taka)}। বাকি "
            f"{_money(a.refund_balance_taka)} ফেরতের সময়সূচি {a.refund_deadline}-এর মধ্যে লিখিতভাবে জানাবেন।"
        )
    elif a.verdict == "OVERDUE_WAITING":
        a.draft_en = (
            f"Dear Sir/Madam, unit {a.unit_id} ({a.project}) is {a.delay_days} days past the "
            f"{a.effective_deadline} handover deadline. Rent paid while waiting is about "
            f"{_money(a.rent_during_delay_taka)}. Please share the revised handover date and "
            f"delay compensation ({_money(a.compensation_taka)} at {a.compensation_rate_pct:g}%) in writing."
        )
        a.draft_bn = (
            f"সম্মানিত স্যার/ম্যাডাম, {a.project}-এর {a.unit_id} ইউনিট {a.effective_deadline} তারিখের পর "
            f"{a.delay_days} দিন বিলম্বিত। অপেক্ষার সময় ভাড়া প্রায় {_money(a.rent_during_delay_taka)}। "
            f"সংশোধিত হস্তান্তরের তারিখ ও বিলম্ব ক্ষতিপূরণ ({_money(a.compensation_taka)}) লিখিতভাবে জানাবেন।"
        )
    elif a.verdict in {"CANCEL_REFUND_DUE", "CANCEL_REFUND_OVERDUE"}:
        a.draft_en = (
            f"Dear Sir/Madam, for cancelled unit {a.unit_id} ({a.project}), amount paid "
            f"{_money(a.amount_paid_taka)} less deduction {_money(a.cancel_deduction_taka)} leaves "
            f"{_money(a.cancel_refund_balance_taka)} to refund by {a.cancel_refund_deadline or 'the agreed date'}. "
            f"Please confirm the pay-order/cheque date in writing."
        )
        a.draft_bn = (
            f"সম্মানিত স্যার/ম্যাডাম, বাতিলকৃত {a.project}-এর {a.unit_id} ইউনিটে পরিশোধিত "
            f"{_money(a.amount_paid_taka)} থেকে কর্তন {_money(a.cancel_deduction_taka)} বাদে "
            f"{_money(a.cancel_refund_balance_taka)} ফেরত বাকি, শেষ তারিখ {a.cancel_refund_deadline or 'সম্মত তারিখ'}। "
            f"পে-অর্ডার/চেকের তারিখ লিখিতভাবে জানাবেন।"
        )


def audit_rows(rows: Iterable[Dict[str, str]], as_of: date, policy: Optional[Policy] = None) -> Dict:
    policy = policy or Policy()
    audits = [audit_unit(row, as_of, policy) for row in rows]
    # Duplicate unit ids hide double-counted refunds; flag every copy.
    seen: Dict[str, int] = {}
    for a in audits:
        seen[a.unit_id] = seen.get(a.unit_id, 0) + 1
    for a in audits:
        if seen[a.unit_id] > 1:
            a.flags.append(f"duplicate unit_id appears {seen[a.unit_id]} times")

    by_verdict: Dict[str, int] = {}
    by_project: Dict[str, Dict[str, float]] = {}
    for a in audits:
        by_verdict[a.verdict] = by_verdict.get(a.verdict, 0) + 1
        proj = by_project.setdefault(
            a.project or "(no project)",
            {"units": 0, "overdue": 0, "compensation_taka": 0.0, "refund_balance_taka": 0.0},
        )
        proj["units"] += 1
        if a.verdict.startswith("OVERDUE"):
            proj["overdue"] += 1
        proj["compensation_taka"] += a.compensation_taka
        proj["refund_balance_taka"] += a.refund_balance_taka + a.cancel_refund_balance_taka

    summary = {
        "as_of": as_of.isoformat(),
        "units": len(audits),
        "by_verdict": dict(sorted(by_verdict.items())),
        "total_paid_taka": round(sum(a.amount_paid_taka for a in audits), 2),
        "total_compensation_taka": round(sum(a.compensation_taka for a in audits), 2),
        "total_rent_during_delay_taka": round(sum(a.rent_during_delay_taka for a in audits), 2),
        "total_refund_balance_taka": round(
            sum(a.refund_balance_taka + a.cancel_refund_balance_taka for a in audits), 2
        ),
        "max_delay_days": max((a.delay_days for a in audits), default=0),
        "by_project": by_project,
    }
    return {"summary": summary, "units": [asdict(a) for a in audits]}


def read_csv(text: str) -> List[Dict[str, str]]:
    reader = csv.DictReader(io.StringIO(text))
    if reader.fieldnames is None:
        return []
    rows = []
    for raw in reader:
        row = {(k or "").strip().lower(): (v or "").strip() for k, v in raw.items() if k}
        if any(row.values()):
            rows.append(row)
    return rows


def render_text(report: Dict, lang: str = "en") -> str:
    s = report["summary"]
    bn = lang == "bn"
    lines = [
        "হস্তান্তর বিলম্ব অডিট" if bn else "Handover delay audit",
        f"{'তারিখ' if bn else 'As of'}: {s['as_of']}  Units: {s['units']}",
        "Verdicts: " + ", ".join(f"{k}={v}" for k, v in s["by_verdict"].items()),
        f"Paid: {_money(s['total_paid_taka'])}  Compensation: {_money(s['total_compensation_taka'])}  "
        f"Rent during delay: {_money(s['total_rent_during_delay_taka'])}  "
        f"Refund balance: {_money(s['total_refund_balance_taka'])}  Max delay: {s['max_delay_days']}d",
        "",
    ]
    for u in report["units"]:
        lines.append(
            f"[{u['verdict']}] {u['unit_id']} {u['project']} deadline={u['effective_deadline']} "
            f"delay={u['delay_days']}d paid={_money(u['amount_paid_taka'])} "
            f"comp={_money(u['compensation_taka'])} ({u['compensation_rate_pct']:g}% {u['compensation_rate_source']}) "
            f"refund_balance={_money(u['refund_balance_taka'] + u['cancel_refund_balance_taka'])}"
        )
        for flag in u["flags"]:
            lines.append(f"  ! {flag}")
        draft = u["draft_bn"] if bn else u["draft_en"]
        if draft:
            lines.append(f"  Draft: {draft}")
    lines.append("")
    lines.append(
        "নোট: এটি হিসাবের সহায়ক, আইনি পরামর্শ নয়। হার ও সময়সীমা নিজের চুক্তি দিয়ে যাচাই করুন।"
        if bn
        else "Note: arithmetic aid only, not legal advice. Confirm every rate and window against your own agreement."
    )
    return "\n".join(lines)


def render_csv(report: Dict) -> str:
    out = io.StringIO()
    fields = [
        "unit_id", "project", "verdict", "effective_deadline", "delay_days", "delay_months",
        "amount_paid_taka", "compensation_rate_pct", "compensation_rate_source",
        "compensation_taka", "rent_during_delay_taka", "refund_balance_taka",
        "refund_deadline", "cancel_refund_balance_taka", "cancel_refund_deadline", "flags",
    ]
    writer = csv.DictWriter(out, fieldnames=fields)
    writer.writeheader()
    for u in report["units"]:
        row = {k: u.get(k, "") for k in fields}
        row["flags"] = "; ".join(u["flags"])
        writer.writerow(row)
    return out.getvalue()
