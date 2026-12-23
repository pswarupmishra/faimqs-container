import asyncio
import unittest
from io import BytesIO

from fastapi import HTTPException
from openpyxl import load_workbook
from pydantic import ValidationError

from app.summary_export import ExportRequest, export_workbook


def payload(basis='mr', perspective='suppliers', graph='pareto'):
    return dict(perspective=perspective, basis=basis, graph_type=graph,
                date_from='2026-11-21', date_to='2026-12-20',
                location_scope='Plant / Shop / Store', search='Narmada', rows=[dict(
                    name='Narmada Metallurgical', code='SUP007', mid_count=790, total=799, samples=1401,
                    resampled=518, pending=668, released=121 if basis=='mr' else 132,
                    final_marked=115, accepted=85 if basis=='mr' else 89,
                    deviation=27 if basis=='mr' else 34, conditional=9,
                    rejected=10 if basis=='mr' else 762, sample_pending=507,
                    accepted_first_pass=51, deviation_first_pass=10,
                    conditional_first_pass=2, rejected_first_pass=5)])


def workbook(data):
    response=export_workbook(ExportRequest(**data))
    async def read():
        return b''.join([chunk async for chunk in response.body_iterator])
    return response, load_workbook(BytesIO(asyncio.run(read())))


class SummaryExportTests(unittest.TestCase):
    def test_both_perspectives_export_every_badge_as_numeric_columns(self):
        for basis in ('mr','sampling'):
            for perspective in ('suppliers','materials'):
                data=payload(basis,perspective)
                response,book=workbook(data)
                self.assertIn('.xlsx',response.headers['content-disposition'])
                self.assertEqual(['Summary grid','Quality chart values','Report basis'],book.sheetnames)
                grid=book['Summary grid']
                self.assertEqual(2,grid.max_row)
                self.assertEqual(17,grid.max_column)
                self.assertEqual('MID count', grid['C1'].value)
                self.assertEqual('Supplier' if perspective=='suppliers' else 'Material',grid['A1'].value)
                expected=[data['rows'][0][key] for key in ('mid_count','total','samples','resampled','pending','released',
                          'final_marked','accepted','accepted_first_pass','deviation','deviation_first_pass',
                          'conditional','conditional_first_pass','rejected','rejected_first_pass')]
                self.assertEqual(expected,[cell.value for cell in grid[2][2:]])
                self.assertTrue(all(cell.data_type=='n' for cell in grid[2][2:]))
                self.assertEqual('C2',grid.freeze_panes)
                self.assertIn('SummaryGrid',grid.tables)
                settings=dict(book['Report basis'].values)
                self.assertEqual(basis.upper(),settings['Counting basis'])
                self.assertEqual('Plant / Shop / Store',settings['Location scope'])
                self.assertEqual('Narmada',settings['Search filter'])

    def test_chart_values_have_correct_mr_and_sample_denominators(self):
        for basis in ('mr','sampling'):
            _,book=workbook(payload(basis))
            rows=list(book['Quality chart values'].values)[1:]
            denominator=799 if basis=='mr' else 1401
            self.assertEqual(5,len(rows))
            self.assertEqual(denominator,sum(row[4] for row in rows))
            self.assertEqual(sorted([row[4] for row in rows],reverse=True),[row[4] for row in rows])
            for row in rows:
                self.assertEqual('Original MRs' if basis=='mr' else 'Total samples',row[6])
                self.assertEqual(denominator,row[7])
                self.assertAlmostEqual(row[4]/denominator,row[8])
                self.assertAlmostEqual(row[9]/denominator,row[10])
            self.assertEqual(1,rows[-1][10])
            self.assertEqual('0.0%',book['Quality chart values']['I2'].number_format)
        _,book=workbook(payload(graph='donut'))
        self.assertEqual('Accepted',book['Quality chart values']['C2'].value)
        self.assertIsNone(book['Quality chart values']['J2'].value)
        self.assertIsNone(book['Quality chart values']['K2'].value)

    def test_master_names_remain_literal_text_and_zero_population_is_safe(self):
        data=payload()
        data['rows'][0]['name']='=HYPERLINK("https://example.invalid")'
        data['rows'][0]['code']='+1234'
        data['search']='=1+1'
        for key in data['rows'][0]:
            if key not in ('name','code'):data['rows'][0][key]=0
        _,book=workbook(data)
        for cell in (book['Summary grid']['A2'],book['Summary grid']['B2'],book['Quality chart values']['A2']):
            self.assertEqual('s',cell.data_type)
        self.assertEqual(data['rows'][0]['name'],book['Summary grid']['A2'].value)
        self.assertIsNone(book['Quality chart values']['I2'].value)
        data['rows']=[]
        _,empty=workbook(data)
        self.assertEqual(1,empty['Summary grid'].max_row)

    def test_invalid_export_requests_are_rejected(self):
        data=payload();data['rows'][0]['accepted']=-1
        with self.assertRaises(ValidationError):ExportRequest(**data)
        data=payload();data['basis']='invalid'
        with self.assertRaises(ValidationError):ExportRequest(**data)
        data=payload();data['date_to']='2020-01-01'
        with self.assertRaises(HTTPException):export_workbook(ExportRequest(**data))
