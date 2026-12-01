"""병원 CSV 검증·입력과 서버 시작 시 초기 데이터 입력."""
import csv
from decimal import Decimal
from pathlib import Path
from sqlalchemy import text

ROOT = Path(__file__).resolve().parents[3]

FIELDS = ('id','hospital_name','hospital_type','hospital_address','hospital_phone',
          'hospital_latitude','hospital_longitude','from_delivery_list','from_obgyn_list',
          'hospital_night_service','obgyn_specialist_count','prenatal_service_status','is_active')
BOOLS = ('from_delivery_list','from_obgyn_list','hospital_night_service','is_active')
TYPES = {'상급종합병원','종합병원','병원','의원','조산원'}


def load_rows(path):
    with path.open(encoding='utf-8-sig', newline='') as f:
        reader = csv.DictReader(f)
        if reader.fieldnames != list(FIELDS):
            raise ValueError('CSV 컬럼 이름·순서가 현재 병원 테이블과 다릅니다.')
        rows = list(reader)
    seen = set()
    for i, r in enumerate(rows, 2):
        if set(r) != set(FIELDS) or any(v is None for v in r.values()):
            raise ValueError(f'{i}행의 컬럼 수가 맞지 않습니다.')
        r['id'] = int(r['id'])
        if r['id'] <= 0 or r['id'] in seen:
            raise ValueError(f'{i}행의 ID가 잘못됐거나 중복입니다.')
        seen.add(r['id'])
        for field in BOOLS:
            v = r[field].strip().lower()
            if v not in {'true','false',''} or (not v and field != 'hospital_night_service'):
                raise ValueError(f'{i}행 {field}: True/False 값이 필요합니다.')
            r[field] = None if not v else v == 'true'
        for field, low, high in [('hospital_latitude',32,39),('hospital_longitude',124,132)]:
            r[field] = Decimal(r[field]) if r[field] else None
            if r[field] is not None and (not r[field].is_finite() or not low <= r[field] <= high):
                raise ValueError(f'{i}행 좌표 범위가 잘못됐습니다.')
        r['obgyn_specialist_count'] = int(r['obgyn_specialist_count']) if r['obgyn_specialist_count'] else None
        r['hospital_phone'] = r['hospital_phone'] or None
        if not r['hospital_name'].strip() or not r['hospital_address'].strip() or r['hospital_type'] not in TYPES:
            raise ValueError(f'{i}행 기관명·주소·종별을 확인해 주세요.')
        if not (r['from_delivery_list'] or r['from_obgyn_list']):
            raise ValueError(f'{i}행 출처가 없습니다.')
        if not r['from_delivery_list'] and r['hospital_night_service'] is not None:
            raise ValueError(f'{i}행: 분만 목록 외 기관에는 야간 값을 넣을 수 없습니다.')
    if not rows:
        raise ValueError('비어 있는 CSV입니다.')
    return rows


async def insert_rows(c, rows):
    # 예전 분만 전용 hospitals 테이블에서는 명확한 컬럼 오류로 중단되며 전체 롤백됩니다.
    existing = (await c.execute(text('SELECT id,hospital_name,from_delivery_list FROM hospitals'))).mappings().all()
    names = {r['id']: r['hospital_name'] for r in existing}
    if any(r['id'] in names and names[r['id']] != r['hospital_name'] for r in rows):
        raise ValueError('같은 ID에 다른 병원이 있습니다. 기존 ID 체계를 확인한 뒤 통합 이관하세요.')
    sql = ('INSERT INTO hospitals (' + ','.join(FIELDS) + ') VALUES (' +
           ','.join(':'+k for k in FIELDS) + ') ON CONFLICT (id) DO UPDATE SET ' +
           ','.join(k+'=EXCLUDED.'+k for k in FIELDS if k != 'id'))
    await c.execute(text(sql), rows)
    await c.execute(text("SELECT setval(pg_get_serial_sequence('hospitals','id'),(SELECT MAX(id) FROM hospitals),true)"))


async def seed_hospitals_if_empty(connection):
    # 빈 테이블 판정부터 입력까지 다른 입력 작업과 직렬화합니다.
    await connection.execute(text("LOCK TABLE hospitals IN SHARE ROW EXCLUSIVE MODE"))
    if await connection.scalar(text("SELECT EXISTS (SELECT 1 FROM hospitals LIMIT 1)")):
        return 0
    rows = load_rows(ROOT / "data/hospitals_unified.csv")
    await insert_rows(connection, rows)
    return len(rows)
