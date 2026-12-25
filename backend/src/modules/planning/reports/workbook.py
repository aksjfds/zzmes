"""Write typed XLSX rows into a ZIP with bounded in-memory storage."""

import re
from collections.abc import Iterable, Sequence
from contextlib import ExitStack
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from math import ceil
from tempfile import SpooledTemporaryFile
from typing import BinaryIO
from unicodedata import east_asian_width
from xml.sax.saxutils import escape, quoteattr
from zipfile import ZIP_DEFLATED, ZipFile

from modules.errors import DomainError

MAIN_NS = 'http://schemas.openxmlformats.org/spreadsheetml/2006/main'
REL_NS = 'http://schemas.openxmlformats.org/officeDocument/2006/relationships'
CellValue = str | int | Decimal | date | None


@dataclass(frozen=True)
class ReportColumn:
    title: str
    width: int
    kind: str = 'text'


@dataclass(frozen=True)
class ReportSheet:
    name: str
    columns: tuple[ReportColumn, ...]
    rows: Iterable[Sequence[CellValue]]


def column_name(number: int) -> str:
    result = ''
    while number:
        number, remainder = divmod(number - 1, 26)
        result = chr(65 + remainder) + result
    return result


def excel_text(value: str) -> str:
    if len(value.encode('utf-16-le', errors='surrogatepass')) // 2 > 32767:
        raise DomainError('report_cell_limit', '报表文字超出Excel单元格长度上限，请缩小筛选范围')
    value = re.sub(r'_x[0-9a-fA-F]{4}_', lambda match: '_x005F_' + match[0][1:], value)
    value = re.sub(r'[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff\ufffe\uffff]',
        lambda match: f'_x{ord(match[0]):04X}_', value)
    return escape(value)


def cell_xml(reference: str, value: CellValue, kind='text', style=None) -> str:
    if value is None:
        return f'<c r="{reference}" s="0"/>'
    if isinstance(value, date) and value.year >= 1900:
        value = (value - date(1899, 12, 31)).days + (value >= date(1900, 3, 1))
        kind = 'date'
    elif isinstance(value, date):
        value = value.isoformat()
    if isinstance(value, (int, Decimal)) and abs(value) < 10**15:
        index = style if style is not None else {'date': 4, 'percent': 5}.get(kind, 6)
        return f'<c r="{reference}" s="{index}"><v>{value}</v></c>'
    index = style if style is not None else 0
    return f'<c r="{reference}" s="{index}" t="inlineStr"><is><t xml:space="preserve">{excel_text(str(value))}</t></is></c>'


def row_height(values, columns):
    lines = 1
    for value, column in zip(values, columns, strict=True):
        if isinstance(value, (int, Decimal)) and abs(value) >= 10**15:
            value = str(value)
        if not isinstance(value, str):
            continue
        for line in value.split('\n'):
            width = sum(2 if east_asian_width(char) in {'W', 'F'} else 1 for char in line)
            lines = max(lines, ceil(width / max(column.width - 2, 1)))
    return min(409, max(22, lines * 15 + 6))


