import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from app.infrastructure.hospital_csv_data import seed_hospitals_if_empty


class HospitalSeedTests(unittest.IsolatedAsyncioTestCase):
    async def test_existing_data_skips_csv_loading_and_updates(self):
        connection = SimpleNamespace(execute=AsyncMock(), scalar=AsyncMock(return_value=True))
        with patch("app.infrastructure.hospital_csv_data.load_rows") as load:
            self.assertEqual(await seed_hospitals_if_empty(connection), 0)
        load.assert_not_called()
        self.assertIn("LOCK TABLE hospitals", str(connection.execute.call_args.args[0]))

    async def test_empty_table_loads_and_inserts_csv(self):
        connection = SimpleNamespace(execute=AsyncMock(), scalar=AsyncMock(return_value=False))
        rows = [{"id": 1}]
        with (
            patch("app.infrastructure.hospital_csv_data.load_rows", return_value=rows),
            patch("app.infrastructure.hospital_csv_data.insert_rows", new_callable=AsyncMock) as insert,
        ):
            self.assertEqual(await seed_hospitals_if_empty(connection), 1)
        insert.assert_awaited_once_with(connection, rows)

    async def test_invalid_csv_fails_initialization(self):
        connection = SimpleNamespace(execute=AsyncMock(), scalar=AsyncMock(return_value=False))
        with patch("app.infrastructure.hospital_csv_data.load_rows", side_effect=ValueError("invalid CSV")):
            with self.assertRaises(ValueError):
                await seed_hospitals_if_empty(connection)
