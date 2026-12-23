import asyncio
import json
import unittest
from datetime import date, datetime, timedelta
from io import BytesIO
from types import SimpleNamespace as NS

from openpyxl import load_workbook
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from app.database import Base
from app.demo_data import load_demo_data
from app.resampling_workload import build_report, summarize_workload, aggregate, export_workload, METRICS
from app.models import Receipt
from app.daily_report import daily_report

DAY=date(2026,12,17)
def at(day,hour=0,minute=0):
    return datetime(2026,12,day,hour,minute)
def r(mid,seq,when,status="DRAFT",**kw):
    data=dict(id=f"{mid}-{seq}",receipt_no=f"MR-{mid}-{seq}",material_identity=mid,resample_sequence=seq,
              receipt_datetime=when,inspection_status=status,plant_id="p",sms_id="s",store_id="store",
              plant_code="P",sms_code="S",store_code="Store",supplier_id="supplier",supplier_name="Supplier",
              material_id="material",material_name="Ferro Silicon")
    data.update(kw);return NS(**data)
def s(receipt,sid,when,status="RESULTS_APPROVED",final=False):
    return NS(id=sid,receipt_id=receipt.id,sample_datetime=when,sample_status=status,
              sample_type="INITIAL" if receipt.resample_sequence==0 else "RETEST",is_final=final)
def d(receipt,outcome,when):
    return NS(id=receipt.id,receipt_id=receipt.id,disposition=outcome,decided_at=when)
def t(sample,when,value=1,text=None,attribute="Mn"):
    return NS(sample_id=sample.id,entered_at=when,numeric_result=value,text_result=text,
              attribute_id=attribute,attribute_code=attribute)
def e(receipt,stage,when,sample_id=None,after=None,field="Sample status"):
    return NS(id=f"{receipt.id}-{stage}-{when}",receipt_id=receipt.id,sample_id=sample_id,
              changed_at=when,stage=stage,changes_json=json.dumps([{"field":field,"after":after}]))

