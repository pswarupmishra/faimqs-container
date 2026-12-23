"""Shared Excel layout and group selection for MID-grain reports."""
from io import BytesIO
from fastapi import HTTPException
from fastapi.responses import StreamingResponse
from openpyxl.styles import Font, PatternFill, Alignment
from openpyxl.utils import get_column_letter


def visible_groups(report, payload):
    """Keep the displayed order, deduplicate, and never export out-of-scope rows."""
    selected = payload.get("groups")
    if not isinstance(selected, list) or any(
        not isinstance(g, list) or len(g) != 3 or not all(isinstance(x, str) for x in g)
        for g in selected
    ):
        raise HTTPException(400, "Invalid visible groups")
    lookup = {
        (r["date"].isoformat(), r["supplier_id"], r["material_id"]): r
        for r in report["rows"]
    }
    return [lookup[key] for key in dict.fromkeys(tuple(g) for g in selected) if key in lookup]


def style_report_grid(ws):
    """Worklist presentation: a flat filterable header, three frozen dimensions."""
    for cell in ws[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="24456B")
        cell.alignment = Alignment(vertical="center", wrap_text=True)
    ws.row_dimensions[1].height = 42
    for i in range(1, ws.max_column + 1):
        ws.column_dimensions[get_column_letter(i)].width = 32 if i <= 3 else 25
    for row in ws.iter_rows(min_row=2, max_row=ws.max_row):
        if not row or row[0].row == 1:
            continue
        row[0].number_format = "dd mmm yyyy"
        # Master names are literal text, never user-controlled spreadsheet formulas.
        for cell in row[1:3]:
            cell.data_type = "s"
    ws.freeze_panes = "D2"
    ws.auto_filter.ref = ws.dimensions


def report_scope_sheet(wb, entries):
    notes = wb.create_sheet("Report scope")
    for key, value in entries:
        notes.append([key, value])
        if isinstance(value, str):
            notes.cell(notes.max_row, 2).data_type = "s"
    notes.column_dimensions["A"].width = 35
    notes.column_dimensions["B"].width = 70
    return notes


def workbook_response(wb, filename):
    output = BytesIO()
    wb.save(output)
    output.seek(0)
    return StreamingResponse(output, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'})
