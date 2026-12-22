import unittest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from app.alerts import alert_entities
from app.models import Material, Supplier, MasterResetArchive


class AlertEntitiesTests(unittest.TestCase):
    def test_active_non_archived_identities_only(self):
        engine=create_engine('sqlite://')
        for table in (Material.__table__,Supplier.__table__,MasterResetArchive.__table__):
            table.create(engine)
        with Session(engine) as db:
            db.add_all([
                Supplier(id='s1',supplier_code='S1',supplier_name='Active'),
                Supplier(id='s2',supplier_code='S2',supplier_name='Inactive',active=False),
                Supplier(id='s3',supplier_code='S3',supplier_name='Archived'),
                Material(id='m1',material_code='M1',material_name='Ferro Silicon',material_description='FeSi'),
                Material(id='m2',material_code='M2',material_name='Archived',material_description='Legacy'),
                Material(id='m3',material_code='M3',material_name='Inactive',material_description='Legacy',active=False),
                MasterResetArchive(entity_type='supplier',entity_id='s3'),
                MasterResetArchive(entity_type='material',entity_id='m2'),
            ])
            db.commit()
            self.assertEqual({'suppliers':[{'id':'s1','supplier_code':'S1','supplier_name':'Active'}],
                              'materials':[{'id':'m1','material_code':'M1','material_name':'Ferro Silicon'}]},
                             alert_entities(db))
        engine.dispose()
