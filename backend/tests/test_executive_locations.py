import unittest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from app.database import Base
from app.main import executive_locations
from app.models import Plant, SmsLocation, StoreLocation, MasterResetArchive

class ExecutiveLocationTests(unittest.TestCase):
    def setUp(self):
        self.engine=create_engine('sqlite:///:memory:')
        Base.metadata.create_all(self.engine)
        self.db=sessionmaker(bind=self.engine)()
        self.plant=Plant(plant_code='P',plant_name='Plant')
        self.db.add(self.plant);self.db.flush()
        self.shop=SmsLocation(plant_id=self.plant.id,sms_code='S',sms_name='SMS')
        self.db.add(self.shop);self.db.flush()
        self.stores=[StoreLocation(sms_id=self.shop.id,store_code=str(i),store_name=name) for i,name in enumerate(['Store B','Store A'])]
        self.db.add_all(self.stores);self.db.commit()
    def tearDown(self):
        self.db.close();self.engine.dispose()
    def test_each_store_is_a_separate_complete_location_in_name_order(self):
        rows=executive_locations(self.db)
        self.assertEqual([r['store_name'] for r in rows],['Store A','Store B'])
        self.assertEqual(len({r['id'] for r in rows}),2)
        self.assertEqual(rows[0]['plant_name'],'Plant')
        self.assertEqual(rows[0]['sms_name'],'SMS')
    def test_inactive_parent_removes_its_entire_branch(self):
        self.plant.active=False;self.db.commit()
        self.assertEqual(executive_locations(self.db),[])
    def test_archived_and_inactive_stores_are_not_shown(self):
        self.stores[0].active=False
        self.db.add(MasterResetArchive(entity_type='store_location',entity_id=self.stores[1].id));self.db.commit()
        self.assertEqual(executive_locations(self.db),[])
    def test_archived_sms_removes_descendant_stores(self):
        self.db.add(MasterResetArchive(entity_type='sms_location',entity_id=self.shop.id));self.db.commit()
        self.assertEqual(executive_locations(self.db),[])
