from __future__ import annotations

from datetime import date, datetime, timedelta
from .date_scope import DateBasis, date_scope, within
from .ilog import read_ilog, mr_network, comparison_metadata
from contextlib import asynccontextmanager
import re
import json
import hashlib
import hmac
import secrets
import os
from pathlib import Path
from collections import defaultdict
from decimal import Decimal
from statistics import mean, pstdev
from typing import Optional, Literal
from fastapi import FastAPI, Depends, HTTPException, Query, Request, UploadFile, File, Form
from fastapi.responses import JSONResponse, Response
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.orm import Session, joinedload, aliased
from sqlalchemy import select, func, and_, or_, inspect, text, case
from sqlalchemy.exc import IntegrityError
from .database import Base, get_engine, get_db, SessionLocal
from .models import *
from .schemas import *
from .demo_data import DemoMasterConflict, clear_all_data, load_demo_data, load_demo_master_data
from .attention.api import router as attention_router
from .sqi.api import router as sqi_router, seed_defaults as seed_sqi_defaults
from .receipt_identity import identity, IDENTITY_FIELDS, ensure_receipt_identity_schema
from .workflow_log import record as log_workflow, change as workflow_change, receipt_changes, history as workflow_history

from .report_scope import receipt_scope, selected_samples
from .summary import router as summary_router
from .reporting.demo import router as superset_demo_router
from .reporting.api import router as reporting_router
from .reporting.provision import provision as provision_reporting
from .database_configuration import router as database_configuration_router
from .deployment_topology import router as deployment_topology_router
from .tat_report import router as tat_report_router
from .calendar_report import router as calendar_report_router
from .mid_lifecycle import router as mid_lifecycle_router
from .daily_report import router as daily_report_router
from .location_access import assigned
from .page_access import children, permits
from .day_review import router as day_review_router
from .lab_performance import router as lab_performance_router
from .pending_jobs import router as pending_jobs_router
from .worklist_report import router as worklist_report_router
from .resampling_workload import router as resampling_workload_router
from .element_report import router as element_report_router
from .executive_resampling import router as executive_resampling_router
from . import executive_drilldown
from .alerts import router as alerts_router, seed_defaults as seed_alert_defaults
from .workflow_configuration import router as workflow_configuration_router, seed_defaults as seed_workflow_defaults

@asynccontextmanager
async def lifespan(app):
    # PostgreSQL schema is created from the current models. Historical SQLite
    # extensions are handled offline, not by rewriting specifications on startup.
    Base.metadata.create_all(bind=get_engine())
    from .receipt_identity import ensure_final_sample_schema
    ensure_final_sample_schema(get_engine())
    ensure_receipt_identity_schema(get_engine())
    from .disposition_schema import ensure_disposition_schema
    ensure_disposition_schema(get_engine())
    ensure_master_user()
    seed_sqi_defaults()
    seed_alert_defaults()
    seed_workflow_defaults()
    provision_reporting()
    yield


app = FastAPI(title="FA-IQM API", version="0.1.0", lifespan=lifespan)
app.include_router(attention_router)
app.include_router(alerts_router)
app.include_router(tat_report_router)
app.include_router(calendar_report_router)
app.include_router(mid_lifecycle_router)
app.include_router(daily_report_router)
app.include_router(worklist_report_router)
app.include_router(pending_jobs_router)
app.include_router(day_review_router)
app.include_router(lab_performance_router)
app.include_router(resampling_workload_router)
app.include_router(element_report_router)
app.include_router(executive_resampling_router)
app.include_router(database_configuration_router)
app.include_router(deployment_topology_router)
app.include_router(reporting_router)
app.include_router(summary_router)
app.include_router(superset_demo_router)
app.include_router(workflow_configuration_router)
app.include_router(sqi_router)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

APP_PAGES = [
    {"key":"dashboard","label":"Dashboard"},{"key":"receipts","label":"Receipts"},
    {"key":"new","label":"New Receipt"},{"key":"analysis","label":"Analysis"},
    {"key":"sqi","label":"Supplier Quality Intelligence"},{"key":"attention","label":"Attention Engine"},{"key":"report","label":"Reports"},
    {"key":"config","label":"Configuration"},{"key":"docs","label":"Documentation"},
    {"key":"users","label":"User Management"},
]

PAGE_TREE = [dict(page,children=children(page["key"])) for page in APP_PAGES]
PAGE_KEYS = {item["key"] for page in PAGE_TREE for item in [page, *page["children"]]}


def password_hash(password):
    salt=secrets.token_bytes(16); digest=hashlib.pbkdf2_hmac("sha256",password.encode(),salt,210000)
    return f"pbkdf2_sha256$210000${salt.hex()}${digest.hex()}"

def password_matches(password,encoded):
    try:
        algorithm,rounds,salt,digest=encoded.split("$")
        candidate=hashlib.pbkdf2_hmac("sha256",password.encode(),bytes.fromhex(salt),int(rounds)).hex()
        return algorithm=="pbkdf2_sha256" and hmac.compare_digest(candidate,digest)
    except (ValueError,TypeError): return False

def user_payload(user):
    pages=json.loads(user.group.page_permissions_json or "[]")
    return {"id":user.id,"username":user.username,"display_name":user.display_name,"active":user.active,
        "store_id":user.location.store_id if user.location else None, "store_ids":assigned(user),
        "is_master":user.is_master,"group_id":user.group_id,"group_name":user.group.group_name,"pages":pages}

def initial_admin_password():
    # Docker supplies a persistent, generated bootstrap password for new databases.
    # Standalone installations retain the original behavior unless configured.
    configured = os.getenv("FAIMQS_ADMIN_PASSWORD")
    if configured:
        if len(configured) < 8:
            raise RuntimeError("FAIMQS_ADMIN_PASSWORD must contain at least 8 characters")
        return configured
    path = os.getenv("FAIMQS_ADMIN_PASSWORD_FILE")
    if path:
        target = Path(path)
        if not target.exists():
            target.parent.mkdir(parents=True, exist_ok=True)
            fd = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with os.fdopen(fd, "w") as output:
                output.write(secrets.token_urlsafe(24) + "\n")
        return target.read_text().strip()
    return "admin@123"


def ensure_master_user():
    db=SessionLocal()
    try:
        group=db.query(UserGroup).filter(UserGroup.group_name=="Administrators").first()
        if not group:
            group=UserGroup(group_name="Administrators",page_permissions_json=json.dumps([page["key"] for page in APP_PAGES]),is_system=True);db.add(group);db.flush()

        admin=db.query(AppUser).filter(func.lower(AppUser.username)=="admin").first()
        if not admin:
            db.add(AppUser(username="admin",display_name="Master Administrator",password_hash=password_hash(initial_admin_password()),group_id=group.id,active=True,is_master=True))
        db.commit()
    finally: db.close()


@app.middleware("http")
async def authenticate_api(request:Request,call_next):
    path=request.url.path
    if request.method=="OPTIONS" or not path.startswith("/api/v1/") or path in {"/api/v1/health","/api/v1/auth/login","/api/v1/reports/self-service/redeem","/api/v1/reports/self-service/validate"}:
        return await call_next(request)
    authorization=request.headers.get("authorization","")
    token=authorization[7:] if authorization.lower().startswith("bearer ") else ""
    db=SessionLocal()
    try:
        token_digest=hashlib.sha256(token.encode()).hexdigest() if token else ""
        session=(db.query(AuthSession).options(joinedload(AuthSession.user).joinedload(AppUser.group),
            joinedload(AuthSession.user).joinedload(AppUser.location))
            .filter(AuthSession.token_hash==token_digest,AuthSession.expires_at>datetime.utcnow()).first())
        if not session or not session.user.active: return JSONResponse({"detail":"Authentication required"},status_code=401)
        pages=set(json.loads(session.user.group.page_permissions_json or "[]")); required=set()
        if path.startswith("/api/v1/admin/"): required={"users"}
        elif path.startswith("/api/v1/alerts/"): required={"dashboard"}
        elif path.startswith("/api/v1/sqi/"): required={"sqi"}
        elif path.startswith("/api/v1/attention/"): required={"attention"}
        elif path.startswith("/api/v1/analysis/"): required={"analysis"}
        elif path.startswith("/api/v1/reports/"): required={"report"}
        elif path=="/api/v1/dashboard" or path.startswith("/api/v1/dashboard/"): required={"dashboard"}
        elif path.startswith("/api/v1/documentation/"): required={"docs"}
        elif path.startswith("/api/v1/samples/"): required={"receipts"}
        elif path.startswith("/api/v1/receipts"):
            required={"new"} if (request.method=="POST" and path in {"/api/v1/receipts","/api/v1/receipts/identity-check"}) or path.endswith(("/resample-form","/internal-batch-suggestion")) else {"dashboard","receipts","report"}
        elif path.startswith("/api/v1/config/"):
            required={"config"}
            if request.method=="GET" and path.split("/")[-1] in {"plants","sms-locations","store-locations"}:
                required.add("new")
        elif path in {"/api/v1/materials","/api/v1/suppliers"}: required={"config","new","analysis","report"}
        if not permits(pages, path.rstrip("/"), request.method, required): return JSONResponse({"detail":"You do not have access to this application page"},status_code=403)
        user = session.user
        ids = assigned(user)
        request.state.sites = None
        if not user.is_master:
            request.state.sites = [s for s in executive_locations(db) if s["id"] in ids]
            if path.startswith("/api/v1/reports/self-service/") or path.startswith("/api/v1/config/reset-") or path.startswith("/api/v1/config/load-demo"):
                return JSONResponse({"detail":"This operation requires unrestricted location access."},status_code=403)
        request.state.user=user
        # User and group are eagerly loaded. Release the pooled connection
        # before the endpoint obtains its own session.
        db.close()
        return await call_next(request)
    finally: db.close()

def require_user_management(request:Request):
    if not permits(set(json.loads(request.state.user.group.page_permissions_json or "[]")),request.url.path,request.method,{"users"}):
        raise HTTPException(403,"User Management access is required")

def protect_administrators(request, group, proposed=()):
    """Delegated account/group managers cannot grant themselves full administration."""
    actor = set(json.loads(request.state.user.group.page_permissions_json or "[]"))
    if group and group.is_system and not getattr(request.state.user,"is_master",False):
        raise HTTPException(403,"Only the master administrator may manage system accounts.")
    if "users" in actor:
        return
    existing = json.loads(group.page_permissions_json or "[]") if group else []
    if (group and group.is_system) or any(k.split(":")[0]=="users" for k in [*existing, *proposed]):
        raise HTTPException(403, "Full User Management access is required to manage administrators.")


def group_grants(payload):
    keys = payload.get("pages", [])
    if not isinstance(keys, list) or any(not isinstance(k,str) or k not in PAGE_KEYS for k in keys):
        raise HTTPException(400, "Unknown page permission")
    selected = set(keys)
    for page in PAGE_TREE:
        parts = {c["key"] for c in page["children"]}
        if parts and (page["key"] in selected or parts <= selected):
            selected.difference_update(parts)
            selected.add(page["key"])
    return [item["key"] for page in PAGE_TREE for item in [page,*page["children"]] if item["key"] in selected]


@app.post("/api/v1/auth/login")
def login(payload:dict,db:Session=Depends(get_db)):
    username=str(payload.get("username","")).strip().lower(); password=str(payload.get("password", ""))
    user=db.query(AppUser).options(joinedload(AppUser.group),joinedload(AppUser.location)).filter(func.lower(AppUser.username)==username).first()
    if not user or not user.active or not password_matches(password,user.password_hash): raise HTTPException(401,"Invalid username or password")
    token=secrets.token_urlsafe(36); db.add(AuthSession(user_id=user.id,token_hash=hashlib.sha256(token.encode()).hexdigest(),expires_at=datetime.utcnow()+timedelta(hours=12)));db.commit()
    return {"token":token,"user":user_payload(user)}

@app.get("/api/v1/auth/me")
def auth_me(request:Request): return user_payload(request.state.user)

@app.post("/api/v1/auth/logout")
def logout(request:Request,db:Session=Depends(get_db)):
    token=request.headers.get("authorization","")[7:]
    db.query(AuthSession).filter(AuthSession.token_hash==hashlib.sha256(token.encode()).hexdigest()).delete();db.commit()
    return {"message":"Signed out"}

@app.get("/api/v1/admin/pages")
def admin_pages(request:Request): require_user_management(request); return PAGE_TREE

