import importlib.util,json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import unittest
from fastapi import HTTPException
from app.reporting.demo import admin,create,Confirmation

spec=importlib.util.spec_from_file_location('demo_catalog',Path(__file__).resolve().parents[2]/'superset/demo_catalog.py')
catalog=importlib.util.module_from_spec(spec);spec.loader.exec_module(catalog)

class SupersetDemoTests(unittest.TestCase):
    def test_twenty_unique_charts_four_dashboards_and_distinct_grains(self):
        groups=catalog.catalog(19)
        self.assertEqual(len(groups),4)
        charts=[c for g in groups for c in g['charts']]
        self.assertEqual(len(charts),20);self.assertEqual(len({c['name'] for c in charts}),20)
        for c in charts:self.assertEqual(c['form']['datasource'],'19__table')
        self.assertGreaterEqual(len({c['viz'] for c in charts}),7)
        count_metrics=[m for c in charts for m in c['form'].get('metrics',[c['form'].get('metric')]) if m and m['sqlExpression'].startswith('COUNT(')]
        self.assertTrue(all('DISTINCT' in m['sqlExpression'] for m in count_metrics))

    def test_layout_contains_every_chart_once(self):
        charts=[SimpleNamespace(id=i,slice_name=f'Chart {i}') for i in range(5)]
        layout=json.loads(catalog.layout(charts))
        self.assertEqual(sorted(n['meta']['chartId'] for n in layout.values() if isinstance(n,dict) and n.get('type')=='CHART'),list(range(5)))

    def test_configuration_access_and_explicit_confirmation_required(self):
        request=SimpleNamespace(state=SimpleNamespace(user=SimpleNamespace(is_master=False,username='limited',group=SimpleNamespace(page_permissions_json='["report"]'))))
        with self.assertRaises(HTTPException) as error:admin(request)
        self.assertEqual(error.exception.status_code,403)
        request.state.user.group.page_permissions_json='["config"]'
        with patch('app.reporting.demo.invoke') as invoke:
            with self.assertRaises(HTTPException):create(request,Confirmation())
            invoke.assert_not_called()
            create(request,Confirmation(replace_all_content=True))
            invoke.assert_called_once_with('POST','limited')

    def test_time_queries_are_bucketed_and_exclude_missing_timestamps(self):
        for group in catalog.catalog(19):
            for chart in group['charts']:
                context=catalog.query_context(19,chart['form'])
                self.assertEqual(context['datasource'],{'id':19,'type':'table'})
                if chart['form'].get('time_grain_sqla'):
                    query=context['queries'][0]
                    self.assertIn('DATE_TRUNC',query['columns'][0]['sqlExpression'])
                    self.assertEqual(query['filters'][0]['op'],'IS NOT NULL')
