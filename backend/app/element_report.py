"""Read-only, location-scoped historical ferroalloy chemistry report."""
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select, and_
from sqlalchemy.orm import Session

from .database import get_db
from .models import (AttributeGroup, Material, QualityAttribute, Receipt, Sample,
                     Specification, SpecificationAttribute, Supplier, TestResult,
                     Plant, SmsLocation, StoreLocation, Disposition)
from .report_scope import parse_scope

router = APIRouter(prefix="/api/v1/reports/element-reports", tags=["Element Reports"])
IST = timezone(timedelta(hours=5, minutes=30))
MAX_POINTS = 20000


def utc_boundary(day):
    return datetime.combine(day, datetime.min.time(), IST).astimezone(timezone.utc).replace(tzinfo=None)


def utc_iso(value):
    if value is None:
        return None
    return value.replace(tzinfo=timezone.utc).isoformat()


def exact(value):
    return str(value) if isinstance(value, Decimal) else value


@router.get("/catalog")
def element_catalog(store_ids: str | None = None, db: Session = Depends(get_db)):
    locations = parse_scope(store_ids)
    materials = db.query(Material).filter(Material.material_category == "FERRO_ALLOY").order_by(Material.material_name, Material.id).all()
    material_ids = [m.id for m in materials]
    # Include historical specification versions; never use only the currently active one.
    attributes = (db.query(Specification.material_id, QualityAttribute.id, QualityAttribute.attribute_code,
                           QualityAttribute.attribute_name, QualityAttribute.uom)
                  .select_from(QualityAttribute)
                  .join(SpecificationAttribute, SpecificationAttribute.attribute_id == QualityAttribute.id)
                  .join(Specification, Specification.id == SpecificationAttribute.specification_id)
                  .join(AttributeGroup, QualityAttribute.group_id == AttributeGroup.id)
                  .filter(Specification.material_id.in_(material_ids),
                          QualityAttribute.data_type == "NUMERIC", AttributeGroup.group_code == "CHEMISTRY")
                  .distinct().order_by(QualityAttribute.attribute_code).all())
    vendors = (db.query(Receipt.material_id, Supplier.id, Supplier.supplier_code, Supplier.supplier_name)
               .select_from(Receipt)
               .join(Supplier, Supplier.id == Receipt.supplier_id)
               .filter(Receipt.material_id.in_(material_ids)))
    if locations is not None:
        vendors = vendors.filter(Receipt.store_id.in_(locations))
    vendors = vendors.distinct().order_by(Supplier.supplier_name, Supplier.id).all()
    options = {m.id: {"id": m.id, "code": m.material_code, "name": m.material_name,
                      "suppliers": [], "elements": []} for m in materials}
    for material_id, aid, code, name, unit in attributes:
        options[material_id]["elements"].append({"id": aid, "code": code, "name": name, "unit": unit})
    for material_id, sid, code, name in vendors:
        options[material_id]["suppliers"].append({"id": sid, "code": code, "name": name})
    return {"materials": list(options.values())}