@app.get("/api/v1/admin/groups")
def admin_groups(request:Request,db:Session=Depends(get_db)):
    require_user_management(request);return [{"id":row.id,"group_name":row.group_name,"pages":json.loads(row.page_permissions_json or "[]"),"is_system":row.is_system,"user_count":db.query(AppUser).filter(AppUser.group_id==row.id).count()} for row in db.query(UserGroup).order_by(UserGroup.group_name).all()]

@app.post("/api/v1/admin/groups")
def create_group(payload:dict,request:Request,db:Session=Depends(get_db)):
    require_user_management(request);name=str(payload.get("group_name","")).strip();pages=group_grants(payload)
    protect_administrators(request, None, pages)
    if not name: raise HTTPException(400,"Group name is required")
    if db.query(UserGroup).filter(func.lower(UserGroup.group_name)==name.lower()).first(): raise HTTPException(409,"User group already exists")
    row=UserGroup(group_name=name,page_permissions_json=json.dumps(pages));db.add(row);db.commit();return {"id":row.id}

@app.put("/api/v1/admin/groups/{group_id}")
def update_group(group_id:str,payload:dict,request:Request,db:Session=Depends(get_db)):
    require_user_management(request);row=db.get(UserGroup,group_id)
    if not row: raise HTTPException(404,"User group not found")
    pages=group_grants(payload)
    protect_administrators(request, row, pages)
    if row.is_system and "users" not in pages: raise HTTPException(409,"Administrators must retain User Management access")
    row.group_name=str(payload.get("group_name",row.group_name)).strip();row.page_permissions_json=json.dumps(pages);db.commit();return {"message":"User group updated"}

@app.delete("/api/v1/admin/groups/{group_id}")
def delete_group(group_id:str,request:Request,db:Session=Depends(get_db)):
    require_user_management(request);row=db.get(UserGroup,group_id)
    if not row: raise HTTPException(404,"User group not found")
    protect_administrators(request, row)
    if row.is_system or db.query(AppUser).filter(AppUser.group_id==group_id).count(): raise HTTPException(409,"System or assigned groups cannot be deleted")
    db.delete(row);db.commit();return {"message":"User group deleted"}

@app.get("/api/v1/admin/locations")
def user_locations(request: Request, db: Session = Depends(get_db)):
    require_user_management(request)
    return executive_locations(db)


def assign_sites(db, user, payload):
    ids = payload.get("store_ids", [payload.get("store_id")] if payload.get("store_id") else [])
    if not isinstance(ids,list) or any(not isinstance(k,str) for k in ids):
        raise HTTPException(400,"Invalid location selection")
    ids = list(dict.fromkeys(ids))
    active = {s["id"] for s in executive_locations(db)}
    if (not ids and not user.is_master) or not set(ids)<=active:
        raise HTTPException(400,"Choose at least one active location within your access.")
    assign_location(db,user,ids[0] if ids else None)
    user.additional_locations = [AdditionalUserLocation(store_id=k) for k in ids[1:]]


def assign_location(db, user, store_id):
    if not store_id and user.is_master:
        user.location = None
        return
    if not store_id or not any(row["id"] == store_id for row in executive_locations(db)):
        raise HTTPException(400, "Select an active plant, SMS and store location.")
    if user.location:
        user.location.store_id = store_id
    else:
        user.location = UserLocation(store_id=store_id)


@app.get("/api/v1/admin/users")
def admin_users(request:Request,db:Session=Depends(get_db)):
    require_user_management(request)
    users = db.query(AppUser).options(joinedload(AppUser.group),joinedload(AppUser.location),
        joinedload(AppUser.additional_locations)).order_by(AppUser.username).all()
    return [user_payload(row) for row in users if manageable(db, row)]


def manageable(db, user):
    if "stores" not in db.info:
        return True
    return not user.is_master and bool(assigned(user)) and set(assigned(user)) <= set(db.info["stores"])

@app.post("/api/v1/admin/users")
def create_user(payload:dict,request:Request,db:Session=Depends(get_db)):
    require_user_management(request);username=str(payload.get("username","")).strip().lower();password=str(payload.get("password", ""));group=db.get(UserGroup,payload.get("group_id"))
    if not username or not payload.get("display_name") or len(password)<8 or not group: raise HTTPException(400,"Username, display name, valid group and an 8-character password are required")
    protect_administrators(request, group)
    if db.query(AppUser).filter(func.lower(AppUser.username)==username).first(): raise HTTPException(409,"Username already exists")
    row=AppUser(username=username,display_name=str(payload["display_name"]).strip(),password_hash=password_hash(password),group_id=group.id,active=True)
    assign_sites(db, row, payload)
    db.add(row);db.commit();return {"id":row.id}

@app.put("/api/v1/admin/users/{user_id}")
def update_user(user_id:str,payload:dict,request:Request,db:Session=Depends(get_db)):
    require_user_management(request);row=db.get(AppUser,user_id)
    if not row or not manageable(db,row): raise HTTPException(404,"User not found")
    protect_administrators(request, row.group)
    if "store_id" in payload or "store_ids" in payload:
        assign_sites(db, row, payload)
    if payload.get("display_name"): row.display_name=str(payload["display_name"]).strip()
    if payload.get("group_id") and not row.is_master:
        if not db.get(UserGroup,payload["group_id"]): raise HTTPException(400,"User group not found")
        protect_administrators(request, db.get(UserGroup,payload["group_id"]))
        row.group_id=payload["group_id"]
    if "active" in payload and not row.is_master: row.active=bool(payload["active"])
    if payload.get("password"):
        if len(str(payload["password"]))<8: raise HTTPException(400,"Password must contain at least 8 characters")
        row.password_hash=password_hash(str(payload["password"]))
    db.commit();return {"message":"User updated"}

@app.delete("/api/v1/admin/users/{user_id}")
def delete_user(user_id:str,request:Request,db:Session=Depends(get_db)):
    require_user_management(request);row=db.get(AppUser,user_id)
    if not row or not manageable(db,row): raise HTTPException(404,"User not found")
    protect_administrators(request, row.group)
    if row.is_master: raise HTTPException(409,"The master admin user cannot be deleted")
    db.query(AuthSession).filter(AuthSession.user_id==row.id).delete();db.delete(row);db.commit();return {"message":"User deleted"}

def next_no(db, model, prefix):
    n = db.scalar(select(func.count()).select_from(model.__table__)) + 1
    return f"{prefix}-{datetime.now():%Y%m%d}-{n:05d}"

def current_master_query(db, model, entity_type):
    archived = db.query(MasterResetArchive.entity_id).filter(MasterResetArchive.entity_type == entity_type)
    return db.query(model).filter(~model.id.in_(archived))

def restore_master(db, model, entity_type, code_column, code):
    row = db.query(model).filter(func.upper(code_column) == code).first()
    if not row:
        return None
    marker = db.query(MasterResetArchive).filter(
        MasterResetArchive.entity_type == entity_type,
        MasterResetArchive.entity_id == row.id,
    ).first()
    if not marker:
        raise HTTPException(409, f"{entity_type.replace('_', ' ').title()} code already exists")
    db.delete(marker)
    return row

def resolve_spec(db, material_id, supplier_id=None, transaction_at=None):
    """Resolve the specification that was effective at the material transaction time.
    The selected specification is persisted on the receipt and remains the validation
    basis for that batch even if the master specification later expires or changes.
    """
    at = transaction_at or datetime.utcnow()
    q = db.query(Specification).filter(
        Specification.material_id == material_id,
        Specification.status.in_(["APPROVED","APPROVED_HISTORY"]),
        Specification.created_at <= at,
        ~Specification.id.in_(db.query(MasterResetArchive.entity_id).filter(MasterResetArchive.entity_type == "specification")),
    )
    return q.order_by(Specification.created_at.desc()).first()

def next_spec_version(version: str):
    match=re.search(r"(\d+)(?!.*\d)",version)
    if not match: return f"{version}-1"
    number=str(int(match.group(1))+1).zfill(len(match.group(1)))
    return f"{version[:match.start()]}{number}{version[match.end():]}"

@app.get("/api/v1/health")
def health(): return {"status":"ok"}

from . import data_model_snapshot

@app.get("/api/v1/documentation/data-model")
def documentation_data_model():
    try:return {"snapshot":data_model_snapshot.load()}
    except (ValueError,OSError):raise HTTPException(503,"Saved data model is unavailable. Refresh to recreate it.")

@app.post("/api/v1/documentation/data-model/refresh")
def refresh_documentation_data_model(db:Session=Depends(get_db)):
    if not data_model_snapshot.LOCK.acquire(blocking=False):raise HTTPException(409,"A data model refresh is already running")
    try:
        snapshot=build_documentation_data_model(db)
        data_model_snapshot.save(snapshot)
        return {"snapshot":snapshot}
    except Exception:
        raise HTTPException(503,"Data model refresh failed. The last saved snapshot is preserved.")
    finally:data_model_snapshot.LOCK.release()

def build_documentation_data_model(db):
    connection = db.connection()
    schema = inspect(connection)
    schema_name = schema.default_schema_name
    table_names = sorted(schema.get_table_names(schema=schema_name))
    preparer = connection.dialect.identifier_preparer
    tables=[]; total_rows=0; total_table_bytes=0; total_index_bytes=0
    for table_name in table_names:
        pk_columns = set(schema.get_pk_constraint(table_name, schema=schema_name).get("constrained_columns") or [])
        columns=[]
        for column in schema.get_columns(table_name, schema=schema_name):
            columns.append({"name":column["name"],"type":str(column["type"]),"nullable":column.get("nullable",True),"primary_key":column["name"] in pk_columns})
        foreign_keys=[]
        for key in schema.get_foreign_keys(table_name, schema=schema_name):
            for source,target in zip(key.get("constrained_columns",[]),key.get("referred_columns",[])):
                foreign_keys.append({"column":source,"target_table":key.get("referred_table"),"target_column":target})
        indexes=schema.get_indexes(table_name, schema=schema_name)
        # Include PK/UNIQUE indexes in the displayed list as well as storage totals.
        qualified = f"{preparer.quote_schema(schema_name)}.{preparer.quote(table_name)}"
        known = {index["name"] for index in indexes}
        constraints = [schema.get_pk_constraint(table_name, schema=schema_name), *schema.get_unique_constraints(table_name, schema=schema_name)]
        for constraint in constraints:
            name = constraint.get("name")
            if name and name not in known:
                indexes.append({"name":name,"unique":True,"column_names":constraint.get("constrained_columns") or constraint.get("column_names") or []})
                known.add(name)
        row_count=int(db.execute(text(f"SELECT COUNT(*) FROM {qualified}")).scalar() or 0)
        table_bytes, index_bytes = db.execute(text("""
            SELECT pg_table_size(CAST(:relation AS regclass)), pg_indexes_size(CAST(:relation AS regclass))
        """), {"relation":qualified}).one()
        total_rows+=row_count;total_table_bytes+=table_bytes;total_index_bytes+=index_bytes
        tables.append({"name":table_name,"columns":columns,"foreign_keys":foreign_keys,"indexes":indexes,
            "row_count":row_count,"table_bytes":table_bytes,"index_bytes":index_bytes})
    database_bytes=int(db.execute(text("SELECT pg_database_size(current_database())")).scalar() or 0)
    connection_info=db.execute(text("SELECT current_database(), current_schema(), inet_server_addr()::text, inet_server_port(), version()")).one()
    url=connection.engine.url
    return {"generated_at":datetime.utcnow().isoformat()+"Z","connection":{"database":connection_info[0],"schema":connection_info[1],"host":url.host or connection_info[2] or "local socket","port":url.port or connection_info[3],"server_address":connection_info[2],"version":connection_info[4]},"database":"PostgreSQL","table_count":len(tables),"total_rows":total_rows,
        "database_bytes":database_bytes,"table_bytes":total_table_bytes,"index_bytes":total_index_bytes,"tables":tables}

@app.get("/api/v1/materials", response_model=list[MaterialOut])
def materials(db: Session=Depends(get_db)): return current_master_query(db, Material, "material").filter(Material.active==True).all()

@app.get("/api/v1/suppliers", response_model=list[SupplierOut])
def suppliers(db: Session=Depends(get_db)): return current_master_query(db, Supplier, "supplier").filter(Supplier.active==True).all()

# -------------------- Configuration masters --------------------
@app.get("/api/v1/config/plants")
def plants(db: Session=Depends(get_db)):
    return current_master_query(db, Plant, "plant").order_by(Plant.plant_code).all()