class ResamplingWorkloadTests(unittest.TestCase):
    def setUp(self):
        self.a0=r("a",0,at(17,6),"REJECTED")
        self.a1=r("a",1,at(18,9),"REJECTED")
        self.a2=r("a",2,at(19,7),"ACCEPTED")
        self.b0=r("b",0,at(17,7))
        self.c0=r("c",0,at(17,8),"REJECTED")
        self.c1=r("c",1,at(18,8))
        self.bad0=r("bad",0,at(17))
        self.bad1=r("bad",1,at(18),store_id="inconsistent")
        self.gap0=r("gap",0,at(17))
        self.gap2=r("gap",2,at(18))
        self.receipts=[self.a0,self.a1,self.a2,self.b0,self.c0,self.c1,self.bad0,self.bad1,self.gap0,self.gap2]
        a0=s(self.a0,"sample0",at(17,3));a1=s(self.a1,"sample1",at(18,18,29));a1b=s(self.a1,"sample1b",at(18,18,30))
        a2=s(self.a2,"sample2",at(19,2),final=True);c0=s(self.c0,"samplec",at(17,4))
        self.samples=[a0,a1,a1b,a2,c0]
        self.decisions=[d(self.a0,"REJECTED",at(17,10)),d(self.a1,"REJECTED",at(18,20)),
                        d(self.a2,"ACCEPTED",at(19,10)),d(self.c0,"REJECTED",at(17,11))]
        self.tests=[t(a0,at(17,8)),t(a1,at(18,18,29),0),t(a1,at(18,18,30),2,attribute="Si"),
                    t(a1b,at(19,1),None,"PASS",attribute="Visual"),t(a1b,at(19,1),None,None,"C"),t(a2,at(19,3))]
        self.events=[e(self.a1,1,at(18,3)),e(self.a1,6,at(18,10),"sample1","RECEIVED_AT_LAB"),
                     e(self.a1,10,at(18,18,30),"sample1","RESULTS_APPROVED"),
                     e(self.a1,10,at(18,19),"sample1","True",field="Final sample"),
                     e(self.a2,10,at(19,5),"sample2","RESULTS_APPROVED")]

    def run_report(self,start=DAY,end=DAY,basis="mr"):
        return summarize_workload(self.receipts,self.samples,self.decisions,self.tests,self.events,start,end,basis)

    def test_cohort_distinct_mid_frequency_test_records_and_tat(self):
        result=self.run_report();self.assertEqual(len(result["rows"]),1)
        counts=result["totals"]["counts"]
        self.assertEqual(result["excluded"],2)
        self.assertEqual((counts["total"],counts["r0"],counts["resampled"],counts["r1"],counts["r2"]),(3,1,2,1,1))
        self.assertEqual(counts["additional_mrs"],3)
        self.assertEqual(counts["additional_samples"],3)
        self.assertEqual(counts["additional_tests"],4) # numeric zero and nonempty text count; blank record does not
        self.assertEqual(counts["rate"],66.67);self.assertEqual(counts["workload_pct"],100)
        self.assertEqual(counts["pending"],1);self.assertEqual(result["totals"]["stages"],{"receipt_submission":1})
        self.assertEqual(counts["avg_extra_tat"],48)
        self.assertEqual(counts["avg_resample_tat"],31)
        self.assertEqual(counts["tat_n"],1);self.assertEqual(counts["resample_tat_n"],1)
        self.assertEqual(counts["lab_approved"],2);self.assertEqual(counts["lab_timed"],1);self.assertEqual(counts["lab_hours"],8.5)
        self.assertEqual(sum(x["count"] for x in result["totals"]["elements"]),4)
        self.assertEqual(sum(x["count"] for x in result["totals"]["locations"]),4)
        self.assertCountEqual(result["totals"]["transitions"],[{"initial":"REJECTED","latest":"ACCEPTED","count":1},{"initial":"REJECTED","latest":"WIP","count":1}])

    def test_activity_date_boundaries_and_distinct_totals(self):
        result=self.run_report(date(2026,12,18),date(2026,12,19),"activity")
        rows=result["rows"];self.assertEqual(len(rows),2)
        self.assertEqual(rows[0]["counts"]["additional_mrs"],2)
        self.assertEqual(rows[0]["counts"]["additional_samples"],1)
        self.assertEqual(rows[0]["counts"]["additional_tests"],1)
        self.assertEqual(rows[1]["counts"]["additional_samples"],2)
        self.assertEqual(rows[1]["counts"]["additional_tests"],3)
        self.assertEqual(rows[1]["counts"]["lab_hours"],8.5)
        counts=result["totals"]["counts"]
        self.assertEqual(sum(row["counts"]["total"] for row in rows),3)
        self.assertEqual(counts["total"],2)
        self.assertEqual(counts["resampled"],2)
        self.assertEqual(counts["additional_tests"],4)
        self.assertIsNone(counts["rate"]);self.assertIsNone(counts["workload_pct"])
        self.assertEqual(counts["avg_extra_tat"],48)
        self.assertEqual(counts["pending"],1)

    def test_missing_tat_and_hold_not_complete(self):
        self.a2.inspection_status="ON_HOLD"
        result=self.run_report()["totals"]
        self.assertIsNone(result["counts"]["avg_extra_tat"])
        self.assertEqual(result["counts"]["tat_n"],0)
        self.assertEqual(result["counts"]["pending"],2)
        self.assertEqual(result["stages"],{"on_hold":1,"receipt_submission":1})

    def test_db_scope_reconciliation_and_export(self):
        engine=create_engine("sqlite://");Base.metadata.create_all(engine)
        with sessionmaker(bind=engine)() as db:
            load_demo_data(db,sample_count=100,anchor=at(23,1))
            end=date(2026,12,23)
            for basis in ("mr","activity"):
                report=build_report(db,DAY,end,basis,None)
                self.assertGreater(report["totals"]["counts"]["total"],0)
                self.assertEqual(report["totals"]["counts"]["additional_tests"],sum(r["counts"]["additional_tests"] for r in report["rows"]))
                self.assertEqual(report["totals"],aggregate([m for r in report["rows"] for m in r["mids"]],basis))
                self.assertEqual(build_report(db,DAY,end,basis,"")["rows"],[])
            report=build_report(db,DAY,end,"mr",None)
            home=daily_report(db=db,date_from=DAY,date_to=end)["totals"]
            self.assertEqual(report["totals"]["counts"]["total"],home["total"])
            self.assertEqual(report["totals"]["counts"]["additional_mrs"],sum(m["cycles"] for row in report["rows"] for m in row["mids"]))
            row=report["rows"][0]
            response=export_workload({"groups":[[row["date"].isoformat(),row["supplier_id"],row["material_id"]]]},DAY,end,"mr",None,db)
            async def content():
                return b"".join([chunk async for chunk in response.body_iterator])
            workbook=load_workbook(BytesIO(asyncio.run(content())))
            ws=workbook["Resampling workload"]
            self.assertEqual(ws.max_row,2);self.assertEqual(ws.max_column,len(METRICS)+3)
            self.assertEqual(ws.freeze_panes,"D2")
            self.assertTrue(all(c.comment for c in ws[1]))
            self.assertEqual(workbook["MID detail"].max_row,len(row["mids"])+1)
            self.assertEqual(ws.auto_filter.ref,ws.dimensions)
            self.assertEqual(ws["A1"].fill.fgColor.rgb[-6:],"24456B")
            self.assertIn("Report scope",workbook.sheetnames)
            self.assertIn("Filtered totals",workbook.sheetnames)
            activity=build_report(db,DAY,end,"activity",None)
            ordered=list(reversed(activity["rows"][:3]))
            response=export_workload({"groups":[[r["date"].isoformat(),r["supplier_id"],r["material_id"]] for r in ordered]},DAY,end,"activity",None,db)
            workbook=load_workbook(BytesIO(asyncio.run(content())))
            ws=workbook["Resampling workload"]
            self.assertEqual(ws["A1"].value,"Activity date")
            self.assertEqual(ws.max_row,len(ordered)+1)
            self.assertEqual(ws.freeze_panes,"D2")
            self.assertEqual([ws.cell(i,2).value for i in range(2,ws.max_row+1)],[r["supplier_name"] for r in ordered])
            self.assertEqual(dict(workbook["Report scope"].values)["Date basis"],"activity")

        engine.dispose()
