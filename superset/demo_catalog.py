"""Twenty transaction-backed chart definitions, with explicit counting grains."""
import json


def metric(expression, label):
    return {'expressionType':'SQL', 'sqlExpression':expression, 'label':label, 'hasCustomLabel':True, 'optionName':label}


def catalog(dataset_id):
    samples = metric('COUNT(DISTINCT sample_id)', 'Samples')
    receipts = metric('COUNT(DISTINCT receipt_id)', 'MRs')
    results = metric('COUNT(DISTINCT result_id)', 'Results')
    final = metric('COUNT(DISTINCT CASE WHEN is_final THEN sample_id END)', 'Final samples')
    resamples = metric('COUNT(DISTINCT CASE WHEN is_resample THEN receipt_id END)', 'Resample MRs')
    groups = [
        ('Operations overview', [
            ('Entire sample history', 'big_number_total', {'metric':samples}),
            ('Monthly receipt arrivals', 'echarts_timeseries_line', {'x_axis':'receipt_datetime','time_grain_sqla':'P1M','metrics':[receipts]}),
            ('Materials by sample volume', 'echarts_timeseries_bar', {'x_axis':'material_name','metrics':[samples],'orientation':'horizontal'}),
            ('Sample workflow distribution', 'pie', {'groupby':['sample_status'],'metric':samples,'donut':True}),
            ('MR footprint by plant and store', 'treemap_v2', {'groupby':['plant_code','store_code'],'metric':receipts}),
        ]),
        ('Supplier performance', [
            ('Supplier sample coverage', 'echarts_timeseries_bar', {'x_axis':'supplier_name','metrics':[samples],'orientation':'horizontal'}),
            ('Supplier disposition mix', 'echarts_timeseries_bar', {'x_axis':'supplier_name','groupby':['disposition'],'metrics':[receipts],'stack':'stack'}),
            ('Final sample share by supplier', 'pie', {'groupby':['supplier_name'],'metric':final,'donut':True}),
            ('Resampling by supplier', 'echarts_timeseries_bar', {'x_axis':'supplier_name','metrics':[resamples]}),
            ('Supplier and material coverage', 'table', {'groupby':['supplier_name','material_name'],'metrics':[receipts,samples,final],'all_columns':[],'query_mode':'aggregate','row_limit':200}),
        ]),
        ('Laboratory turnaround', [
            ('Recorded laboratory results', 'big_number_total', {'metric':results}),
            ('Weekly laboratory throughput', 'echarts_area', {'x_axis':'result_entered_at','time_grain_sqla':'P1W','metrics':[results]}),
            ('Result approval status', 'pie', {'groupby':['result_status'],'metric':results,'donut':True}),
            ('Longest testing to approval by material', 'echarts_timeseries_bar', {'x_axis':'material_name','metrics':[metric('MAX(testing_to_approval_hours)','Longest approval TAT (hours)')]}),
            ('Weekly final sample markings', 'echarts_timeseries_line', {'x_axis':'finalized_at','time_grain_sqla':'P1W','metrics':[final]}),
        ]),
        ('Quality and release insights', [
            ('MR quality disposition', 'pie', {'groupby':['disposition'],'metric':receipts,'donut':True}),
            ('Element evaluation outcomes', 'echarts_timeseries_bar', {'x_axis':'attribute_code','groupby':['evaluation_status'],'metrics':[results],'stack':'stack'}),
            ('Element result and specification ranges', 'table', {'query_mode':'aggregate','groupby':['material_name','attribute_code','result_unit','specification_version'],'metrics':[metric('MIN(numeric_result)','Lowest result'),metric('MAX(numeric_result)','Highest result'),metric('MIN(lsl)','Specification minimum'),metric('MAX(usl)','Specification maximum')],'row_limit':500}),
            ('Final samples by material', 'echarts_timeseries_bar', {'x_axis':'material_name','metrics':[final]}),
            ('Samples by specification version', 'pie', {'groupby':['specification_version'],'metric':samples}),
        ]),
    ]
    output=[]
    for title, charts in groups:
        definitions=[]
        for name, viz, options in charts:
            form={'viz_type':viz,'datasource':f'{dataset_id}__table','time_range':'No filter','adhoc_filters':[],
                  'row_limit':1000,'color_scheme':'supersetColors','show_legend':True,'show_value':True,
                  'x_axis_label_rotation':45,'rich_tooltip':True,'tooltipTimeFormat':'smart_date','y_axis_format':',.0f',
                  'truncate_metric':True,'legendType':'scroll','legendOrientation':'bottom','show_empty_columns':False,**options}
            definitions.append({'name':name,'viz':viz,'form':form})
        output.append({'title':title,'charts':definitions})
    return output


def layout(charts):
    positions={'DASHBOARD_VERSION_KEY':'v2','ROOT_ID':{'id':'ROOT_ID','type':'ROOT','children':['GRID_ID']},
               'GRID_ID':{'id':'GRID_ID','type':'GRID','children':[],'parents':['ROOT_ID']}}
    # Two charts per row, with the final detail chart using the full width.
    for offset in range(0,len(charts),2):
        row=f'ROW-{offset}';positions['GRID_ID']['children'].append(row)
        current=charts[offset:offset+2]
        positions[row]={'id':row,'type':'ROW','children':[],'parents':['ROOT_ID','GRID_ID'],'meta':{'background':'BACKGROUND_TRANSPARENT'}}
        for chart in current:
            key=f'CHART-{chart.id}';positions[row]['children'].append(key)
            positions[key]={'id':key,'type':'CHART','children':[],'parents':['ROOT_ID','GRID_ID',row],
                            'meta':{'chartId':chart.id,'sliceName':chart.slice_name,'width':6 if len(current)==2 else 12,'height':48}}
    return json.dumps(positions)


def query_context(dataset_id, form):
    """Persist dashboard-ready queries; dashboards need no prior Explore save."""
    columns=list(form.get('groupby',[]))
    axis=form.get('x_axis')
    filters=[]
    if axis:
        if form.get('time_grain_sqla'):
            grain={'P1M':'month','P1W':'week'}[form['time_grain_sqla']]
            columns.insert(0,{'expressionType':'SQL','sqlExpression':f"DATE_TRUNC('{grain}', {axis})",'label':axis})
            filters.append({'col':axis,'op':'IS NOT NULL'})
        else:columns.insert(0,axis)
    query={'time_range':'No filter','filters':filters,'extras':{'having':'','where':''},'columns':columns,
           'metrics':form.get('metrics',[form.get('metric')]),'row_limit':form.get('row_limit',1000),
           'annotation_layers':[],'series_limit':0,'order_desc':True,'is_timeseries':False,
           'orderby':[[columns[0],True]] if form.get('time_grain_sqla') else []}
    return {'datasource':{'id':dataset_id,'type':'table'},'force':False,'queries':[query],
            'form_data':form,'result_format':'json','result_type':'full'}