@app.post("/api/v1/config/plants")
def create_plant(data: PlantCreate, db: Session=Depends(get_db)):
    code=data.plant_code.strip().upper()
    row=restore_master(db, Plant, "plant", Plant.plant_code, code)
    if row:
        row.plant_name=data.plant_name.strip(); row.active=data.active
    else:
        row=Plant(plant_code=code,plant_name=data.plant_name.strip(),active=data.active); db.add(row)
    db.commit(); db.refresh(row); return row

@app.get("/api/v1/config/sms-locations")
def sms_locations(db: Session=Depends(get_db)):
    rows=current_master_query(db, SmsLocation, "sms_location").options(joinedload(SmsLocation.plant)).order_by(SmsLocation.sms_code).all()
    return [{"id":x.id,"plant_id":x.plant_id,"plant_code":x.plant.plant_code,"plant_name":x.plant.plant_name,
             "sms_code":x.sms_code,"sms_name":x.sms_name,"active":x.active} for x in rows]

@app.post("/api/v1/config/sms-locations")
def create_sms_location(data: SmsLocationCreate, db: Session=Depends(get_db)):
    if not db.get(Plant,data.plant_id): raise HTTPException(400,"Invalid plant")
    code=data.sms_code.strip().upper()
    row=db.query(SmsLocation).filter(SmsLocation.plant_id==data.plant_id,func.upper(SmsLocation.sms_code)==code).first()
    if row:
        marker=db.query(MasterResetArchive).filter_by(entity_type="sms_location",entity_id=row.id).first()
        if not marker: raise HTTPException(409,"SMS code already exists for this plant")
        db.delete(marker); row.sms_name=data.sms_name.strip(); row.active=data.active
    else:
        row=SmsLocation(plant_id=data.plant_id,sms_code=code,sms_name=data.sms_name.strip(),active=data.active); db.add(row)
    db.commit(); db.refresh(row); return row

@app.get("/api/v1/config/store-locations")
def store_locations(db: Session=Depends(get_db)):
    rows=current_master_query(db, StoreLocation, "store_location").options(joinedload(StoreLocation.sms).joinedload(SmsLocation.plant)).order_by(StoreLocation.store_code).all()
    return [{"id":x.id,"sms_id":x.sms_id,"sms_code":x.sms.sms_code,"sms_name":x.sms.sms_name,
             "plant_id":x.sms.plant_id,"plant_code":x.sms.plant.plant_code,"store_code":x.store_code,
             "store_name":x.store_name,"active":x.active} for x in rows]

@app.post("/api/v1/config/store-locations")
def create_store_location(data: StoreLocationCreate, db: Session=Depends(get_db)):
    if not db.get(SmsLocation,data.sms_id): raise HTTPException(400,"Invalid SMS location")
    code=data.store_code.strip().upper()
    row=db.query(StoreLocation).filter(StoreLocation.sms_id==data.sms_id,func.upper(StoreLocation.store_code)==code).first()
    if row:
        marker=db.query(MasterResetArchive).filter_by(entity_type="store_location",entity_id=row.id).first()
        if not marker: raise HTTPException(409,"Store code already exists for this SMS")
        db.delete(marker); row.store_name=data.store_name.strip(); row.active=data.active
    else:
        row=StoreLocation(sms_id=data.sms_id,store_code=code,store_name=data.store_name.strip(),active=data.active); db.add(row)
    db.commit(); db.refresh(row); return row

@app.get("/api/v1/config/attribute-groups")
def attribute_groups(db: Session=Depends(get_db)):
    return current_master_query(db, AttributeGroup, "attribute_group").order_by(AttributeGroup.group_name).all()

@app.post("/api/v1/config/attribute-groups")
def create_attribute_group(data: AttributeGroupCreate, db: Session=Depends(get_db)):
    code = data.group_code.strip().upper()
    group=restore_master(db, AttributeGroup, "attribute_group", AttributeGroup.group_code, code)
    if group:
        group.group_name=data.group_name.strip(); group.description=data.description; group.active=data.active
    else:
        group = AttributeGroup(**data.model_dump()); group.group_code = code; group.group_name = group.group_name.strip(); db.add(group)
    try: db.commit()
    except IntegrityError:
        db.rollback(); raise HTTPException(409,"Attribute group code already exists")
    db.refresh(group); return group

@app.get("/api/v1/config/materials")
def config_materials(db: Session=Depends(get_db)):
    return current_master_query(db, Material, "material").order_by(Material.material_code).all()

@app.post("/api/v1/config/materials")
def create_material(data: MaterialCreate, db: Session=Depends(get_db)):
    code=data.material_code.strip().upper()
    m=restore_master(db, Material, "material", Material.material_code, code)
    if m:
        for key,value in data.model_dump().items(): setattr(m,key,value)
    else:
        m=Material(**data.model_dump()); db.add(m)
    m.material_code=code; m.material_name=m.material_name.strip(); m.material_description=m.material_description.strip()
    try: db.commit()
    except IntegrityError:
        db.rollback(); raise HTTPException(409,"Material code already exists")
    db.refresh(m); return m

@app.get("/api/v1/config/suppliers")
def config_suppliers(db: Session=Depends(get_db)):
    return current_master_query(db, Supplier, "supplier").order_by(Supplier.supplier_code).all()

@app.post("/api/v1/config/suppliers")
def create_supplier(data: SupplierCreate, db: Session=Depends(get_db)):
    code=data.supplier_code.strip().upper()
    x=restore_master(db, Supplier, "supplier", Supplier.supplier_code, code)
    if x:
        x.supplier_name=data.supplier_name.strip(); x.active=data.active
    else:
        x=Supplier(**data.model_dump()); x.supplier_code=code; x.supplier_name=x.supplier_name.strip(); db.add(x)
    db.commit(); db.refresh(x); return x

@app.patch("/api/v1/config/suppliers/{supplier_id}/status")
def update_supplier_status(supplier_id: str, data: SupplierStatusUpdate, db: Session=Depends(get_db)):
    supplier = db.get(Supplier, supplier_id)
    if not supplier:
        raise HTTPException(404, "Supplier not found")
    supplier.active = data.active
    db.commit(); db.refresh(supplier)
    return supplier

@app.get("/api/v1/config/quality-attributes")
def quality_attributes(db: Session=Depends(get_db)):
    rows = current_master_query(db, QualityAttribute, "quality_attribute").options(joinedload(QualityAttribute.group)).order_by(QualityAttribute.attribute_code).all()
    return [{"id":x.id,"group_id":x.group_id,"group_code":x.group.group_code if x.group else None,
             "group_name":x.group.group_name if x.group else "Ungrouped","attribute_code":x.attribute_code,
             "attribute_name":x.attribute_name,"uom":x.uom,"data_type":x.data_type,
             "precision_scale":x.precision_scale,"test_method":x.test_method,
             "category_options":x.category_options.split("|") if x.category_options else [],"active":x.active} for x in rows]

@app.post("/api/v1/config/quality-attributes")
def create_quality_attribute(data: QualityAttributeCreate, db: Session=Depends(get_db)):
    if not db.get(AttributeGroup,data.group_id): raise HTTPException(400,"Invalid attribute group")
    payload=data.model_dump(exclude={"category_options"})
    code=data.attribute_code.strip().upper()
    x=restore_master(db, QualityAttribute, "quality_attribute", QualityAttribute.attribute_code, code)
    values={**payload,"category_options":"|".join(data.category_options) or None}
    if x:
        for key,value in values.items(): setattr(x,key,value)
    else:
        x=QualityAttribute(**values); db.add(x)
    x.attribute_code=code; x.attribute_name=x.attribute_name.strip(); db.commit(); db.refresh(x); return x

@app.get("/api/v1/config/specifications")
def specifications(db: Session=Depends(get_db)):
    rows=current_master_query(db, Specification, "specification").options(joinedload(Specification.material),joinedload(Specification.attributes).joinedload(SpecificationAttribute.attribute)).order_by(Specification.effective_from.desc()).all()
    now=datetime.utcnow()
    return [{"id":x.id,"material_id":x.material_id,"material_code":x.material.material_code,"material_name":x.material.material_name,"material_description":x.material.material_description,
             "version":x.version,"status":x.status,
             "effective_from":x.effective_from,"effective_to":x.effective_to,"created_at":x.created_at,"approved_at":x.approved_at,
             "is_current":x.status=="APPROVED" and resolve_spec(db,x.material_id,transaction_at=now) is not None and resolve_spec(db,x.material_id,transaction_at=now).id==x.id,
             "attributes":[{"id":a.id,"attribute_id":a.attribute_id,"code":a.attribute.attribute_code,"name":a.attribute.attribute_name,"data_type":a.attribute.data_type,"uom":a.attribute.uom,"mandatory":a.mandatory,"lsl":float(a.lsl) if a.lsl is not None else None,"aim_value":float(a.aim_value) if a.aim_value is not None else None,"usl":float(a.usl) if a.usl is not None else None,"target_value":a.target_value,"display_sequence":a.display_sequence} for a in sorted(x.attributes,key=lambda z:z.display_sequence)]} for x in rows]

