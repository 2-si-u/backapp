from copy import deepcopy
from datetime import datetime
from app.service.doctor_patient_service import KST


def record_snapshot(record):
    """정정으로 바꾸지 않는 기존 임상 필드도 원래 값으로 보관합니다."""
    return {"title": record.pren_record_title, "visited_at": record.pren_record_visited_at.astimezone(KST).isoformat(),
        "notes": record.pren_record_examination_notes, "test_results": record.pren_record_test_results,
        "private_memo": record.pren_record_private_memo,
        "feature_schema_version": record.feature_schema_version, "feature_values": deepcopy(record.feature_values),
        "fetus_id": record.fetus_id, "confirmed_due_date": record.pren_record_confirmed_due_date.isoformat() if record.pren_record_confirmed_due_date else None,
        "ehg": record.pren_record_ehg, "original_created_at": record.pren_record_created_at.isoformat()}


def snapshot_changes(before, after):
    changes = []
    for key in ("title", "visited_at", "notes", "test_results", "private_memo", "feature_schema_version"):
        old, new = before.get(key), after.get(key)
        same = old == new
        if key in ("notes", "test_results", "private_memo"): same = (old or "") == (new or "")
        if key == "visited_at" and old and new: same = datetime.fromisoformat(old) == datetime.fromisoformat(new)
        if not same: changes.append({"field": key, "before": old, "after": new, "before_present": key in before, "after_present": key in after})
    previous, current = before.get("feature_values", {}), after.get("feature_values", {})
    for key in sorted(set(previous) | set(current)):
        if previous.get(key) != current.get(key) or (key in previous) != (key in current):
            changes.append({"field": "feature_values." + key, "before": previous.get(key), "after": current.get(key),
                "before_present": key in previous, "after_present": key in current})
    return changes
