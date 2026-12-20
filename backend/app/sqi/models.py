from datetime import datetime
from sqlalchemy import Column, String, Integer, Float, DateTime, Text, ForeignKey, Index
from ..database import Base
from ..models import uid

class SQCRule(Base):
    __tablename__='sqc_rule_master'
    id=Column(String,primary_key=True)
    severity=Column(Integer,nullable=False)
    description=Column(Text,nullable=False)
    updated_by=Column(String,nullable=True)
    updated_at=Column(DateTime,default=datetime.utcnow,nullable=False)

class SQCConfig(Base):
    __tablename__='sqc_analysis_config'
    id=Column(String,primary_key=True,default='global')
    date_basis=Column(String,nullable=False,default='mr',server_default='mr')
    days=Column(Integer,nullable=False,default=90)
    population=Column(String,nullable=False,default='FIRST')
    updated_by=Column(String,nullable=True)

class SQCBaseline(Base):
    __tablename__='sqc_process_baseline'
    id=Column(String,primary_key=True,default=uid)
    supplier_id=Column(String,ForeignKey('suppliers.id'),nullable=False)
    material_id=Column(String,ForeignKey('materials.id'),nullable=False)
    attribute_id=Column(String,ForeignKey('quality_attributes.id'),nullable=False)
    population=Column(String,nullable=False)
    start_at=Column(DateTime,nullable=False)
    end_at=Column(DateTime,nullable=False) # exclusive
    count=Column(Integer,nullable=False)
    mean=Column(Float,nullable=False)
    sigma=Column(Float,nullable=False)
    mr_mean=Column(Float,nullable=False)
    evidence_json=Column(Text,nullable=False)
    reason=Column(Text,nullable=False)
    status=Column(String,nullable=False,default='DRAFT')
    created_by=Column(String,nullable=False)
    created_at=Column(DateTime,nullable=False,default=datetime.utcnow)
    approved_by=Column(String,nullable=True)
    approved_at=Column(DateTime,nullable=True)
    approval_note=Column(Text,nullable=True)
    __table_args__=(Index('ix_sqc_baseline_scope','supplier_id','material_id','attribute_id','population','end_at'),)
