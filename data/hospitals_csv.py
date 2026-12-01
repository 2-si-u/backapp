"""공유용 병원 CSV 내보내기/입력. backapp 루트에서 실행합니다."""
import argparse
import asyncio
import csv
import os
import sys
from pathlib import Path
from dotenv import load_dotenv
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
from app.infrastructure.hospital_csv_data import FIELDS, load_rows, insert_rows

load_dotenv(ROOT / '.env')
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
                await c.execute(text((ROOT/'data/create_hospitals.sql').read_text(encoding='utf-8')))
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
