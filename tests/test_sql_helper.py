import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
from sqlalchemy import Column, Integer, String, select
from sqlalchemy.dialects import postgresql
from sqlalchemy.orm import declarative_base

from app.infrastructure.sql_helper import id_from, like_contains

Base = declarative_base()


class Item(Base):
    __tablename__ = "items"
    id = Column(Integer, primary_key=True)
    name = Column(String)


class SqlHelperTests(unittest.TestCase):
    def test_like_contains_escapes_wildcards(self):
        bs = chr(92)  # 백슬래시
        statement = select(Item).where(like_contains(Item.name, f"50%_{bs}a")).compile(dialect=postgresql.dialect())
        self.assertEqual(list(statement.params.values()), [f"%50{bs}%{bs}_{bs}{bs}a%"])
        self.assertIn("ESCAPE", str(statement))

    def test_id_from_ignores_missing_and_overflowing_numbers(self):
        self.assertEqual(id_from("ORD-0012"), 12)
        self.assertIsNone(id_from("홍길동"))
        self.assertIsNone(id_from("9" * 25))  # BIGINT 범위를 넘으면 DB 오류(500)가 나므로 검색에서 제외
        self.assertEqual(id_from("9" * 18), int("9" * 18))


if __name__ == "__main__":
    unittest.main()