@app.get("/api/v1/config/specifications/excel/template")
def specification_excel_template(material_id:Optional[str]=None,db:Session=Depends(get_db)):
    from .specification_excel import template
    return Response(template(db,material_id),media_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',headers={'Content-Disposition':'attachment; filename="FAIQMS-specification-template.xlsx"'})

@app.post("/api/v1/config/specifications/excel/preview")
async def specification_excel_preview(file:UploadFile=File(...),db:Session=Depends(get_db)):
    from .specification_excel import review,MAX_BYTES
    if not (file.filename or '').lower().endswith('.xlsx'):raise HTTPException(400,'Upload an .xlsx workbook')
    content=await file.read(MAX_BYTES+1)
    return review(content,db)[0]

@app.post("/api/v1/config/specifications/excel/commit")
async def specification_excel_commit(request:Request,file:UploadFile=File(...),fingerprint:str=Form(...),db:Session=Depends(get_db)):
    from .specification_excel import commit,MAX_BYTES
    if not (file.filename or '').lower().endswith('.xlsx'):raise HTTPException(400,'Upload an .xlsx workbook')
    content=await file.read(MAX_BYTES+1)
    return commit(content,fingerprint,db,request.state.user.username)

@app.post("/api/v1/config/specifications")
def create_specification(data: SpecificationCreate, db: Session=Depends(get_db)):
    if db.get_bind().dialect.name=='postgresql':db.execute(text('LOCK TABLE specifications IN SHARE ROW EXCLUSIVE MODE'))
    if not db.get(Material,data.material_id): raise HTTPException(400,"Invalid material")
    scope=current_master_query(db, Specification, "specification").filter(Specification.material_id==data.material_id)
    existing=scope.order_by(Specification.created_at).all()
    version=f"V{len(existing)+1}"
    now=datetime.utcnow()
    previous_current=existing[-1] if existing else None
    for previous in existing:
        if previous.status=="APPROVED": previous.status="APPROVED_HISTORY"
    sp=Specification(material_id=data.material_id,version=version,status="APPROVED",effective_from=now,effective_to=datetime(2099,12,31,23,59,59),created_at=now,approved_at=now)
    db.add(sp); db.flush()
    seen=set()
    for a in data.attributes:
        if a.attribute_id in seen: raise HTTPException(400,"Duplicate quality attribute in specification")
        seen.add(a.attribute_id)
        attribute = db.get(QualityAttribute,a.attribute_id)
        if not attribute: raise HTTPException(400,"Invalid quality attribute")
        if attribute.data_type == "NUMERIC" and a.aim_value is None:
            raise HTTPException(400,f"Aim value is required for numeric attribute {attribute.attribute_code}")
        db.add(SpecificationAttribute(specification_id=sp.id,**a.model_dump()))
    old_values={a.attribute_id:(a.mandatory,a.lsl,a.aim_value,a.usl,a.target_value) for a in previous_current.attributes} if previous_current else {}
    new_values={a.attribute_id:(a.mandatory,a.lsl,a.aim_value,a.usl,a.target_value) for a in sp.attributes}
    added=set(new_values)-set(old_values); removed=set(old_values)-set(new_values)
    modified={key for key in set(old_values)&set(new_values) if old_values[key]!=new_values[key]}
    summary={"added":len(added),"modified":len(modified),"removed":len(removed),"total_attributes":len(new_values)}
    db.add(SpecificationVersionLog(material_id=sp.material_id,
        previous_specification_id=previous_current.id if previous_current else None,new_specification_id=sp.id,
        previous_version=previous_current.version if previous_current else None,new_version=sp.version,
        change_summary=json.dumps(summary),changed_by="SYSTEM"))
    db.commit(); db.refresh(sp); return {"id":sp.id,"version":sp.version}

@app.get("/api/v1/config/specification-version-logs")
def specification_version_logs(db: Session=Depends(get_db)):
    rows=current_master_query(db, SpecificationVersionLog, "specification_version_log").options(joinedload(SpecificationVersionLog.material)).order_by(SpecificationVersionLog.changed_at.desc()).all()
    return [{"id":x.id,"material_code":x.material.material_code,"material_name":x.material.material_name,
        "previous_version":x.previous_version,
        "new_version":x.new_version,"change_summary":json.loads(x.change_summary),"changed_by":x.changed_by,"changed_at":x.changed_at} for x in rows]

@app.get("/api/v1/config/specifications/latest/{material_id}")
def latest_specification(material_id: str, db: Session=Depends(get_db)):
    if not db.get(Material,material_id): raise HTTPException(404,"Material not found")
    source=(current_master_query(db, Specification, "specification").options(joinedload(Specification.material),joinedload(Specification.attributes).joinedload(SpecificationAttribute.attribute))
            .filter(Specification.material_id==material_id,Specification.status.in_(["APPROVED","APPROVED_HISTORY"]))
            .order_by(Specification.approved_at.desc()).first())
    if not source: raise HTTPException(404,"No approved generic specification exists for this material")
    candidate=next_spec_version(source.version)
    existing={x.version.upper() for x in current_master_query(db, Specification, "specification").filter(Specification.material_id==material_id).all()}
    while candidate.upper() in existing: candidate=next_spec_version(candidate)
    return {"id":source.id,"material_code":source.material.material_code,"material_name":source.material.material_name,
            "version":source.version,"next_version":candidate,"effective_from":source.effective_from,"effective_to":source.effective_to,
            "attributes":[{"attribute_id":a.attribute_id,"group_id":a.attribute.group_id,"code":a.attribute.attribute_code,"name":a.attribute.attribute_name,"data_type":a.attribute.data_type,"uom":a.attribute.uom,
                           "lsl":float(a.lsl) if a.lsl is not None else None,"aim_value":float(a.aim_value) if a.aim_value is not None else None,
                           "usl":float(a.usl) if a.usl is not None else None,"target_value":a.target_value,"mandatory":a.mandatory}
                          for a in sorted(source.attributes,key=lambda x:x.display_sequence)]}

@app.post("/api/v1/config/specifications/{source_id}/new-version")
def create_new_specification_version(source_id: str, db: Session=Depends(get_db)):
    if db.get_bind().dialect.name=='postgresql':db.execute(text('LOCK TABLE specifications IN SHARE ROW EXCLUSIVE MODE'))
    source=(current_master_query(db, Specification, "specification").options(joinedload(Specification.attributes)).filter(Specification.id==source_id).first())
    if not source or source.status not in {"APPROVED","APPROVED_HISTORY"}: raise HTTPException(400,"An approved specification is required as the source")
    candidate=next_spec_version(source.version)
    existing={x.version.upper() for x in current_master_query(db, Specification, "specification").filter(Specification.material_id==source.material_id).all()}
    while candidate.upper() in existing: candidate=next_spec_version(candidate)
    draft=Specification(material_id=source.material_id,version=candidate,status="DRAFT",effective_from=source.effective_from,effective_to=source.effective_to)
    db.add(draft); db.flush()
    for item in source.attributes:
        db.add(SpecificationAttribute(specification_id=draft.id,attribute_id=item.attribute_id,mandatory=item.mandatory,
            lsl=item.lsl,aim_value=item.aim_value,usl=item.usl,target_value=item.target_value,display_sequence=item.display_sequence))
    db.commit(); db.refresh(draft)
    return {"id":draft.id,"version":draft.version,"status":draft.status}

@app.post("/api/v1/config/specifications/{specification_id}/approve")
def approve_specification(specification_id: str, db: Session=Depends(get_db)):
    specification=db.get(Specification,specification_id)
    if not specification: raise HTTPException(404,"Specification not found")
    if specification.status=="APPROVED": raise HTTPException(409,"Specification is already approved")
    if specification.status!="DRAFT": raise HTTPException(409,"Only DRAFT specifications can be approved")
    others=db.query(Specification).filter(Specification.id!=specification.id,Specification.material_id==specification.material_id,
        Specification.effective_from==specification.effective_from,Specification.effective_to==specification.effective_to,
        Specification.status=="APPROVED")
    for previous in others.all(): previous.status="APPROVED_HISTORY"
    specification.status="APPROVED"; specification.approved_at=datetime.utcnow(); db.commit(); db.refresh(specification)
    return {"id":specification.id,"version":specification.version,"status":specification.status,"approved_at":specification.approved_at}

@app.post("/api/v1/config/reset-masters")
def reset_masters(db: Session=Depends(get_db)):
    """Archive current masters without deleting transaction dependencies."""
    entities = [
        ("store_location", StoreLocation), ("sms_location", SmsLocation), ("plant", Plant),
        ("specification_version_log", SpecificationVersionLog), ("specification", Specification),
        ("quality_attribute", QualityAttribute), ("attribute_group", AttributeGroup),
        ("supplier", Supplier), ("material", Material),
    ]
    reset_at = datetime.utcnow()
    counts = {}
    for entity_type, model in entities:
        rows = current_master_query(db, model, entity_type).all()
        counts[entity_type] = len(rows)
        db.add_all([MasterResetArchive(entity_type=entity_type, entity_id=row.id, reset_at=reset_at) for row in rows])
    db.commit()
    return {"message": "Master data reset completed. Transaction data was preserved.", "reset_at": reset_at, "archived": counts}

@app.post("/api/v1/config/reset-app")
def reset_app(db: Session=Depends(get_db)):
    counts = clear_all_data(db)
    return {"message": "Application reset completed. All master and transaction data was removed.", "deleted": counts}

@app.get("/api/v1/config/demo-status")
def demo_status(db: Session=Depends(get_db)):
    from .models import DemoDataLoad
    row = db.query(DemoDataLoad).order_by(DemoDataLoad.loaded_at.desc()).first()
    url = db.get_bind().url
    return {"last_loaded_at": row.loaded_at.isoformat()+"Z" if row else None,
            "loaded_database": {"database": row.database_name, "host": row.database_host, "port": row.database_port} if row else None,
            "active_database": {"database": url.database, "host": url.host, "port": url.port}}


@app.post("/api/v1/config/load-demo-masters")
def load_demo_masters(db: Session=Depends(get_db)):
    try:
        summary = load_demo_master_data(db)
    except (DemoMasterConflict, IntegrityError) as exc:
        raise HTTPException(409, str(exc) if isinstance(exc, DemoMasterConflict) else "Demo master data conflicts with existing or concurrent data. No data was changed.") from exc
    return {"message": "Demo master data is ready. Existing transactions were preserved.", **summary}


@app.post("/api/v1/config/load-demo")
def load_demo(db: Session=Depends(get_db)):
    summary = load_demo_data(db, sample_count=50_100)
    return {"message": "Demo data loaded successfully.", **summary}


@app.post("/api/v1/config/load-demo-complete")
def load_demo_complete(db: Session=Depends(get_db)):
    """Replace operational data with a complete, smaller demonstration dataset."""
    summary = load_demo_data(db, sample_count=1_000)
    return {"message": "Complete ferroalloy demo dataset loaded successfully.", **summary}


def receipt_overview_conditions():
    return {
        'pending_sampling':Receipt.inspection_status.in_(['PENDING_SAMPLING','SAMPLING_IN_PROGRESS']),
        'lab_pending':Receipt.inspection_status.in_(['SAMPLE_SENT_TO_LAB','LAB_IN_PROGRESS','RESULTS_AVAILABLE']),
        'under_review':Receipt.inspection_status=='UNDER_REVIEW',
        'on_hold':Receipt.inspection_status=='ON_HOLD',
        'released':Receipt.release_state=='RELEASED',
        'rejected':Receipt.release_state=='REJECTED',
    }


@app.get("/api/v1/receipts", response_model=list[ReceiptOut])
def receipts(limit: int = Query(500, ge=1, le=5000), release_state: Optional[str] = None, search: Optional[str] = None, overview: Optional[str] = None, db: Session=Depends(get_db)):
    query = db.query(Receipt).options(joinedload(Receipt.material), joinedload(Receipt.supplier), joinedload(Receipt.specification), joinedload(Receipt.samples))
    if overview and overview!='total':
        condition=receipt_overview_conditions().get(overview)
        if condition is None: raise HTTPException(400,'Unknown overview filter')
        query=query.filter(condition)
    if release_state:
        query = query.filter(Receipt.release_state == release_state.strip().upper())
    if search and search.strip():
        term=f"%{search.strip()}%"
        query=query.join(Material,Material.id==Receipt.material_id).join(Supplier,Supplier.id==Receipt.supplier_id).filter(or_(
            Receipt.receipt_no.ilike(term),Material.material_code.ilike(term),Material.material_name.ilike(term),
            Supplier.supplier_name.ilike(term),Receipt.supplier_batch_no.ilike(term),Receipt.inspection_status.ilike(term),
            Receipt.release_state.ilike(term),Receipt.material_identity.ilike(term),
            Receipt.samples.any(Sample.sample_no.ilike(term))))
    return query.order_by(Receipt.receipt_datetime.desc()).limit(limit).all()

@app.get("/api/v1/reports/material-quality-register")
def material_quality_register(material_id:Optional[str]=None,supplier_id:Optional[str]=None,status:Optional[str]=None,date_from:Optional[str]=None,date_to:Optional[str]=None,search:Optional[str]=None,limit:int=Query(1000,ge=1,le=5000),store_ids:Optional[str]=None,sample_filter:str='all',db: Session=Depends(get_db), date_basis: DateBasis="mr"):
    query=db.query(Receipt).options(joinedload(Receipt.material),joinedload(Receipt.supplier),joinedload(Receipt.specification),joinedload(Receipt.plant),joinedload(Receipt.sms),joinedload(Receipt.store),joinedload(Receipt.samples).joinedload(Sample.results).joinedload(TestResult.specification_attribute).joinedload(SpecificationAttribute.attribute))
    query=query.filter(*receipt_scope(store_ids,sample_filter))
    matching_samples=None if sample_filter=='all' else set(db.execute(selected_samples(sample_filter)).scalars())
    if material_id: query=query.filter(Receipt.material_id==material_id)
    if supplier_id: query=query.filter(Receipt.supplier_id==supplier_id)
    if status: query=query.filter(Receipt.inspection_status==status)
    query=query.filter(*date_scope(date_from,date_to,date_basis))
    if date_basis=='sample' and (date_from or date_to):
        matching_samples=set(db.execute(selected_samples(sample_filter).where(
            *within(Sample.sample_datetime,date_from,date_to,date_basis))).scalars())
        query=query.filter(Receipt.id.in_(db.query(Sample.receipt_id).filter(Sample.id.in_(matching_samples))))
    if search:
        term=f"%{search.strip()}%"
        query=query.filter(or_(Receipt.receipt_no.ilike(term),Receipt.supplier_batch_no.ilike(term),Receipt.internal_batch_no.ilike(term),Receipt.po_no.ilike(term),Receipt.grn_no.ilike(term)))
    rows=query.order_by(Receipt.receipt_datetime.desc()).limit(limit).all()
    result=[]
    for x in rows:
        exceptions=[]
        for sample in x.samples:
            if matching_samples is not None and sample.id not in matching_samples:continue
            for test in sample.results:
                if test.evaluation_status != "FAIL": continue
                specification_attribute=test.specification_attribute; attribute=specification_attribute.attribute
                observed=float(test.numeric_result) if test.numeric_result is not None else test.text_result
                exceptions.append({"attribute_code":attribute.attribute_code,"attribute_name":attribute.attribute_name,
                    "observed_value":observed,"uom":attribute.uom,"aim_value":float(specification_attribute.aim_value) if specification_attribute.aim_value is not None else specification_attribute.target_value,
                    "lsl":float(specification_attribute.lsl) if specification_attribute.lsl is not None else None,
                    "usl":float(specification_attribute.usl) if specification_attribute.usl is not None else None,
                    "sample_no":sample.sample_no})
        result.append({"id":x.id,"receipt_no":x.receipt_no,"receipt_datetime":x.receipt_datetime,
        "material_id":x.material_id,"material_code":x.material.material_code,"material_name":x.material.material_name,
        "supplier_id":x.supplier_id,"supplier_code":x.supplier.supplier_code,"supplier_name":x.supplier.supplier_name,
        "supplier_batch_no":x.supplier_batch_no,"internal_batch_no":x.internal_batch_no,"po_no":x.po_no,"grn_no":x.grn_no,
        "plant":x.plant.plant_name if x.plant else x.plant_code,"sms":x.sms.sms_name if x.sms else x.sms_code,
        "store":x.store.store_name if x.store else x.store_code,"specification_version":x.specification.version,
        "quantity":float(x.quantity),"uom":x.uom,"inspection_status":x.inspection_status,"release_state":x.release_state,
        "material_identity":x.material_identity,"resample_sequence":x.resample_sequence,"resample_of_id":x.resample_of_id,"has_sample":bool(x.samples),"can_resample":bool(x.can_resample),
        "exceptions":exceptions})
    return result

@app.get("/api/v1/reports/supplier-performance")
def supplier_performance_report(material_id:Optional[str]=None,supplier_id:Optional[str]=None,date_from:Optional[str]=None,date_to:Optional[str]=None,store_ids:Optional[str]=None,sample_filter:str='all',db:Session=Depends(get_db), date_basis: DateBasis="mr"):
    filters=receipt_scope(store_ids,sample_filter)
    if material_id: filters.append(Receipt.material_id==material_id)
    if supplier_id: filters.append(Receipt.supplier_id==supplier_id)
    filters.extend(date_scope(date_from,date_to,date_basis))
    status_rows=(db.query(Receipt.supplier_id,Supplier.supplier_code,Supplier.supplier_name,
        Receipt.material_id,Material.material_code,Material.material_name,Receipt.inspection_status,func.count(Receipt.id))
        .join(Supplier,Receipt.supplier_id==Supplier.id).join(Material,Receipt.material_id==Material.id)
        .filter(*filters).group_by(Receipt.supplier_id,Supplier.supplier_code,Supplier.supplier_name,
        Receipt.material_id,Material.material_code,Material.material_name,Receipt.inspection_status).all())
    categories=("ACCEPTED","ACCEPTED_WITH_DEVIATION","REJECTED","OTHER")
    def category(status): return status if status in categories[:-1] else "OTHER"
    summary={key:0 for key in categories}; suppliers_grouped={}; materials_grouped={}
    for supplier_key,supplier_code,supplier_name,material_key,material_code,material_name,status,count in status_rows:
        bucket=category(status); summary[bucket]+=count
        supplier_row=suppliers_grouped.setdefault(supplier_key,{"id":supplier_key,"code":supplier_code,"name":supplier_name,**{key:0 for key in categories}})
        material_row=materials_grouped.setdefault(material_key,{"id":material_key,"code":material_code,"name":material_name,**{key:0 for key in categories}})
        supplier_row[bucket]+=count; material_row[bucket]+=count
    for row in [*suppliers_grouped.values(),*materials_grouped.values()]: row["total"]=sum(row[key] for key in categories)
    summary["total"]=sum(summary[key] for key in categories)
    if date_basis=="sample": filters.extend(within(Sample.sample_datetime,date_from,date_to,date_basis))
    attribute_rows=(db.query(QualityAttribute.id,QualityAttribute.attribute_code,QualityAttribute.attribute_name,
        Receipt.inspection_status,func.count(func.distinct(Receipt.id)),func.count(TestResult.id))
        .join(SpecificationAttribute,SpecificationAttribute.attribute_id==QualityAttribute.id)
        .join(TestResult,TestResult.specification_attribute_id==SpecificationAttribute.id)
        .join(Sample,Sample.id==TestResult.sample_id).join(Receipt,Receipt.id==Sample.receipt_id)
        .filter(*filters,Sample.id.in_(selected_samples(sample_filter)),TestResult.evaluation_status=="FAIL",Receipt.inspection_status.in_(["REJECTED","ACCEPTED_WITH_DEVIATION"]))
        .group_by(QualityAttribute.id,QualityAttribute.attribute_code,QualityAttribute.attribute_name,Receipt.inspection_status).all())
    contributors=[{"attribute_id":attribute_id,"attribute_code":code,"attribute_name":name,"quality_state":status,
        "receipt_count":receipt_count,"failed_result_count":failed_count}
        for attribute_id,code,name,status,receipt_count,failed_count in attribute_rows]
    contributors.sort(key=lambda row:(-row["receipt_count"],row["attribute_code"],row["quality_state"]))
    return {"summary":summary,"by_supplier":sorted(suppliers_grouped.values(),key=lambda row:(-row["total"],row["code"])),
        "by_material":sorted(materials_grouped.values(),key=lambda row:(-row["total"],row["code"])),"attribute_contributors":contributors}

@app.get("/api/v1/reports/supplier-performance/sampling-matrix")
def supplier_sampling_matrix(material_id:Optional[str]=None,supplier_id:Optional[str]=None,date_from:Optional[str]=None,date_to:Optional[str]=None,store_ids:Optional[str]=None,sample_filter:str='all',db:Session=Depends(get_db), date_basis: DateBasis="mr"):
    """Compare receipt-level decisions for sequence 0 and the highest sequence.

    Dates filter the initial receipt cohort. Latest is global by sequence, not
    transaction date. Every material identity contributes exactly once.
    """
    initial=aliased(Receipt)
    latest=aliased(Receipt)
    filters=[initial.resample_sequence==0,*receipt_scope(store_ids,'all',initial)]
    if material_id: filters.append(initial.material_id==material_id)
    if supplier_id: filters.append(initial.supplier_id==supplier_id)
    filters.extend(date_scope(date_from,date_to,date_basis,initial,lifecycle=True))
    cohort=(db.query(initial.material_identity.label("identity"),initial.supplier_id.label("supplier_id"),
        initial.material_id.label("material_id"),initial.inspection_status.label("initial_status"))
        .filter(*filters).cte("sampling_cohort"))
    latest_seq=(db.query(Receipt.material_identity.label("identity"),func.max(Receipt.resample_sequence).label("sequence"))
        .join(cohort,cohort.c.identity==Receipt.material_identity)
        .group_by(Receipt.material_identity).cte("latest_sampling_sequence"))
    rows=(db.query(cohort.c.supplier_id,Supplier.supplier_code,Supplier.supplier_name,
        cohort.c.material_id,Material.material_code,Material.material_name,cohort.c.initial_status,
        latest.inspection_status,func.count(),func.sum(case((latest.resample_sequence>0,1),else_=0)))
        .select_from(cohort).join(latest_seq,latest_seq.c.identity==cohort.c.identity)
        .join(latest,and_(latest.material_identity==latest_seq.c.identity,latest.resample_sequence==latest_seq.c.sequence))
        .filter(*receipt_scope(None,sample_filter,latest))
        .join(Supplier,Supplier.id==cohort.c.supplier_id).join(Material,Material.id==cohort.c.material_id)
        .group_by(cohort.c.supplier_id,Supplier.supplier_code,Supplier.supplier_name,cohort.c.material_id,
            Material.material_code,Material.material_name,cohort.c.initial_status,latest.inspection_status).all())
    states=("ACCEPTED","ACCEPTED_WITH_DEVIATION","REJECTED","OTHER")
    def bucket(status): return status if status in states[:3] else "OTHER"
    def group(key,code,name):
        return {"id":key,"code":code,"name":name,"total":0,"resampled":0,
                "counts":{i:{j:0 for j in states} for i in states}}
    def add(g,i,j,count,resampled):
        g["counts"][bucket(i)][bucket(j)]+=count
        g["total"]+=count;g["resampled"]+=resampled
    suppliers={}
    for sid,sc,sn,mid,mc,mn,i,j,count,resampled in rows:
        if sid not in suppliers: suppliers[sid]={**group(sid,sc,sn),"materials":{}}
        supplier=suppliers[sid]
        if mid not in supplier["materials"]: supplier["materials"][mid]=group(mid,mc,mn)
        add(supplier,i,j,count,resampled);add(supplier["materials"][mid],i,j,count,resampled)
    def percentages(g):
        total=g["total"]
        g["percentages"]={i:{j:100*g["counts"][i][j]/total if total else None for j in states} for i in states}
        return g
    for supplier in suppliers.values():
        supplier["materials"]=[percentages(g) for g in sorted(supplier["materials"].values(),key=lambda g:g["code"])]
        percentages(supplier)
    return {"states":states,"suppliers":sorted(suppliers.values(),key=lambda g:g["code"]),
            "date_basis":{"mr":"INITIAL_RECEIPT","sample":"SAMPLE_CREATION","event":"WORKFLOW_EVENT"}[date_basis],"latest_basis":"HIGHEST_SEQUENCE_ALL_DATES"}

@app.get("/api/v1/reports/supplier-performance/attribute-trend")
def supplier_performance_attribute_trend(attribute_id:str,material_id:Optional[str]=None,supplier_id:Optional[str]=None,date_from:Optional[str]=None,date_to:Optional[str]=None,limit:int=Query(5000,ge=1,le=10000),store_ids:Optional[str]=None,sample_filter:str='all',db:Session=Depends(get_db), date_basis: DateBasis="mr"):
    limit_value=limit if isinstance(limit,int) else 5000
    filters=[SpecificationAttribute.attribute_id==attribute_id,TestResult.numeric_result.isnot(None),*receipt_scope(store_ids,sample_filter)]
    if material_id: filters.append(Receipt.material_id==material_id)
    if supplier_id: filters.append(Receipt.supplier_id==supplier_id)
    filters.extend(date_scope(date_from,date_to,date_basis))
    if date_basis=='sample': filters.extend(within(Sample.sample_datetime,date_from,date_to,date_basis))
    rows=(db.query(TestResult,Receipt).join(Sample,Sample.id==TestResult.sample_id)
        .join(Receipt,Receipt.id==Sample.receipt_id)
        .join(SpecificationAttribute,SpecificationAttribute.id==TestResult.specification_attribute_id)
        .options(joinedload(TestResult.sample),joinedload(TestResult.specification_attribute).joinedload(SpecificationAttribute.attribute),
            joinedload(Receipt.supplier),joinedload(Receipt.material),joinedload(Receipt.specification))
        .filter(*filters,Sample.id.in_(selected_samples(sample_filter))).order_by(func.coalesce(TestResult.entered_at,Receipt.receipt_datetime).desc()).limit(limit_value).all())
    rows.reverse()
    if not rows: return {"attribute_id":attribute_id,"code":"","name":"","uom":None,"points":[],"stats":{"count":0,"mean":None,"sigma":None,"lcl":None,"ucl":None,"cpk":None}}
    attribute=rows[0][0].specification_attribute.attribute; points=[]
    for result,receipt in rows:
        spec_attribute=result.specification_attribute
        points.append({"receipt_id":receipt.id,"receipt_no":receipt.receipt_no,"reference_id":receipt.receipt_no,
            "supplier_code":receipt.supplier.supplier_code,"supplier_name":receipt.supplier.supplier_name,
            "supplier_batch_no":receipt.supplier_batch_no,"internal_batch_no":receipt.internal_batch_no,
            "po_no":receipt.po_no,"grn_no":receipt.grn_no,"vehicle_no":receipt.vehicle_no,"material_identity":receipt.material_identity,"resample_sequence":receipt.resample_sequence,
            "material_code":receipt.material.material_code,"material_name":receipt.material.material_name,
            "specification_version":receipt.specification.version,"sample_no":result.sample.sample_no,
            "date":result.entered_at or receipt.receipt_datetime,"value":float(result.numeric_result),
            "lsl":float(spec_attribute.lsl) if spec_attribute.lsl is not None else None,
            "aim":float(spec_attribute.aim_value) if spec_attribute.aim_value is not None else None,
            "usl":float(spec_attribute.usl) if spec_attribute.usl is not None else None,
            "status":result.evaluation_status,"source_count":1})
    values=[point["value"] for point in points]; center=mean(values); sigma=pstdev(values) if len(values)>1 else 0
    latest=points[-1]; distances=[]
    if sigma:
        if latest["usl"] is not None: distances.append((latest["usl"]-center)/(3*sigma))
        if latest["lsl"] is not None: distances.append((center-latest["lsl"])/(3*sigma))
    return {"attribute_id":attribute.id,"code":attribute.attribute_code,"name":attribute.attribute_name,"uom":attribute.uom,
        "points":points,"truncated":len(points)==limit_value,"stats":{"count":len(values),"mean":center,"sigma":sigma,
        "lcl":center-3*sigma,"ucl":center+3*sigma,"cpk":min(distances) if distances else None}}

from .analysis_report import ANALYSIS_REFERENCE_FIELDS, router as analysis_router
app.include_router(analysis_router)

@app.get("/api/v1/analysis/batches")
def batch_analysis(
    reference_fields: str = "supplier_batch_no",
    consolidation: str = "ALL",
    store_ids: Optional[str] = None,
    supplier_id: Optional[str] = None,
    material_id: Optional[str] = None,
    search: Optional[str] = None,
    selected_reference: Optional[str] = None,
    target_receipt_id: Optional[str] = None,
    baseline: Optional[Literal["final","saved"]] = None,
    include_series: bool = True,
    receipt_limit: int = 1000,
    db: Session = Depends(get_db),
):
    from .batch_history import history, reference
    fields = [field.strip() for field in reference_fields.split(",") if field.strip()]
    if not fields or any(field not in ANALYSIS_REFERENCE_FIELDS for field in fields):
        raise HTTPException(400, "Select at least one valid reference field")
    policy = consolidation.strip().upper()
    if policy not in {"ALL", "LATEST", "MEAN"}:
        raise HTTPException(400, "Consolidation must be ALL, LATEST, or MEAN")

    query = db.query(Receipt).options(joinedload(Receipt.material), joinedload(Receipt.supplier), joinedload(Receipt.specification), joinedload(Receipt.samples))
    query = query.filter(*receipt_scope(store_ids))
    if supplier_id: query = query.filter(Receipt.supplier_id == supplier_id)
    if material_id: query = query.filter(Receipt.material_id == material_id)
    if target_receipt_id:
        query = query.filter(Receipt.id == target_receipt_id)
    if search:
        term = f"%{search.strip()}%"
        query = query.filter(or_(
            Receipt.receipt_no.ilike(term), Receipt.supplier_batch_no.ilike(term),
            Receipt.internal_batch_no.ilike(term), Receipt.po_no.ilike(term),
            Receipt.grn_no.ilike(term), Receipt.vehicle_no.ilike(term), Receipt.material_identity.ilike(term),
        ))
    receipt_limit = max(1, min(receipt_limit, 5000))
    total_receipts = query.count()
    receipts = query.order_by(Receipt.receipt_datetime.desc()).limit(receipt_limit).all()
    receipts.reverse()

    grouped_receipts = defaultdict(list)
    receipt_reference = {}
    for receipt in receipts:
        reference_id = reference(receipt, fields)
        grouped_receipts[reference_id].append(receipt)
        receipt_reference[receipt.id] = reference_id

    comparison = None
    batch_groups = grouped_receipts
    if selected_reference is not None:
        selected_receipts = grouped_receipts.get(selected_reference, [])
        batch_groups = defaultdict(list, {selected_reference: selected_receipts}) if selected_receipts else defaultdict(list)
        if selected_receipts:
            target = max(selected_receipts, key=lambda receipt: receipt.receipt_datetime)
            if baseline and include_series:
                comparison = history(db,target,fields,policy,baseline)
                receipts = selected_receipts
            else:
                receipts = [receipt for receipt in receipts if receipt.supplier_id == target.supplier_id and receipt.material_id == target.material_id]
        else:
            receipts = []

    receipt_ids = [receipt.id for receipt in receipts]
    results = []
    numeric_attributes_by_reference = defaultdict(set)
    if receipt_ids:
        numeric_attribute_rows = (db.query(Sample.receipt_id, SpecificationAttribute.attribute_id)
            .join(TestResult, TestResult.sample_id == Sample.id)
            .join(SpecificationAttribute, TestResult.specification_attribute_id == SpecificationAttribute.id)
            .filter(Sample.receipt_id.in_(receipt_ids), TestResult.numeric_result.isnot(None))
            .distinct().all())
        for receipt_id, attribute_id in numeric_attribute_rows:
            numeric_attributes_by_reference[receipt_reference[receipt_id]].add(attribute_id)
    if include_series and receipt_ids and comparison is None:
        results = (db.query(TestResult)
            .options(joinedload(TestResult.specification_attribute).joinedload(SpecificationAttribute.attribute), joinedload(TestResult.sample))
            .join(Sample, TestResult.sample_id == Sample.id)
            .filter(Sample.receipt_id.in_(receipt_ids), TestResult.numeric_result.isnot(None))
            .all())

    observations = defaultdict(lambda: defaultdict(list))
    attribute_meta = {}
    receipt_by_id = {receipt.id: receipt for receipt in receipts}
    for result in results:
        receipt = receipt_by_id[result.sample.receipt_id]
        reference_id = receipt_reference[receipt.id]
        spec_attribute = result.specification_attribute
        attribute = spec_attribute.attribute
        attribute_meta[attribute.id] = {
            "attribute_id": attribute.id, "code": attribute.attribute_code,
            "name": attribute.attribute_name, "uom": attribute.uom,
        }
        observations[reference_id][attribute.id].append({
            "receipt_id": receipt.id, "receipt_no": receipt.receipt_no,
            "supplier_code": receipt.supplier.supplier_code,
            "supplier_name": receipt.supplier.supplier_name,
            "supplier_batch_no": receipt.supplier_batch_no,
            "internal_batch_no": receipt.internal_batch_no,
            "po_no": receipt.po_no, "grn_no": receipt.grn_no,
            "vehicle_no": receipt.vehicle_no,"material_identity":receipt.material_identity,"resample_sequence":receipt.resample_sequence,
            "material_code": receipt.material.material_code,
            "material_name": receipt.material.material_name,
            "specification_version": receipt.specification.version,
            "sample_no": result.sample.sample_no, "date": result.entered_at or receipt.receipt_datetime,
            "value": float(result.numeric_result),
            "lsl": float(spec_attribute.lsl) if spec_attribute.lsl is not None else None,
            "aim": float(spec_attribute.aim_value) if spec_attribute.aim_value is not None else None,
            "usl": float(spec_attribute.usl) if spec_attribute.usl is not None else None,
            "status": result.evaluation_status,
        })

    series = {attribute_id: {**meta, "points": []} for attribute_id, meta in attribute_meta.items()}
    for reference_id, attributes in observations.items():
        for attribute_id, points in attributes.items():
            points.sort(key=lambda point: point["date"])
            if policy == "LATEST":
                selected = [{**points[-1], "source_count": len(points)}]
            elif policy == "MEAN":
                latest = points[-1]
                selected = [{**latest, "value": mean(point["value"] for point in points), "receipt_no": f"Mean of {len(points)}", "sample_no": "—", "source_count": len(points)}]
            else:
                selected = [{**point, "source_count": 1} for point in points]
            for point in selected:
                series[attribute_id]["points"].append({**point, "reference_id": reference_id})

    for item in series.values():
        item["points"].sort(key=lambda point: point["date"])
        values = [point["value"] for point in item["points"]]
        center = mean(values) if values else None
        sigma = pstdev(values) if len(values) > 1 else 0
        latest_point = item["points"][-1] if item["points"] else {}
        lsl, usl = latest_point.get("lsl"), latest_point.get("usl")
        capability = None
        if sigma and center is not None:
            distances = []
            if usl is not None: distances.append((usl - center) / (3 * sigma))
            if lsl is not None: distances.append((center - lsl) / (3 * sigma))
            if distances: capability = min(distances)
        item["stats"] = {
            "count": len(values), "mean": center, "sigma": sigma,
            "minimum": min(values) if values else None, "maximum": max(values) if values else None,
            "lcl": center - 3 * sigma if center is not None else None,
            "ucl": center + 3 * sigma if center is not None else None,
            "cpk": capability,
        }

    batches = []
    for reference_id, group in batch_groups.items():
        latest = max(group, key=lambda receipt: receipt.receipt_datetime)
        batches.append({
            "reference_id": reference_id, "receipt_count": len(group),
            "latest_receipt_id": latest.id, "latest_receipt_no": latest.receipt_no,
            "receipt_datetime": latest.receipt_datetime,
            "supplier_id": latest.supplier_id, "supplier_code": latest.supplier.supplier_code,
            "supplier_name": latest.supplier.supplier_name,
            "material_id": latest.material_id, "material_code": latest.material.material_code,
            "material_name": latest.material.material_name,
            "supplier_batch_no": latest.supplier_batch_no, "internal_batch_no": latest.internal_batch_no,
            "po_no": latest.po_no, "grn_no": latest.grn_no, "vehicle_no": latest.vehicle_no,
            "status": latest.inspection_status, "specification_version": latest.specification.version,
            "material_identity":latest.material_identity,"resample_sequence":latest.resample_sequence,"has_sample":bool(latest.samples),"can_resample":bool(latest.can_resample),
            "numeric_attributes": len(numeric_attributes_by_reference.get(reference_id, set())),
        })
    batches.sort(key=lambda item: item["receipt_datetime"], reverse=True)
    return {
        "reference_fields": fields, "consolidation": policy,
        "batches": batches, "series": comparison if comparison is not None else list(series.values()),
        "total_receipts": total_receipts, "loaded_receipts": min(total_receipts, receipt_limit),
        "truncated": total_receipts > receipt_limit,
    }

def identity_matches(db, key):
    return db.query(Receipt).options(joinedload(Receipt.samples)).filter(Receipt.material_identity==key).order_by(Receipt.resample_sequence.desc()).all()

def batch_in_use(db, number):
    table = Receipt.__table__
    return db.scalar(select(table.c.id).where(
        func.upper(func.trim(table.c.internal_batch_no)) == number.strip().upper()
    ).limit(1)) is not None


@app.get("/api/v1/receipts/internal-batch-suggestion")
def suggest_internal_batch(db: Session = Depends(get_db)):
    for _ in range(10):
        number = "IB-" + secrets.token_hex(6).upper()
        if not batch_in_use(db, number):
            return {"internal_batch_no": number}
    raise HTTPException(503, "Could not suggest an internal batch number")


@app.post("/api/v1/receipts/identity-check")
def receipt_identity_check(data: dict, db: Session=Depends(get_db)):
    if any(not str(data.get(k) or '').strip() for k in IDENTITY_FIELDS if k not in ('grn_no','vehicle_no')):
        raise HTTPException(400,"Complete the receipt identity fields first")
    key=identity(data); matches=identity_matches(db,key)
    latest=matches[0] if matches else None
    eligible=bool(latest and latest.can_resample)
    return {"material_identity":key,"existing":bool(matches),"sampled":any(r.has_sample for r in matches),"source_id":latest.id if eligible else None,"source_receipt":latest.receipt_no if eligible else None,"can_resample":eligible,"latest_id":latest.id if latest else None,"next_sequence":latest.resample_sequence+1 if latest else 0}

@app.get("/api/v1/receipts/{rid}/elements/{attribute_spec_id}")
def receipt_element_insight(rid:str,attribute_spec_id:str,scope:str='historical',days:int=Query(365,ge=1,le=3650),limit:int=Query(500,ge=1,le=1000),population:str='all',sample_selection:str='all',db:Session=Depends(get_db),date_basis:DateBasis='mr'):
    from .element_insight import element_insight
    return element_insight(rid,attribute_spec_id,scope,days,limit,db,population,sample_selection,date_basis)

@app.get("/api/v1/receipts/{rid}/resample-form")
def resample_form(rid: str, db: Session=Depends(get_db)):
    r=db.get(Receipt,rid)
    if not r: raise HTTPException(404,"Receipt not found")
    matches=identity_matches(db,r.material_identity)
    if not matches or matches[0].id != rid:
        raise HTTPException(409,"Only the latest sampling sequence can be resampled. Open the latest receipt.")
    if not r.can_resample: raise HTTPException(409,"Resampling requires an initial sample, a completed latest-receipt disposition, enabled resampling in Workflow Configuration, and no final sample flag.")
    return {**{k:getattr(r,k) for k in IDENTITY_FIELDS},"quantity":float(r.quantity),"uom":r.uom,"resample_of_id":r.id,"source_receipt_no":r.receipt_no}

@app.post("/api/v1/receipts", response_model=ReceiptOut)
def create_receipt(data: ReceiptCreate, db: Session=Depends(get_db), request: Request = None):
    plant=db.get(Plant,data.plant_id); sms=db.get(SmsLocation,data.sms_id); store=db.get(StoreLocation,data.store_id)
    if not plant or not plant.active: raise HTTPException(400,"Invalid or inactive plant")
    if not sms or not sms.active or sms.plant_id!=plant.id: raise HTTPException(400,"SMS location does not belong to the selected plant")
    if not store or not store.active or store.sms_id!=sms.id: raise HTTPException(400,"Store location does not belong to the selected SMS")
    # Serialize receipt identity/sequence and receipt-number allocation across workers.
    if db.get_bind().dialect.name == 'postgresql':
        db.execute(text('LOCK TABLE receipts IN SHARE ROW EXCLUSIVE MODE'))
    # Another receipt may have used the suggestion since the form opened.
    if data.auto_internal_batch and not data.resample_of_id and batch_in_use(db, data.internal_batch_no):
        data = data.model_copy(update=suggest_internal_batch(db))
    key=identity(data.model_dump()); matches=identity_matches(db,key)
    if any(sample.is_final for receipt in matches for sample in receipt.samples):
        raise HTTPException(409,"A final sample has been designated. No further resampling is allowed for this material identity.")
    source=None
    if data.resample_of_id:
        source=db.get(Receipt,data.resample_of_id)
        if not source or source.material_identity!=key or not source.has_sample:
            raise HTTPException(409,"Resampling requires a matching receipt with an existing sample")
        if not source.can_resample:
            raise HTTPException(409,"Resampling requires an initial sample, a completed quality disposition on the latest receipt and no final sample flag")
        # Revalidate inside the existing PostgreSQL allocation lock: old forms
        # and concurrent requests must not create branches from earlier sequences.
        if not matches or matches[0].id != source.id:
            raise HTTPException(409,"Only the latest sampling sequence can be resampled. Open the latest receipt.")
    elif matches:
        raise HTTPException(409,"Matching material ID already exists. Open the existing receipt or confirm Resampling.")
    transaction_at=data.receipt_datetime or datetime.utcnow()
    spec=source.specification if source else resolve_spec(db,data.material_id,data.supplier_id,transaction_at)
    if not spec: raise HTTPException(400,f"No quality specification version existed on {transaction_at:%Y-%m-%d %H:%M} for this material.")
    payload=data.model_dump(exclude={"receipt_datetime","resample_of_id","auto_internal_batch"})
    r=Receipt(receipt_no=next_no(db,Receipt,"FA-RCV"), specification_id=spec.id, receipt_datetime=transaction_at,
              plant_code=plant.plant_code,sms_code=sms.sms_code,store_code=store.store_code,material_identity=key,resample_sequence=matches[0].resample_sequence+1 if matches else 0,resample_of_id=source.id if source else None,**payload)
    db.add(r); db.flush()
    log_workflow(db,r.id,1,receipt_changes(r),request)
    db.commit(); db.refresh(r)
    return db.query(Receipt).options(joinedload(Receipt.material),joinedload(Receipt.supplier)).get(r.id)

@app.get("/api/v1/receipts/{rid}")
def receipt_detail(rid: str, db: Session=Depends(get_db)):
    r=db.query(Receipt).options(joinedload(Receipt.material),joinedload(Receipt.supplier),joinedload(Receipt.specification).joinedload(Specification.attributes).joinedload(SpecificationAttribute.attribute),joinedload(Receipt.samples)).filter(Receipt.id==rid).first()
    if not r: raise HTTPException(404,"Receipt not found")
    from .workflow_log import material_audit
    approved_results=(db.query(TestResult).join(Sample,TestResult.sample_id==Sample.id)
        .filter(Sample.receipt_id==rid,TestResult.result_status=="APPROVED").all())
    chain=db.query(Receipt).options(joinedload(Receipt.samples)).filter(Receipt.material_identity==r.material_identity).order_by(Receipt.resample_sequence,Receipt.receipt_datetime,Receipt.id).all() if r.material_identity else [r]
    final_samples=[(item,s) for item in chain for s in item.samples if s.is_final]
    final_designation=None
    if final_samples:
        final_receipt,final_sample=max(final_samples,key=lambda pair:(pair[0].resample_sequence,pair[1].finalized_at or datetime.min,pair[1].id))
        from .executive_dimensions import summarize_dimensions
        chain_decisions=db.query(Disposition).filter(Disposition.receipt_id.in_([item.id for item in chain])).all()
        dimensions=summarize_dimensions(chain,[s for item in chain for s in item.samples],chain_decisions,[],datetime.min,datetime.max)
        timing=dimensions.get(chain[0].store_id,{}).get('tat',{})
        final_designation={'sample_no':final_sample.sample_no,'marked_by':final_sample.finalized_by,'marked_at':final_sample.finalized_at,'tat_hours':timing.get('avg_hours'),'resamples':len(chain)-1,'initial_receipt':chain[0].receipt_no}
    latest_disposition=db.query(Disposition).filter_by(receipt_id=rid).order_by(Disposition.decided_at.desc(),Disposition.id.desc()).first()
    quality_summary={
      "total":len(approved_results),
      "pass":sum(x.evaluation_status=="PASS" for x in approved_results),
      "fail":sum(x.evaluation_status=="FAIL" for x in approved_results),
      "pending":sum(x.evaluation_status not in {"PASS","FAIL"} for x in approved_results),
    }
    return {
      "id":r.id,"receipt_no":r.receipt_no,"status":r.inspection_status,"release_state":r.release_state,
      "material":{"code":r.material.material_code,"name":r.material.material_name,"description":r.material.material_description},
      "supplier":{"code":r.supplier.supplier_code,"name":r.supplier.supplier_name},
      "supplier_batch_no":r.supplier_batch_no,"internal_batch_no":r.internal_batch_no,"po_no":r.po_no,"grn_no":r.grn_no,"vehicle_no":r.vehicle_no,
      "location":{"plant_code":r.plant_code,"plant_name":r.plant.plant_name if r.plant else None,"sms_code":r.sms_code,"sms_name":r.sms.sms_name if r.sms else None,"store_code":r.store_code,"store_name":r.store.store_name if r.store else None},
      "quantity":float(r.quantity),"uom":r.uom,"receipt_datetime":r.receipt_datetime,"specification":{"id":r.specification.id,"version":r.specification.version,"effective_from":r.specification.effective_from,"effective_to":r.specification.effective_to,
      "attributes":[{"id":x.id,"code":x.attribute.attribute_code,"name":x.attribute.attribute_name,"data_type":x.attribute.data_type,"uom":x.attribute.uom,"lsl":float(x.lsl) if x.lsl is not None else None,"aim_value":float(x.aim_value) if x.aim_value is not None else None,"usl":float(x.usl) if x.usl is not None else None,"target_value":x.target_value} for x in sorted(r.specification.attributes,key=lambda z:z.display_sequence)]},
      "samples":[{"id":s.id,"sample_no":s.sample_no,"sample_type":s.sample_type,"sample_status":s.sample_status,"is_final":s.is_final,"finalized_at":s.finalized_at,"finalized_by":s.finalized_by} for s in sorted(r.samples,key=lambda x:(x.sample_datetime,x.id),reverse=True)],
      "material_identity":r.material_identity,"resample_sequence":r.resample_sequence,"resample_of_id":r.resample_of_id,"resample_source_receipt":db.query(Receipt.receipt_no).filter(Receipt.id==r.resample_of_id).scalar() if r.resample_of_id else None,"has_sample":bool(r.samples),"can_resample":bool(r.can_resample),
      "quality_disposition":{"disposition":latest_disposition.disposition,"reason_text":latest_disposition.reason_text,"applicable_grade":latest_disposition.applicable_grade,"decided_at":latest_disposition.decided_at} if latest_disposition else None,
      "quality_summary":quality_summary,
      "final_designation":final_designation,
      "can_mark_final":bool(r.can_mark_final),
      "workflow_log":workflow_history(db,r),
      "sample_audit_log":material_audit(db,r),
    }

@app.post("/api/v1/receipts/{rid}/submit")
def submit_receipt(rid:str, db:Session=Depends(get_db), request: Request = None):
    r=db.get(Receipt,rid)
    if not r: raise HTTPException(404,"Receipt not found")
    if r.inspection_status!="DRAFT": raise HTTPException(409,"Only DRAFT receipt can be submitted")
    before=r.inspection_status
    r.inspection_status="PENDING_SAMPLING"
    log_workflow(db,r.id,2,[workflow_change("Inspection status",before,r.inspection_status)],request)
    db.commit()
    return {"status":r.inspection_status,"release_state":r.release_state}

@app.post("/api/v1/receipts/{rid}/samples")
def create_sample(rid:str,data:SampleCreate,db:Session=Depends(get_db), request: Request = None):
    r=db.get(Receipt,rid)
    if not r: raise HTTPException(404,"Receipt not found")
    if db.get_bind().dialect.name == 'postgresql':
        db.execute(text('LOCK TABLE receipts IN SHARE ROW EXCLUSIVE MODE'))
        db.execute(text('LOCK TABLE samples IN SHARE ROW EXCLUSIVE MODE'))
    matches=identity_matches(db,r.material_identity)
    if any(sample.is_final for receipt in matches for sample in receipt.samples):
        raise HTTPException(409,'This material identity has a final sample; additional samples are not allowed')
    if matches and matches[0].id!=rid:
        raise HTTPException(409,'Create samples on the latest sampling sequence only')
    values=data.model_dump()
    parent=None
    if r.resample_sequence>0:
        values['sample_type']='RETEST'
        if r.resample_of_id:
            parent=db.query(Sample).filter_by(receipt_id=r.resample_of_id).order_by(Sample.sample_datetime.desc(),Sample.id.desc()).first()
    s=Sample(sample_no=next_no(db,Sample,f"FA-{r.plant_code}"),receipt_id=rid,parent_sample_id=parent.id if parent else None,**values)
    before=r.inspection_status
    db.add(s); r.inspection_status="SAMPLING_IN_PROGRESS"; db.flush()
    log_workflow(db,r.id,3,[workflow_change("Sample number",None,s.sample_no),workflow_change("Sample type",None,s.sample_type),workflow_change("Sampling location",None,s.sampling_location),workflow_change("Sampling method",None,s.sampling_method),workflow_change("Inspection status",before,r.inspection_status)],request,s)
    db.commit(); db.refresh(s)
    return {"id":s.id,"sample_no":s.sample_no,"sample_status":s.sample_status}

@app.post("/api/v1/samples/{sid}/mark-final")
def mark_sample_final(sid:str,db:Session=Depends(get_db),request:Request=None):
    # Use the same allocation lock as resampling so stale forms cannot bypass finality.
    if db.get_bind().dialect.name == 'postgresql':
        db.execute(text('LOCK TABLE receipts IN SHARE ROW EXCLUSIVE MODE'))
        db.execute(text('LOCK TABLE samples IN SHARE ROW EXCLUSIVE MODE'))
    sample=db.get(Sample,sid)
    if not sample: raise HTTPException(404,'Sample not found')
    receipt=db.get(Receipt,sample.receipt_id)
    matches=identity_matches(db,receipt.material_identity)
    if sample.is_final: return {'is_final':True,'finalized_at':sample.finalized_at,'finalized_by':sample.finalized_by}
    if any(s.is_final for r in matches for s in r.samples):
        raise HTTPException(409,'A final sample already exists for this material identity')
    latest=db.query(Sample).filter(Sample.receipt_id==receipt.id).order_by(Sample.sample_datetime.desc(),Sample.id.desc()).first()
    if not matches or matches[0].id!=receipt.id or not latest or latest.id!=sid:
        raise HTTPException(409,'Only the latest sample on the latest sampling sequence can be marked final')
    if sample.sample_status!='RESULTS_APPROVED':
        raise HTTPException(409,'Approve the sample results before marking the sample final')
    sample.is_final=True;sample.finalized_at=datetime.utcnow();sample.finalized_by=request.state.user.username
    log_workflow(db,receipt.id,10,[workflow_change('Final sample',False,True)],request,sample)
    db.commit()
    return {'is_final':True,'finalized_at':sample.finalized_at,'finalized_by':sample.finalized_by}


@app.post("/api/v1/samples/{sid}/{action}")
def sample_action(sid:str,action:str,db:Session=Depends(get_db), request: Request = None):
    s=db.get(Sample,sid)
    if not s: raise HTTPException(404,"Sample not found")
    transitions={
      ("CREATED","collect"):"COLLECTED",("COLLECTED","send-to-lab"):"SENT_TO_LAB",
      ("SENT_TO_LAB","receive-at-lab"):"RECEIVED_AT_LAB",("RECEIVED_AT_LAB","start-testing"):"TESTING"
    }
    nxt=transitions.get((s.sample_status,action))
    if not nxt: raise HTTPException(409,f"Invalid sample transition {s.sample_status} -> {action}")
    before_sample=s.sample_status
    s.sample_status=nxt
    r=db.get(Receipt,s.receipt_id)
    before_receipt=r.inspection_status
    r.inspection_status={"COLLECTED":"SAMPLING_IN_PROGRESS","SENT_TO_LAB":"SAMPLE_SENT_TO_LAB","RECEIVED_AT_LAB":"LAB_IN_PROGRESS","TESTING":"LAB_IN_PROGRESS"}[nxt]
    log_workflow(db,r.id,{"COLLECTED":4,"SENT_TO_LAB":5,"RECEIVED_AT_LAB":6,"TESTING":7}[nxt],[workflow_change("Sample status",before_sample,nxt)]+([workflow_change("Inspection status",before_receipt,r.inspection_status)] if before_receipt!=r.inspection_status else []),request,s)
    db.commit()
    return {"sample_status":nxt,"receipt_status":r.inspection_status}

@app.get("/api/v1/samples/{sid}/required-tests")
def required_tests(sid:str,db:Session=Depends(get_db)):
    s=db.get(Sample,sid)
    if not s: raise HTTPException(404,"Sample not found")
    r=db.get(Receipt,s.receipt_id)
    attrs=db.query(SpecificationAttribute).options(joinedload(SpecificationAttribute.attribute)).filter(SpecificationAttribute.specification_id==r.specification_id).order_by(SpecificationAttribute.display_sequence).all()
    existing={x.specification_attribute_id:x for x in db.query(TestResult).filter(TestResult.sample_id==sid).all()}
    return [{"specification_attribute_id":a.id,"code":a.attribute.attribute_code,"name":a.attribute.attribute_name,"uom":a.attribute.uom,
             "data_type":a.attribute.data_type,"category_options":a.attribute.category_options.split("|") if a.attribute.category_options else [],"target_value":a.target_value,
             "lsl":float(a.lsl) if a.lsl is not None else None,"aim_value":float(a.aim_value) if a.aim_value is not None else None,"usl":float(a.usl) if a.usl is not None else None,
             "result":(float(existing[a.id].numeric_result) if existing[a.id].numeric_result is not None else existing[a.id].text_result) if a.id in existing else None,
             "evaluation":existing[a.id].evaluation_status if a.id in existing else "PENDING"} for a in attrs]

@app.get("/api/v1/samples/{sid}/comparison")
def sample_comparison(sid: str, db: Session = Depends(get_db)):
    sample = db.get(Sample, sid)
    if not sample:
        raise HTTPException(404, "Sample not found")
    return dict(tests=required_tests(sid, db), **comparison_metadata(db, sample))


@app.put("/api/v1/samples/{sid}/results")
def save_results(sid:str,items:list[ResultIn],db:Session=Depends(get_db), request: Request = None):
    s=db.get(Sample,sid)
    if not s: raise HTTPException(404,"Sample not found")
    if s.sample_status != "TESTING":
        raise HTTPException(409,"Quality results are locked after submission and cannot be edited")
    changes=[]
    for item in items:
        sa=db.get(SpecificationAttribute,item.specification_attribute_id)
        if not sa: raise HTTPException(400,"Invalid specification attribute")
        tr=db.query(TestResult).filter_by(sample_id=sid,specification_attribute_id=sa.id).first()
        if not tr:
            tr=TestResult(sample_id=sid,specification_attribute_id=sa.id); db.add(tr)
        old_numeric,old_text,old_eval=tr.numeric_result,tr.text_result,tr.evaluation_status
        tr.numeric_result=item.numeric_result; tr.text_result=item.text_result
        if sa.attribute.data_type=="NUMERIC" and item.numeric_result is not None:
            val=Decimal(item.numeric_result)
            tr.evaluation_status="PASS" if (sa.lsl is None or val>=sa.lsl) and (sa.usl is None or val<=sa.usl) else "FAIL"
        elif sa.attribute.data_type!="NUMERIC" and item.text_result:
            tr.evaluation_status="PASS" if not sa.target_value or item.text_result==sa.target_value else "FAIL"
        else: tr.evaluation_status="PENDING"
        label=sa.attribute.attribute_code+(f" ({sa.attribute.uom})" if sa.attribute.uom else "")
        old_value=old_numeric if sa.attribute.data_type=="NUMERIC" else old_text
        new_value=tr.numeric_result if sa.attribute.data_type=="NUMERIC" else tr.text_result
        if old_value!=new_value: changes.append(workflow_change(label,old_value,new_value))
        if old_eval!=tr.evaluation_status: changes.append(workflow_change(label+" evaluation",old_eval,tr.evaluation_status))
    if changes: log_workflow(db,s.receipt_id,8,changes,request,s)
    db.commit()
    return required_tests(sid,db)

@app.post("/api/v1/samples/{sid}/results/submit")
def submit_results(sid:str,db:Session=Depends(get_db), request: Request = None):
    s=db.get(Sample,sid); 
    if not s: raise HTTPException(404,"Sample not found")
    if s.sample_status != "TESTING":
        raise HTTPException(409,"Only results currently under testing can be submitted")
    r=db.get(Receipt,s.receipt_id)
    attrs=db.query(SpecificationAttribute).filter_by(specification_id=r.specification_id,mandatory=True).all()
    results={x.specification_attribute_id:x for x in db.query(TestResult).filter_by(sample_id=sid).all()}
    missing=[a.id for a in attrs if a.id not in results or results[a.id].evaluation_status=="PENDING"]
    if missing: raise HTTPException(400,"All mandatory test results are required")
    for x in results.values(): x.result_status="SUBMITTED"
    changes=[workflow_change("Sample status",s.sample_status,"RESULTS_SUBMITTED"),workflow_change("Inspection status",r.inspection_status,"RESULTS_AVAILABLE")]
    s.sample_status="RESULTS_SUBMITTED"; r.inspection_status="RESULTS_AVAILABLE"
    log_workflow(db,r.id,9,changes,request,s); db.commit()
    return {"sample_status":s.sample_status,"receipt_status":r.inspection_status}

@app.post("/api/v1/samples/{sid}/results/approve")
def approve_results(sid:str,db:Session=Depends(get_db), request: Request = None):
    s=db.get(Sample,sid)
    if not s or s.sample_status!="RESULTS_SUBMITTED": raise HTTPException(409,"Results must be submitted first")
    for x in db.query(TestResult).filter_by(sample_id=sid).all(): x.result_status="APPROVED"
    r=db.get(Receipt,s.receipt_id)
    changes=[workflow_change("Sample status",s.sample_status,"RESULTS_APPROVED"),workflow_change("Inspection status",r.inspection_status,"UNDER_REVIEW")]
    s.sample_status="RESULTS_APPROVED"; r.inspection_status="UNDER_REVIEW"
    log_workflow(db,r.id,10,changes,request,s); db.commit()
    return {"sample_status":s.sample_status,"receipt_status":r.inspection_status}

@app.post("/api/v1/receipts/{rid}/disposition")
def disposition(rid:str,data:DispositionIn,db:Session=Depends(get_db), request: Request = None):
    r=db.get(Receipt,rid)
    if not r: raise HTTPException(404,"Receipt not found")
    allowed={"ACCEPTED","ACCEPTED_WITH_DEVIATION","CONDITIONALLY_ACCEPTED","ON_HOLD","REJECTED"}
    if data.disposition not in allowed: raise HTTPException(400,"Unsupported disposition")
    if r.inspection_status != "UNDER_REVIEW": raise HTTPException(409,"Only batches under quality review can be dispositioned")
    results=db.query(TestResult).join(Sample,TestResult.sample_id==Sample.id).filter(Sample.receipt_id==rid,TestResult.result_status=="APPROVED").all()
    required_ids={row[0] for row in db.query(SpecificationAttribute.id).filter_by(specification_id=r.specification_id,mandatory=True).all()}
    completed_ids={x.specification_attribute_id for x in results if x.evaluation_status in {"PASS","FAIL"}}
    if not required_ids or not required_ids.issubset(completed_ids):
        raise HTTPException(409,"All mandatory approved quality results are required before disposition")
    has_fail=any(x.evaluation_status=="FAIL" for x in results)
    grade=(data.applicable_grade or '').strip() or None
    reason=(data.reason_text or '').strip() or None
    decision=data.disposition
    if grade and decision not in {'ACCEPTED_WITH_DEVIATION','CONDITIONALLY_ACCEPTED'}:
        raise HTTPException(400,'Grade restrictions are only allowed for deviation or conditional acceptance')
    if decision=='CONDITIONALLY_ACCEPTED' and not grade:
        raise HTTPException(400,'Applicable only for grade is required for conditional acceptance')
    if decision=="ACCEPTED" and has_fail: raise HTTPException(409,"Failed mandatory results prevent normal acceptance")
    if decision in {"ACCEPTED_WITH_DEVIATION","REJECTED"} and not has_fail:
        raise HTTPException(409,"This disposition is available only when one or more quality results are outside specification")
    if decision in {"ACCEPTED_WITH_DEVIATION","CONDITIONALLY_ACCEPTED","ON_HOLD","REJECTED"} and not reason:
        raise HTTPException(400,"Reason is required")
    if decision=='ACCEPTED_WITH_DEVIATION' and grade:decision='CONDITIONALLY_ACCEPTED'
    db.add(Disposition(receipt_id=rid,disposition=decision,reason_text=reason,applicable_grade=grade))
    before_status,before_release=r.inspection_status,r.release_state
    r.inspection_status=decision
    r.release_state="RELEASED" if decision in {"ACCEPTED","ACCEPTED_WITH_DEVIATION","CONDITIONALLY_ACCEPTED"} else ("REJECTED" if decision=="REJECTED" else "BLOCKED")
    log_workflow(db,r.id,11,[workflow_change("Inspection status",before_status,r.inspection_status),workflow_change("Release state",before_release,r.release_state)]+([workflow_change("Reason",None,reason)] if reason else [])+([workflow_change("Applicable only for grade",None,grade)] if grade else []),request)
    db.commit()
    return {"inspection_status":r.inspection_status,"release_state":r.release_state}

@app.post("/api/v1/reports/ilog/filter")
def filtered_ilog(filters: dict[str, list[str] | str], date_from: Optional[date] = None,
                  date_to: Optional[date] = None, page: int = Query(1, ge=1),
                  options_for: Optional[str] = None, search: str = "", pivot: bool = False, store_ids: Optional[str] = None,
                  db: Session = Depends(get_db), date_basis: DateBasis="mr"):
    return read_ilog(db, date_from, date_to, page, date_basis=date_basis, pivot=pivot, filters=filters, options_for=options_for, search=search, store_ids=store_ids)


@app.get("/api/v1/reports/ilog/network")
def ilog_network(mr: str, store_ids: Optional[str] = None, db: Session = Depends(get_db)):
    return mr_network(db, mr, store_ids)


@app.get("/api/v1/reports/ilog")
def ilog(date_from: Optional[date] = None, date_to: Optional[date] = None,
         page: int = Query(1, ge=1), db: Session = Depends(get_db), pivot: bool = False,
         store_ids: Optional[str] = None, date_basis: DateBasis="mr"):
    return read_ilog(db, date_from, date_to, page, pivot, store_ids=store_ids, date_basis=date_basis)


@app.get("/api/v1/reports/tat/locations")
@app.get("/api/v1/dashboard/locations")
def executive_locations(db: Session=Depends(get_db)):
    plants={x.id:x for x in current_master_query(db,Plant,"plant").filter(Plant.active==True).all()}
    shops={x.id:x for x in current_master_query(db,SmsLocation,"sms_location").filter(SmsLocation.active==True).all() if x.plant_id in plants}
    stores=current_master_query(db,StoreLocation,"store_location").filter(StoreLocation.active==True).all()
    rows=[]
    for store in stores:
        shop=shops.get(store.sms_id)
        if not shop: continue
        plant=plants[shop.plant_id]
        rows.append({"id":store.id,"plant_id":plant.id,"plant_name":plant.plant_name,"sms_id":shop.id,"sms_name":shop.sms_name,"store_name":store.store_name})
    return sorted(rows,key=lambda x:(x["plant_name"],x["sms_name"],x["store_name"]))

@app.get("/api/v1/dashboard")
def dashboard(db:Session=Depends(get_db)):
    return {'total':db.query(Receipt).count(),**{key:db.query(Receipt).filter(condition).count() for key,condition in receipt_overview_conditions().items()}}
