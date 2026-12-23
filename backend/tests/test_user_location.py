import unittest
from types import SimpleNamespace
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from fastapi import HTTPException
from app.database import Base
from app.models import AppUser, UserGroup, StoreLocation, SmsLocation, Plant
from app.main import create_user, update_user, user_payload, user_locations


class UserLocationTest(unittest.TestCase):
    def test_assign_and_change_active_store(self):
        engine = create_engine('sqlite://')
        Base.metadata.create_all(engine)
        with Session(engine) as db:
            group = UserGroup(group_name='Admin', page_permissions_json='["users"]')
            shop = SmsLocation(sms_code='S', sms_name='SMS', plant=Plant(plant_name='Plant', plant_code='P'))
            db.add_all([group, *[StoreLocation(id=k, store_code=k, store_name=k, sms=shop, active=k!='closed')
                                 for k in ('one','two','closed')]])
            db.commit()
            req = SimpleNamespace(state=SimpleNamespace(user=SimpleNamespace(group=group)),
                                  url=SimpleNamespace(path='/api/v1/admin/users'), method='POST')
            self.assertEqual([s['id'] for s in user_locations(req, db)], ['one','two'])
            payload = dict(username='tester', display_name='Test', group_id=group.id, password='test-only')
            with self.assertRaises(HTTPException):
                create_user(payload,req,db)
            uid = create_user(dict(payload, store_id='one'),req,db)['id']
            self.assertEqual(user_payload(db.get(AppUser,uid))['store_id'],'one')
            req.method = 'PUT'
            update_user(uid,dict(store_id='two'),req,db)
            db.expire_all()
            self.assertEqual(user_payload(db.get(AppUser,uid))['store_id'],'two')
            with self.assertRaises(HTTPException):
                update_user(uid,dict(store_id='closed'),req,db)
            update_user(uid,dict(store_ids=['one','two','one']),req,db)
            db.expire_all()
            self.assertEqual(user_payload(db.get(AppUser,uid))['store_ids'],['one','two'])
            update_user(uid,dict(store_ids=['two']),req,db)
            db.expire_all()
            self.assertEqual(user_payload(db.get(AppUser,uid))['store_ids'],['two'])

        from app.location_access import restrict_session
        with Session(engine) as db:
            restrict_session(db,[s for s in user_locations(req, db) if s['id']=='two'])
            self.assertEqual([s['id'] for s in user_locations(req, db)], ['two'])
            self.assertIsNone(db.get(StoreLocation,'one'))
            with self.assertRaises(HTTPException):
                update_user(uid,dict(store_ids=['two','one']),req,db)
        with Session(engine) as db:
            restrict_session(db,[])
            self.assertEqual(user_locations(req, db),[])
