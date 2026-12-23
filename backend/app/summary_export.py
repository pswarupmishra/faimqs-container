"""Excel export of the exact summary snapshot displayed by the client."""
from datetime import date, datetime, timezone
from io import BytesIO
from typing import Annotated, Literal

from fastapi import HTTPException
from fastapi.responses import StreamingResponse
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.worksheet.table import Table, TableStyleInfo
from pydantic import BaseModel, Field

Count = Annotated[int, Field(ge=0, le=10**12)]


class ExportRow(BaseModel):
    name: str = Field(max_length=300)
    code: str = Field(max_length=100)
    mid_count: Count | None = None
    total: Count
    samples: Count
    resampled: Count
    pending: Count
    released: Count
    final_marked: Count
    accepted: Count
    deviation: Count
    conditional: Count
    rejected: Count
    accepted_first_pass: Count
    deviation_first_pass: Count
    conditional_first_pass: Count
    rejected_first_pass: Count
    sample_pending: Count = 0


class ExportRequest(BaseModel):
    perspective: Literal['suppliers', 'materials']
    basis: Literal['mr', 'sampling']
    graph_type: Literal['pareto', 'bar', 'stacked', 'donut']
    date_basis: Literal["mr","sample","event"] = "mr"
    date_from: date
    date_to: date
    location_scope: str = Field(max_length=16000)
    search: str = Field(default='', max_length=1000)
    rows: list[ExportRow] = Field(max_length=5000)


def _append(sheet, values):
    sheet.append(values)
    # Names and metadata are literal text, including a leading '=' from a master.
    for cell in sheet[sheet.max_row]:
        if isinstance(cell.value, str):
            cell.data_type = 's'


def _format(sheet, name):
    sheet.freeze_panes = 'C2'
    for cell in sheet[1]:
        cell.font = Font(name='Calibri', bold=True, color='FFFFFF')
        cell.fill = PatternFill('solid', fgColor='49617F')
        cell.alignment = Alignment(wrap_text=True, vertical='center')
    sheet.row_dimensions[1].height = 32
    for column in sheet.columns:
        letter = column[0].column_letter
        sheet.column_dimensions[letter].width = min(48, max(16, max(len(str(c.value or '')) for c in column[:100]) + 2))
    if sheet.max_row > 1:
        table = Table(displayName=name, ref=sheet.dimensions)
        table.tableStyleInfo = TableStyleInfo(name='TableStyleMedium2', showRowStripes=True)
        sheet.add_table(table)


