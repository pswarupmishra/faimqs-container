import asyncio
from datetime import date
from io import BytesIO
from unittest import TestCase
from unittest.mock import patch

from fastapi import HTTPException
from openpyxl import load_workbook

from app.daily_report import DAILY_LABELS, export_daily
from app.report_excel import visible_groups
from app.worklist_report import LABELS, export_worklist


DAY = date(2026, 12, 23)


def grouped_row(supplier, material, counts):
    return {"date": DAY, "supplier_id": supplier, "material_id": material,
            "supplier_name": "=literal supplier " + supplier,
            "material_name": "+literal material " + material, "counts": counts}


def workbook(response):
    async def collect():
        return b"".join([chunk async for chunk in response.body_iterator])
    return load_workbook(BytesIO(asyncio.run(collect())))


class ReportExcelTests(TestCase):
    def assert_grid(self, ws, rows, keys):
        self.assertEqual(ws.freeze_panes, "D2")
        self.assertEqual(ws.auto_filter.ref, ws.dimensions)
        self.assertEqual(ws.max_row, len(rows)+1)
        self.assertEqual(ws.max_column, len(keys)+3)
        self.assertEqual(ws["A1"].fill.fgColor.rgb[-6:], "24456B")
        self.assertTrue(ws["A1"].font.bold)
        for i, row in enumerate(rows, 2):
            self.assertEqual(ws.cell(i, 1).value.date(), row["date"])
            self.assertEqual(ws.cell(i, 2).value, row["supplier_name"])
            self.assertEqual(ws.cell(i, 2).data_type, "s")
            self.assertEqual(ws.cell(i, 3).value, row["material_name"])
            self.assertEqual(ws.cell(i, 3).data_type, "s")
            self.assertEqual([ws.cell(i, j).value for j in range(4, ws.max_column+1)],
                             [row["counts"][key] for key in keys])

    def test_daily_export_respects_visible_order_scope_and_counts(self):
        r1 = grouped_row("s1", "m1", {k: i for i,k in enumerate(DAILY_LABELS)})
        r2 = grouped_row("s2", "m2", {k: i+10 for i,k in enumerate(DAILY_LABELS)})
        ignored = grouped_row("s3", "m3", dict.fromkeys(DAILY_LABELS, 100))
        report = {"rows": [r1, r2, ignored], "excluded": 2}
        groups = [[DAY.isoformat(), "s2", "m2"], [DAY.isoformat(), "bad", "bad"],
                  [DAY.isoformat(), "s1", "m1"], [DAY.isoformat(), "s2", "m2"]]
        with patch("app.daily_report.daily_report", return_value=report) as query:
            response = export_daily({"groups": groups}, DAY, DAY, "store", None)
        query.assert_called_once_with(store_ids="store", db=None, date_from=DAY, date_to=DAY)
        self.assertIn("FAiQMS-daily-", response.headers["content-disposition"])
        wb = workbook(response)
        self.assert_grid(wb["Daily report"], [r2, r1], DAILY_LABELS)
        self.assertEqual(dict(wb["Report scope"].values)["Filtered MID count"], 10)
        self.assertEqual(dict(wb["Report scope"].values)["Visible grouped rows"], 2)

    def test_worklist_shared_layout_preserves_counts_and_scope(self):
        row = grouped_row("s1", "m1", {k: i for i,k in enumerate(LABELS)})
        with patch("app.worklist_report.build_report", return_value={
            "rows":[row], "as_of":DAY, "cutoff":"2026-12-23T18:29:59Z", "excluded":0,
        }):
            response = export_worklist({"groups":[[DAY.isoformat(),"s1","m1"]]}, DAY, DAY, DAY, None, None)
        wb=workbook(response)
        self.assert_grid(wb["MID Worklist"], [row], LABELS)
        self.assertIn("Report scope", wb.sheetnames)

    def test_empty_and_invalid_groups(self):
        for groups in (None, "bad", [["not", "enough"]], [[1,2,3]]):
            with self.assertRaises(HTTPException) as err:
                visible_groups({"rows":[]}, {"groups":groups})
            self.assertEqual(err.exception.status_code, 400)
        with patch("app.daily_report.daily_report", return_value={"rows":[], "excluded":0}):
            wb=workbook(export_daily({"groups":[]},DAY,DAY,None,None))
        self.assertEqual(wb["Daily report"].max_row,1)
        self.assertEqual(wb["Daily report"].freeze_panes,"D2")
