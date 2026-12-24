# SPDX-License-Identifier: MIT
# Author: Abu Samet Ibna Haque
import json
from datetime import date

from handover_delay_guard.cli import main
from handover_delay_guard.core import Policy, add_months, audit_rows, audit_unit, mask_phone, read_csv, render_csv, render_text

AS_OF = date(2026, 12, 25)


def row(**kw):
    base = {
        "unit_id": "F-1", "buyer_name": "Example", "buyer_phone": "01710000001",
        "project": "Example Heights", "unit_type": "flat",
        "promised_handover_date": "2025-06-30", "grace_months": "3",
        "extension_months": "0", "extension_compensation_agreed": "",
        "amount_paid_taka": "1000000", "agreement_compensation_pct": "",
        "monthly_rent_taka": "20000", "notice_sent_date": "",
        "buyer_choice": "wait", "cancel_application_date": "",
        "refund_paid_taka": "0", "refund_instalments_paid": "0",
        "actual_handover_date": "",
    }
    base.update(kw)
    return base


def test_add_months_clamps_month_end():
    assert add_months(date(2026, 1, 31), 1) == date(2026, 2, 28)
    assert add_months(date(2025, 6, 30), 3) == date(2025, 9, 30)


def test_grace_period_moves_effective_deadline():
    a = audit_unit(row(), AS_OF, Policy())
    assert a.effective_deadline == "2025-09-30"
    assert a.delay_days == (AS_OF - date(2025, 9, 30)).days


def test_overdue_waiting_default_compensation():
    a = audit_unit(row(), AS_OF, Policy())
    assert a.verdict == "OVERDUE_WAITING"
    assert a.compensation_rate_pct == 15.0
    assert a.compensation_rate_source == "default"
    assert a.compensation_taka == 150000.0
    assert a.rent_during_delay_taka > 0
    assert "no agreement compensation rate" in " ".join(a.flags)


def test_agreement_rate_wins_over_default():
    a = audit_unit(row(agreement_compensation_pct="10"), AS_OF, Policy())
    assert a.compensation_rate_source == "agreement"
    assert a.compensation_taka == 100000.0


def test_extension_without_compensation_flagged():
    a = audit_unit(row(extension_months="6", extension_compensation_agreed="no"), AS_OF, Policy())
    assert a.effective_deadline == "2026-03-30"
    assert any("extension recorded without compensation" in f for f in a.flags)


def test_refund_due_balance_and_deadline_from_notice():
    a = audit_unit(row(buyer_choice="refund", notice_sent_date="2025-11-01",
                       refund_paid_taka="500000", refund_instalments_paid="1"), AS_OF, Policy())
    assert a.verdict == "OVERDUE_REFUND_DUE"
    assert a.refund_balance_taka == 650000.0
    assert a.refund_deadline == "2026-05-01"
    assert any("refund deadline" in f and "passed" in f for f in a.flags)


def test_refund_deadline_without_notice_flagged():
    a = audit_unit(row(buyer_choice="refund"), AS_OF, Policy())
    assert a.refund_deadline == "2026-03-30"
    assert any("no notice_sent_date" in f for f in a.flags)


def test_too_many_refund_instalments_flagged():
    a = audit_unit(row(buyer_choice="refund", refund_instalments_paid="5"), AS_OF, Policy())
    assert any("instalments" in f for f in a.flags)


def test_cancel_refund_deduction_and_deadline():
    a = audit_unit(row(buyer_choice="cancel", cancel_application_date="2026-11-15"), AS_OF, Policy())
    assert a.verdict == "CANCEL_REFUND_DUE"
    assert a.cancel_deduction_taka == 100000.0
    assert a.cancel_refund_balance_taka == 900000.0
    assert a.cancel_refund_deadline == "2027-02-15"


def test_cancel_refund_overdue():
    a = audit_unit(row(buyer_choice="cancel", cancel_application_date="2026-06-01"), AS_OF, Policy())
    assert a.verdict == "CANCEL_REFUND_OVERDUE"


def test_cancel_refunded_when_paid_in_full():
    a = audit_unit(row(buyer_choice="cancel", cancel_application_date="2026-06-01",
                       refund_paid_taka="900000"), AS_OF, Policy())
    assert a.verdict == "CANCEL_REFUNDED"
    assert a.cancel_refund_balance_taka == 0.0


def test_handed_over_late_and_on_time():
    late = audit_unit(row(actual_handover_date="2026-01-15"), AS_OF, Policy())
    assert late.verdict == "HANDED_OVER_LATE" and late.delay_days > 0
    on_time = audit_unit(row(actual_handover_date="2025-09-15"), AS_OF, Policy())
    assert on_time.verdict == "HANDED_OVER_ON_TIME" and on_time.compensation_taka == 0.0


def test_due_soon_and_on_track():
    soon = audit_unit(row(promised_handover_date="2027-02-28", grace_months="0"), AS_OF, Policy())
    assert soon.verdict == "DUE_SOON"
    far = audit_unit(row(promised_handover_date="2028-06-30", grace_months="0"), AS_OF, Policy())
    assert far.verdict == "ON_TRACK" and far.delay_days == 0


def test_missing_data():
    a = audit_unit(row(promised_handover_date="", amount_paid_taka="0"), AS_OF, Policy())
    assert a.verdict == "MISSING_DATA" and len(a.flags) == 2


def test_bangla_digits_and_commas_parse():
    a = audit_unit(row(amount_paid_taka="১০,০০,০০০"), AS_OF, Policy())
    assert a.amount_paid_taka == 1000000.0


def test_phone_is_masked():
    assert mask_phone("01710000001") == "0171****001"
    a = audit_unit(row(), AS_OF, Policy())
    assert "01710000001" not in a.buyer_phone_masked


def test_duplicate_unit_flagged_and_summary():
    report = audit_rows([row(), row()], AS_OF, Policy())
    assert all(any("duplicate unit_id" in f for f in u["flags"]) for u in report["units"])
    assert report["summary"]["units"] == 2
    assert report["summary"]["total_compensation_taka"] == 300000.0
    assert report["summary"]["by_project"]["Example Heights"]["overdue"] == 2


def test_drafts_en_bn_present_for_overdue():
    a = audit_unit(row(buyer_choice="refund", notice_sent_date="2025-11-01"), AS_OF, Policy())
    assert "F-1" in a.draft_en and "F-1" in a.draft_bn


def test_renderers_and_csv_roundtrip():
    rows = read_csv("unit_id,project,promised_handover_date,amount_paid_taka,buyer_choice\n"
                    "F-1,Example,2025-06-30,1000000,wait\n")
    report = audit_rows(rows, AS_OF, Policy())
    assert "OVERDUE_WAITING" in render_text(report)
    assert "হস্তান্তর" in render_text(report, lang="bn")
    assert "unit_id,project,verdict" in render_csv(report)
    json.dumps(report, ensure_ascii=False)


def test_cli_strict_exit(tmp_path, capsys):
    csv_path = tmp_path / "units.csv"
    csv_path.write_text(
        "unit_id,project,promised_handover_date,amount_paid_taka,buyer_choice\n"
        "F-1,Example,2025-06-30,1000000,wait\n", encoding="utf-8")
    assert main([str(csv_path), "--as-of", "2026-12-25", "--strict"]) == 1
    assert "OVERDUE_WAITING" in capsys.readouterr().out
    assert main([str(csv_path), "--as-of", "2026-12-25", "--format", "json"]) == 0
    assert main([str(tmp_path / "missing.csv")]) == 2
