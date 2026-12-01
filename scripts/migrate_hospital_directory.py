"""병원 선택 목록 추가·재실행 가능한 원본 ID 기반 삽입. 기존 병원·의료진을 삭제하지 않습니다."""
import asyncio
import csv
import json
import os
from datetime import date
from pathlib import Path
from dotenv import load_dotenv
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")
FIELDS = (
    "source_hospital_id", "hospital_name", "hospital_type", "hospital_address", "hospital_phone",
    "hospital_latitude", "hospital_longitude", "department_code", "department_name", "obgyn_specialist_count",
    "prenatal_service_status", "source_name", "source_reference_date",
)


def load_rows(path):
    with Path(path).open(encoding="utf-8-sig", newline="") as stream:
        rows = list(csv.DictReader(stream))
    if len(rows) != 2500:
        raise ValueError("2026-09 원본 2,500행과 일치하지 않습니다.")
    seen = set()
    for row in rows:
        if set(row) != set(FIELDS):
            raise ValueError("목록 컬럼이 맞지 않습니다.")
        for key in FIELDS:
            if row[key] is None:
                raise ValueError("CSV 행의 값 개수가 맞지 않습니다.")
            row[key] = row[key].strip()
        source_id = row["source_hospital_id"]
        if not source_id or source_id in seen or len(source_id) > 256:
            raise ValueError("원본 기관 ID가 비었거나 중복됐습니다.")
        seen.add(source_id)
        if row["hospital_type"] not in {"상급종합병원", "종합병원", "병원", "의원"}:
            raise ValueError("대상 종별이 아닙니다.")
        if not row["hospital_name"] or not row["hospital_address"]:
            raise ValueError("기관명과 주소가 필요합니다.")
        if (row["department_code"], row["department_name"], row["source_name"], row["prenatal_service_status"]) != ("10", "산부인과", "HIRA", "UNCONFIRMED"):
            raise ValueError("데이터 출처·선정 조건이 맞지 않습니다.")
        row["obgyn_specialist_count"] = int(row["obgyn_specialist_count"])
        if row["obgyn_specialist_count"] < 1:
            raise ValueError("전문의 신고 수가 맞지 않습니다.")
        row["hospital_phone"] = row["hospital_phone"] or None
        for key, lower, upper in [("hospital_latitude", 32, 39), ("hospital_longitude", 124, 132)]:
            row[key] = float(row[key]) if row[key] else None
            if row[key] is not None and not lower <= row[key] <= upper:
                raise ValueError("좌표 범위가 맞지 않습니다.")
        row["source_reference_date"] = date.fromisoformat(row["source_reference_date"])
        if row["source_reference_date"] != date(2026, 9, 30):
            raise ValueError("원본 기준일이 다릅니다.")
    return rows


async def main():
    rows = load_rows(ROOT / "data/hospital_directory.csv")
    engine = create_async_engine(os.environ["POSTGRESQL_DATABASE_URL"], echo=False)
    try:
        async with engine.begin() as connection:
            # 동시에 두 번 실행해도 중복 생성·이관이 일어나지 않게 합니다.
            await connection.execute(text("SELECT pg_advisory_xact_lock(20261130, 1)"))
            sql = (ROOT / "migrations/20261130_hospital_directory.sql").read_text(encoding="utf-8")
            for statement in sql.split("-- statement"):
                if statement.strip():
                    await connection.execute(text(statement))
            await connection.execute(text(
                "INSERT INTO hospital_directory (" + ",".join(FIELDS) + ") VALUES (" +
                ",".join(":" + field for field in FIELDS) + ") ON CONFLICT ON CONSTRAINT uq_hospital_directory_source DO UPDATE SET " +
                ",".join(field + "=EXCLUDED." + field for field in FIELDS if field not in {"source_hospital_id", "source_name"})
            ), rows)
            # 이름·주소가 모두 일치하고 후보가 하나인 경우만 기존 FK와 별도로 연결합니다.
            migrated = await connection.execute(text("""
                WITH candidates AS (
                    SELECT d.id AS doctor_id, MIN(hd.id) AS directory_id
                    FROM doctors d JOIN hospitals old ON old.id=d.hospital_id
                    JOIN hospital_directory hd ON hd.hospital_name=old.hospital_name
                        AND hd.hospital_address=old.hospital_address AND hd.is_active
                    WHERE d.hospital_directory_id IS NULL
                    GROUP BY d.id HAVING COUNT(*)=1
                )
                UPDATE doctors d SET hospital_directory_id=c.directory_id
                FROM candidates c WHERE d.id=c.doctor_id
            """))
            count = await connection.scalar(text("SELECT count(*) FROM hospital_directory WHERE source_name='HIRA' AND source_reference_date='2026-09-30'"))
            if count != 2500:
                raise RuntimeError("삽입 결과가 원본 행 수와 다릅니다. 전체 트랜잭션을 취소합니다.")
            unmapped = await connection.scalar(text("SELECT count(*) FROM doctors WHERE doctor_status AND doctor_deleted_at IS NULL AND hospital_directory_id IS NULL"))
            print(json.dumps({"directory_rows": count, "matched_existing_doctors": migrated.rowcount,
                "active_doctors_needing_hospital_confirmation": unmapped}, ensure_ascii=False))
    finally:
        await engine.dispose()


if __name__ == "__main__":
    raise SystemExit("이전 두 테이블용 스크립트입니다. scripts/migrate_unified_hospitals.py를 사용하세요.")
