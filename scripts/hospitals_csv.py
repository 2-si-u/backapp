"""공유용 병원 CSV 내보내기/입력. backapp 루트에서 실행합니다."""
import argparse
import asyncio
import csv
import os
from decimal import Decimal
from pathlib import Path
from dotenv import load_dotenv
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / '.env')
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


async def main(args):
    rows = load_rows(args.csv) if args.action in {'import','check'} else None
    if args.action == 'check':
        print(f'CSV 검사 완료: {len(rows):,}행'); return
    url = os.getenv('POSTGRESQL_DATABASE_URL')
    if not url:
        raise ValueError('backapp/.env에 POSTGRESQL_DATABASE_URL을 설정하세요.')
    engine = create_async_engine(url, echo=False)
    try:
        if args.action == 'export':
            async with engine.connect() as c:
                result = (await c.execute(text('SELECT '+','.join(FIELDS)+' FROM public.hospitals ORDER BY id'))).mappings().all()
            args.csv.parent.mkdir(parents=True,exist_ok=True)
            with args.csv.open('w',encoding='utf-8-sig',newline='') as f:
                w=csv.DictWriter(f,fieldnames=FIELDS);w.writeheader();w.writerows(result)
            print(f'CSV 저장 완료: {len(result):,}행 → {args.csv}')
        else:
            async with engine.begin() as c:
                await c.execute(text("SET LOCAL search_path TO public"))
                await c.execute(text("SET LOCAL lock_timeout='5s'"))
                await c.execute(text('SELECT pg_advisory_xact_lock(20261201,3)'))
                await c.execute(text((ROOT/'scripts/create_hospitals.sql').read_text(encoding='utf-8')))
                await c.execute(text('LOCK TABLE hospitals IN SHARE ROW EXCLUSIVE MODE'))
                await insert_rows(c,rows)
            print(f'병원 입력 완료: {len(rows):,}행. ID 유지, 기존 ID 갱신, 다른 행 삭제 없음.')
    finally:
        await engine.dispose()


if __name__ == '__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action',choices=['export','import','check'])
    parser.add_argument('--csv',type=Path,default=ROOT/'data/hospitals_unified.csv')
    asyncio.run(main(parser.parse_args()))
