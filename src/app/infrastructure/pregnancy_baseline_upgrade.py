"""이전 pregnancy_baselines를 초기화 없이 사용할 수 있도록 보완합니다."""

from sqlalchemy import inspect
from sqlalchemy.engine import Connection


HISTORY_COLUMNS = {
    "previous_births": "pregnancy_previous_birth",
    "previous_preterm_births": "pregnancy_premature_birth",
    "previous_miscarriages": "pregnancy_miscarriage",
}


def upgrade_pregnancy_baselines(connection: Connection) -> None:
    inspector = inspect(connection)
    existing = {column["name"] for column in inspector.get_columns("pregnancy_baselines")}
    missing = [column for column in HISTORY_COLUMNS if column not in existing]
    if not missing:
        return

    # 컬럼 이름은 위의 고정된 테이블 정의에서만 가져옵니다.
    additions = ", ".join(f"ADD COLUMN IF NOT EXISTS {column} INTEGER NOT NULL DEFAULT 0" for column in missing)
    connection.exec_driver_sql(f"ALTER TABLE pregnancy_baselines {additions}")

    old_columns = {column["name"] for column in inspector.get_columns("pregnancies")}
    available = [column for column in missing if HISTORY_COLUMNS[column] in old_columns]
    if available:
        columns = ", ".join(HISTORY_COLUMNS)
        original = ", ".join(
            f"COALESCE(p.{legacy}, 0)" if legacy in old_columns else "0"
            for legacy in HISTORY_COLUMNS.values()
        )
        assignments = ", ".join(f"{column} = EXCLUDED.{column}" for column in available)
        connection.exec_driver_sql(f"""
            INSERT INTO pregnancy_baselines (pregnancy_id, registered_values, clinical_values, {columns})
            SELECT p.id, '{{}}'::jsonb, '{{}}'::jsonb, {original}
            FROM pregnancies AS p
            ON CONFLICT (pregnancy_id) DO UPDATE SET {assignments}
        """)