def write_sheet(archive, path, sheet, subtitle):
    last_column = column_name(len(sheet.columns))
    with archive.open(path, 'w') as stream:
        def write(text):
            stream.write(text.encode('utf-8'))

        write(f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><worksheet xmlns="{MAIN_NS}">')
        write('<sheetPr><pageSetUpPr fitToPage="1"/></sheetPr><sheetViews><sheetView workbookViewId="0" showGridLines="0"><pane ySplit="4" topLeftCell="A5" activePane="bottomLeft" state="frozen"/><selection pane="bottomLeft" activeCell="A5" sqref="A5"/></sheetView></sheetViews>')
        write('<sheetFormatPr defaultRowHeight="22"/><cols>')
        for index, column in enumerate(sheet.columns, 1):
            write(f'<col min="{index}" max="{index}" width="{column.width}" customWidth="1"/>')
        write('</cols><sheetData>')
        write(f'<row r="1" ht="32" customHeight="1">{cell_xml("A1", sheet.name, style=1)}</row>')
        subtitle_height = max(28, row_height((subtitle,), (ReportColumn('', sum(column.width for column in sheet.columns)),)))
        write(f'<row r="2" ht="{subtitle_height}" customHeight="1">{cell_xml("A2", subtitle, style=2)}</row><row r="3" ht="8" customHeight="1"/>')
        header = ''.join(cell_xml(f'{column_name(index)}4', column.title, style=3) for index, column in enumerate(sheet.columns, 1))
        write(f'<row r="4" ht="26" customHeight="1">{header}</row>')
        last_row = 4
        for last_row, values in enumerate(sheet.rows, 5):
            if last_row > 1048576:
                raise DomainError('report_row_limit', '报表超出Excel工作表行数上限，请缩小筛选范围')
            if len(values) != len(sheet.columns):
                raise ValueError('Report row does not match its columns')
            cells = ''.join(cell_xml(f'{column_name(index)}{last_row}', value, column.kind)
                for index, (value, column) in enumerate(zip(values, sheet.columns, strict=True), 1))
            write(f'<row r="{last_row}" ht="{row_height(values, sheet.columns)}" customHeight="1">{cells}</row>')
        write(f'</sheetData><autoFilter ref="A4:{last_column}{last_row}"/>')
        write(f'<mergeCells count="2"><mergeCell ref="A1:{last_column}1"/><mergeCell ref="A2:{last_column}2"/></mergeCells>')
        write('<printOptions horizontalCentered="1"/><pageMargins left="0.25" right="0.25" top="0.5" bottom="0.5" header="0.2" footer="0.2"/><pageSetup orientation="landscape" paperSize="9" fitToWidth="1" fitToHeight="0"/></worksheet>')


STYLES = f'''<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<styleSheet xmlns="{MAIN_NS}">
<numFmts count="2"><numFmt numFmtId="164" formatCode="yyyy-mm-dd"/><numFmt numFmtId="165" formatCode="0.0%"/></numFmts>
<fonts count="3"><font><sz val="11"/><color rgb="FF0F172A"/><name val="Calibri"/></font><font><b/><sz val="18"/><color rgb="FFFFFFFF"/><name val="Calibri"/></font><font><b/><sz val="11"/><color rgb="FFFFFFFF"/><name val="Calibri"/></font></fonts>
<fills count="4"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill><fill><patternFill patternType="solid"><fgColor rgb="FF1E40AF"/><bgColor indexed="64"/></patternFill></fill><fill><patternFill patternType="solid"><fgColor rgb="FFF1F5F9"/><bgColor indexed="64"/></patternFill></fill></fills>
<borders count="2"><border><left/><right/><top/><bottom/><diagonal/></border><border><left/><right/><top/><bottom style="hair"><color rgb="FFE5E7EB"/></bottom><diagonal/></border></borders>
<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>
<cellXfs count="7">
<xf numFmtId="0" fontId="0" fillId="0" borderId="1" xfId="0" applyAlignment="1"><alignment vertical="center" wrapText="1"/></xf>
<xf numFmtId="0" fontId="1" fillId="2" borderId="0" xfId="0" applyAlignment="1"><alignment vertical="center"/></xf>
<xf numFmtId="0" fontId="0" fillId="3" borderId="0" xfId="0" applyAlignment="1"><alignment vertical="center" wrapText="1"/></xf>
<xf numFmtId="0" fontId="2" fillId="2" borderId="1" xfId="0" applyAlignment="1"><alignment vertical="center" wrapText="1"/></xf>
<xf numFmtId="164" fontId="0" fillId="0" borderId="1" xfId="0" applyNumberFormat="1" applyAlignment="1"><alignment vertical="center" horizontal="center"/></xf>
<xf numFmtId="165" fontId="0" fillId="0" borderId="1" xfId="0" applyNumberFormat="1" applyAlignment="1"><alignment vertical="center" horizontal="right"/></xf>
<xf numFmtId="0" fontId="0" fillId="0" borderId="1" xfId="0" applyAlignment="1"><alignment vertical="center" horizontal="right"/></xf>
</cellXfs><cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles>
</styleSheet>'''


def build_workbook(sheets: Sequence[ReportSheet], subtitle: str) -> BinaryIO:
    with ExitStack() as stack:
        buffer = stack.enter_context(SpooledTemporaryFile(max_size=8 * 1024 * 1024))
        with ZipFile(buffer, 'w', compression=ZIP_DEFLATED) as archive:
            write_workbook(archive, sheets, subtitle)
        buffer.seek(0)
        stack.pop_all()
        return buffer


def write_workbook(archive: ZipFile, sheets: Sequence[ReportSheet], subtitle: str) -> None:
    archive.writestr('_rels/.rels', f'<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="{REL_NS}/officeDocument" Target="xl/workbook.xml"/></Relationships>')
    archive.writestr('xl/styles.xml', STYLES)
    names = ''.join(f'<sheet name={quoteattr(sheet.name)} sheetId="{index}" r:id="rId{index}"/>' for index, sheet in enumerate(sheets, 1))
    archive.writestr('xl/workbook.xml', f'<workbook xmlns="{MAIN_NS}" xmlns:r="{REL_NS}"><bookViews><workbookView/></bookViews><sheets>{names}</sheets></workbook>')
    relationships = ''.join(f'<Relationship Id="rId{index}" Type="{REL_NS}/worksheet" Target="worksheets/sheet{index}.xml"/>' for index in range(1, len(sheets) + 1))
    archive.writestr('xl/_rels/workbook.xml.rels', f'<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">{relationships}<Relationship Id="styles" Type="{REL_NS}/styles" Target="styles.xml"/></Relationships>')
    overrides = ''.join(f'<Override PartName="/xl/worksheets/sheet{index}.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>' for index in range(1, len(sheets) + 1))
    archive.writestr('[Content_Types].xml', f'<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/><Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>{overrides}</Types>')
    for index, sheet in enumerate(sheets, 1):
        write_sheet(archive, f'xl/worksheets/sheet{index}.xml', sheet, subtitle)