def export_workbook(data: ExportRequest):
    if data.date_from > data.date_to:
        raise HTTPException(400, 'From date must be on or before To date.')
    workbook = Workbook()
    grid = workbook.active
    grid.title = 'Summary grid'
    unit = 'MRs' if data.basis == 'mr' else 'samples'
    dimension = 'Supplier' if data.perspective == 'suppliers' else 'Material'
    _append(grid, [dimension, f'{dimension} code', 'MID count', 'Original MRs', 'Total samples', 'Resampled MRs',
                   'In progress MRs', f'Released {unit}', f'Final marked {unit} (badge)',
                   f'Accepted {unit}', f'Accepted FP {unit} (badge)', f'With deviation {unit}',
                   f'With deviation FP {unit} (badge)', f'Conditional {unit}',
                   f'Conditional FP {unit} (badge)', f'Rejected {unit}', f'Rejected FP {unit} (badge)'])
    quality = workbook.create_sheet('Quality chart values')
    _append(quality, [dimension, f'{dimension} code', 'Category', 'Chart order', 'Count', 'Count unit',
                      'Percentage basis column', 'Percentage basis value', 'Share',
                      'Cumulative count (Pareto)', 'Cumulative share (Pareto)'])
    categories = [('accepted', 'Accepted'), ('deviation', 'With deviation'),
                  ('conditional', 'Conditional'), ('rejected', 'Rejected'), ('pending', 'In progress')]
    for row in data.rows:
        _append(grid, [row.name, row.code, row.mid_count, row.total, row.samples, row.resampled, row.pending,
                       row.released, row.final_marked, row.accepted, row.accepted_first_pass,
                       row.deviation, row.deviation_first_pass, row.conditional, row.conditional_first_pass,
                       row.rejected, row.rejected_first_pass])
        grid.cell(grid.max_row, 8).fill = PatternFill('solid', fgColor='FFF8DF')
        grid.cell(grid.max_row, 9).fill = PatternFill('solid', fgColor='EDF5EF')
        denominator = row.total if data.basis == 'mr' else row.samples
        entries = [(label, row.sample_pending if key == 'pending' and data.basis == 'sampling'
                    else getattr(row, key)) for key, label in categories]
        if data.graph_type == 'pareto':
            entries.sort(key=lambda entry: -entry[1])
        cumulative = 0
        for index, (label, value) in enumerate(entries, 1):
            cumulative += value
            pareto = data.graph_type == 'pareto'
            _append(quality, [row.name, row.code, label, index, value, unit,
                             'Original MRs' if data.basis == 'mr' else 'Total samples', denominator,
                             value / denominator if denominator else None,
                             cumulative if pareto else None,
                             cumulative / denominator if pareto and denominator else None])
            for column in (9, 11):
                quality.cell(quality.max_row, column).number_format = '0.0%'
    metadata = workbook.create_sheet('Report basis')
    for values in [('Setting', 'Value'), ('Report', 'Displayed summary snapshot'),
                   ('Perspective', dimension), ('Counting basis', data.basis.upper()),
                   ('From (inclusive)', data.date_from.isoformat()), ('To (inclusive)', data.date_to.isoformat()),
                   ('Location scope', data.location_scope), ('Search filter', data.search),
                   ('Graph type', data.graph_type), ('Exported rows', len(data.rows)),
                   ('Exported at UTC', datetime.now(timezone.utc).isoformat()),
                   ('MID count', 'Distinct nonblank material identities in each row. Resamples share their original MID.'),
                   ('MR context', 'Original MRs, Resampled and In progress grid columns always count original MRs.'),
                   ('MR outcomes', 'Each MID uses the matching disposition on its latest sampled receipt. An unsampled resample retains the prior decision.'),
                   ('Sampling outcomes', 'In Sampling basis, Released through Rejected and their badges count individual samples using their own receipt state.'),
                   ('Final marked badge', 'MR: released MRs with a final sample on the latest receipt. Sampling: released individual samples marked final.'),
                   ('FP badges', 'MR: latest sampled receipt sequence 0. Sampling: individual samples on receipt sequence 0.'),
                   ('Percentage calculation', 'Category count / row percentage basis value. Percentages are numeric cells, displayed to one decimal place.'),
                   ('Cumulative share', 'Pareto only: running category count / row percentage basis value; categories ranked by descending count.'),
                   ('Date and location scope', {'mr':'MR receipt date', 'sample':'Sample creation date', 'event':'Event date'}[data.date_basis] + ' and original location select MRs. All sampling sequences are included.' ),
                   ('Data source', 'Values supplied from the displayed grid, including the active search. No fresh database query changes the snapshot.')]:
        _append(metadata, values)
    _format(grid, 'SummaryGrid')
    _format(quality, 'QualityValues')
    _format(metadata, 'ReportBasis')
    metadata.column_dimensions['B'].width = 110
    for row in metadata.iter_rows(min_row=2):
        row[1].alignment = Alignment(wrap_text=True, vertical='top')
        metadata.row_dimensions[row[0].row].height = 30
    output = BytesIO()
    workbook.save(output)
    output.seek(0)
    filename = f'FAIQMS-{data.perspective}-{data.basis}-{data.date_from}-{data.date_to}.xlsx'
    return StreamingResponse(output, media_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
                             headers={'Content-Disposition': f'attachment; filename="{filename}"', 'Cache-Control': 'no-store'})