@router.get("/series")
def element_series(material_id: str, attribute_id: str, date_from: date, date_to: date,
                   supplier_ids: str | None = None, sample_filter: str = "all",
                   store_ids: str | None = None, db: Session = Depends(get_db)):
    locations = parse_scope(store_ids, sample_filter)
    if sample_filter not in {"all", "final"}:
        raise HTTPException(400, "Select all or final samples.")
    if date_to < date_from or (date_to - date_from).days > 3660 or date_to == date.max:
        raise HTTPException(400, "Select a valid analysis date range of at most ten years.")
    material = db.get(Material, material_id)
    if not material or material.material_category != "FERRO_ALLOY":
        raise HTTPException(404, "Ferroalloy not found.")
    element = (db.query(QualityAttribute)
               .join(AttributeGroup, QualityAttribute.group_id == AttributeGroup.id)
               .join(SpecificationAttribute, SpecificationAttribute.attribute_id == QualityAttribute.id)
               .join(Specification, Specification.id == SpecificationAttribute.specification_id)
               .filter(QualityAttribute.id == attribute_id, QualityAttribute.data_type == "NUMERIC",
                       AttributeGroup.group_code == "CHEMISTRY", Specification.material_id == material_id).first())
    if not element:
        raise HTTPException(404, "Element not configured for this ferroalloy.")

    latest_decision = (select(Disposition.disposition).where(Disposition.receipt_id == Receipt.id)
                       .order_by(Disposition.decided_at.desc(), Disposition.id.desc())
                       .limit(1).correlate(Receipt).scalar_subquery())
    # Join the exact result attribute and its specification; mismatched legacy records
    # must not be charted under unrelated specification versions.
    query = (db.query(TestResult, Sample, Receipt, Supplier.supplier_name,
                      Specification.id, Specification.version, SpecificationAttribute.lsl,
                      SpecificationAttribute.usl, Plant.plant_name, SmsLocation.sms_name,
                      StoreLocation.store_name, latest_decision.label("disposition"))
             .select_from(TestResult)
             .join(Sample, Sample.id == TestResult.sample_id)
             .join(Receipt, Receipt.id == Sample.receipt_id)
             .join(Supplier, Supplier.id == Receipt.supplier_id)
             .join(SpecificationAttribute, SpecificationAttribute.id == TestResult.specification_attribute_id)
             .join(Specification, and_(Specification.id == SpecificationAttribute.specification_id,
                                       Specification.id == Receipt.specification_id,
                                       Specification.material_id == Receipt.material_id))
             .outerjoin(Plant, Plant.id == Receipt.plant_id)
             .outerjoin(SmsLocation, SmsLocation.id == Receipt.sms_id)
             .outerjoin(StoreLocation, StoreLocation.id == Receipt.store_id)
             .filter(Receipt.material_id == material_id,
                     SpecificationAttribute.attribute_id == attribute_id,
                     TestResult.numeric_result.isnot(None),
                     TestResult.entered_at >= utc_boundary(date_from),
                     TestResult.entered_at < utc_boundary(date_to + timedelta(days=1))))
    if locations is not None:
        query = query.filter(Receipt.store_id.in_(locations))
    if supplier_ids is not None:
        ids = {x.strip() for x in supplier_ids.split(",") if x.strip()}
        if len(ids) > 500:
            raise HTTPException(400, "Select at most 500 suppliers.")
        query = query.filter(Receipt.supplier_id.in_(ids))
    if sample_filter == "final":
        query = query.filter(Sample.is_final.is_(True), Sample.sample_status == "RESULTS_APPROVED",
                             TestResult.result_status == "APPROVED")
    rows = query.order_by(TestResult.entered_at, TestResult.id).limit(MAX_POINTS + 1).all()
    if len(rows) > MAX_POINTS:
        raise HTTPException(413, f"More than {MAX_POINTS:,} observations. Narrow the date range or supplier/location filter; results have not been truncated.")
    points = []
    for result, sample, receipt, supplier, spec_id, version, lsl, usl, plant, sms, store, disposition in rows:
        points.append({
            "id": result.id, "sample_id": sample.id, "sample_no": sample.sample_no,
            "receipt_no": receipt.receipt_no, "mid": receipt.material_identity,
            "sequence": receipt.resample_sequence, "sample_type": sample.sample_type,
            "sample_status": sample.sample_status, "is_final": sample.is_final,
            "supplier": supplier, "supplier_id": receipt.supplier_id, "location": " / ".join(x for x in (plant or receipt.plant_code,
                            sms or receipt.sms_code, store or receipt.store_code) if x),
            "receipt_date": utc_iso(receipt.receipt_datetime),
            "sample_date": utc_iso(sample.sample_datetime), "date": utc_iso(result.entered_at),
            "value": exact(result.numeric_result), "unit": element.uom,
            "spec_id": spec_id, "version": version, "lsl": exact(lsl), "usl": exact(usl),
            "result_status": result.result_status, "evaluation_status": result.evaluation_status,
            "disposition": disposition or receipt.inspection_status,
        })
    return {"points": points, "unit": element.uom, "code": element.attribute_code,
            "name": element.attribute_name, "date_from": date_from, "date_to": date_to}
