import { ElMessage } from 'element-plus'

// 预览页只需单张、小型工作表。用 ZIP 存储模式打包 OOXML，不请求业务接口。
const mime = 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
const main = 'http://schemas.openxmlformats.org/spreadsheetml/2006/main'
const rel = 'http://schemas.openxmlformats.org/officeDocument/2006/relationships'
const packageRel = 'http://schemas.openxmlformats.org/package/2006/relationships'
const xml = (text: string) => text.replaceAll('&', '&amp;').replaceAll('<', '&lt;').replaceAll('>', '&gt;').replaceAll('"', '&quot;')

function zip(files: Record<string, string>) {
  const encoder = new TextEncoder()
  const entries: Blob[] = []
  const directory: Blob[] = []
  let offset = 0
  for (const [path, content] of Object.entries(files)) {
    const name = encoder.encode(path)
    const data = encoder.encode(content)
    let crc = -1
    for (const byte of data) {
      crc ^= byte
      for (let i = 0; i < 8; i++) crc = (crc >>> 1) ^ ((crc & 1) ? 0xedb88320 : 0)
    }
    // 本地文件头和中央目录共用版本、时间、CRC、长度等字段。
    const header = new DataView(new ArrayBuffer(30))
    header.setUint32(0, 0x04034b50, true)
    header.setUint16(4, 20, true)
    header.setUint16(12, 0x21, true)
    header.setUint32(14, ~crc, true)
    header.setUint32(18, data.length, true)
    header.setUint32(22, data.length, true)
    header.setUint16(26, name.length, true)
    const entry = new Blob([header.buffer, name, data])
    entries.push(entry)
    const record = new DataView(new ArrayBuffer(46))
    record.setUint32(0, 0x02014b50, true)
    record.setUint16(4, 20, true)
    new Uint8Array(record.buffer, 6, 26).set(new Uint8Array(header.buffer, 4))
    record.setUint32(42, offset, true)
    directory.push(new Blob([record.buffer, name]))
    offset += entry.size
  }
  const index = new Blob(directory)
  const end = new DataView(new ArrayBuffer(22))
  end.setUint32(0, 0x06054b50, true)
  end.setUint16(8, entries.length, true)
  end.setUint16(10, entries.length, true)
  end.setUint32(12, index.size, true)
  end.setUint32(16, offset, true)
  return new Blob([...entries, index, end.buffer], { type: mime })
}

const styles = `<styleSheet xmlns="${main}">
  <fonts count="2"><font><sz val="11"/><name val="Calibri"/></font><font><b/><sz val="11"/><name val="Calibri"/></font></fonts>
  <fills count="2"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill></fills>
  <borders count="1"><border/></borders>
  <cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>
  <cellXfs count="4">${[0, 1, 2, 3].map(i =>
    `<xf xfId="0" fontId="${i % 2}" fillId="0" borderId="0" numFmtId="${i >= 2 ? 2 : 0}" applyFont="1" applyNumberFormat="1"/>`).join('')}</cellXfs>
  <cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles>
</styleSheet>`

type SheetRow = (string | number)[]
type SampleExport = {
  title: string; filename: string; columns: string[]; lines: SheetRow[]
  widths?: number[]; prefix?: SheetRow[]; footer?: SheetRow[]; total?: boolean
}

function sampleWorkbook({ title, columns, lines, prefix = [], footer = [], widths, total }: SampleExport) {
  const data = [...prefix, columns, ...lines, ...footer]
  widths ??= Array.from({ length: Math.max(...data.map(row => row.length)) }, (_, j) =>
    Math.max(13, ...data.map(row => String(row[j] ?? '').replace(/[^\x00-\x7f]/g, 'xx').length + 4)))
  const cols = widths.map((width, i) => `<col min="${i + 1}" max="${i + 1}" width="${width}" customWidth="1"/>`).join('')
  const body = data.map((row, i) => {
    const bold = i === 0 || i === prefix.length || (total && i === data.length - 1) ? 1 : 0
    const cells = row.map((value, j) => {
      if (typeof value === 'number') {
        const style = bold + (['单价', '时薪', '金额'].includes(columns[j]!) ? 2 : 0)
        return `<c s="${style}"><v>${value}</v></c>`
      }
      return `<c s="${bold}" t="inlineStr"><is><t>${xml(value.replaceAll('\n', ' · '))}</t></is></c>`
    })
    return `<row r="${i + 1}">${cells.join('')}</row>`
  }).join('')
  return zip({
    '[Content_Types].xml': `<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
      <Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
      <Default Extension="xml" ContentType="application/xml"/>
      <Override PartName="/xl/workbook.xml" ContentType="${mime}.main+xml"/>
      <Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>
      <Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>
    </Types>`,
    '_rels/.rels': `<Relationships xmlns="${packageRel}"><Relationship Id="rId1" Type="${rel}/officeDocument" Target="xl/workbook.xml"/></Relationships>`,
    'xl/workbook.xml': `<workbook xmlns="${main}" xmlns:r="${rel}"><sheets><sheet name="${xml(title)}" sheetId="1" r:id="rId1"/></sheets></workbook>`,
    'xl/_rels/workbook.xml.rels': `<Relationships xmlns="${packageRel}">
      <Relationship Id="rId1" Type="${rel}/worksheet" Target="worksheets/sheet1.xml"/>
      <Relationship Id="rId2" Type="${rel}/styles" Target="styles.xml"/>
    </Relationships>`,
    'xl/styles.xml': styles,
    'xl/worksheets/sheet1.xml': `<worksheet xmlns="${main}"><sheetViews><sheetView workbookViewId="0"><pane ySplit="${prefix.length + 1}" topLeftCell="A${prefix.length + 2}" activePane="bottomLeft" state="frozen"/></sheetView></sheetViews><cols>${cols}</cols><sheetData>${body}</sheetData></worksheet>`,
  })
}

export function downloadSample(options: SampleExport) {
  try {
    const url = URL.createObjectURL(sampleWorkbook(options))
    const link = document.createElement('a')
    link.href = url
    link.download = options.filename.replace(/[\\/:*?"<>|]/g, '-') + '-模拟.xlsx'
    document.body.append(link)
    try {
      link.click()
      ElMessage.success('文件下载已开始')
    } finally {
      link.remove()
      window.setTimeout(() => URL.revokeObjectURL(url), 1000)
    }
  } catch {
    ElMessage.error('导出失败，请重试')
  }
}
