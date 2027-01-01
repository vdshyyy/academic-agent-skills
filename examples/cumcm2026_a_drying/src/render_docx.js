'use strict';

/**
 * Portable native-OMML Chinese academic Word (.docx) renderer.
 * Reads a structured JSON document specification produced by src/build_paper.py
 * and compiles a standards-compliant A4 Word document with:
 *   - Native Word OMML equations (temml -> MathML -> OMML, zero silent fallback)
 *   - Display equations using center/right tab stops (never polluting doc.tables)
 *   - Three-line academic tables (1.5pt top/bottom, 0.75pt header rule, cantSplit, tblHeader)
 *   - Tab-aligned three-line symbol listing (preserves Table 1-6 numbering for problem tables)
 *   - High-DPI embedded figures bound to captions via keepNext
 *   - Clean anonymous core properties
 */

const fs = require('fs');
const path = require('path');

function resolveSkillDir() {
  const candidates = [];
  if (process.env.OFFICE_WORD_SKILL_DIR) {
    candidates.push(process.env.OFFICE_WORD_SKILL_DIR);
  }
  candidates.push(path.resolve(__dirname, '..', '..', '..', 'skills', 'office-word'));
  const home = process.env.USERPROFILE || process.env.HOME || '';
  if (home) {
    candidates.push(path.join(home, '.agents', 'skills', 'office-word'));
  }
  for (const dir of candidates) {
    if (dir && fs.existsSync(path.join(dir, 'node_modules', 'docx'))) {
      return dir;
    }
  }
  throw new Error('Cannot locate office-word skill dependencies (docx, temml, fast-xml-parser).');
}

const SKILL_DIR = resolveSkillDir();
const SKILL_NODE_MODULES = path.join(SKILL_DIR, 'node_modules');
module.paths.unshift(SKILL_NODE_MODULES);

const {
  Document, Packer,
  Paragraph, TextRun, Math: DocxMath, MathRun,
  Table, TableRow, TableCell,
  Footer, PageNumber,
  AlignmentType, LineRuleType, HeadingLevel,
  BorderStyle, WidthType, VerticalAlign,
  PageBreak, ImageRun, TabStopType, TabStopPosition,
  ShadingType,
} = require('docx');
const temml = require('temml');
const { mathmlToDocxChildren } = require(path.join(SKILL_DIR, 'scripts', 'mathml-to-docx.js'));

// A4 geometry (DXA: 1 cm ≈ 566.93 DXA, 1 inch = 1440 DXA)
const PAGE_W = 11906;          // 21.0 cm
const PAGE_H = 16838;          // 29.7 cm
const MARGIN_TB = 1418;        // 2.5 cm
const MARGIN_LR = 1418;        // 2.5 cm
const CONTENT_W = PAGE_W - 2 * MARGIN_LR; // 9070 DXA (16.0 cm)

const THICK = { style: BorderStyle.SINGLE, size: 12, color: '000000' }; // 1.5 pt
const THIN  = { style: BorderStyle.SINGLE, size: 6,  color: '000000' }; // 0.75 pt
const NONE  = { style: BorderStyle.NONE,   size: 0,  color: 'FFFFFF' };

const FORMULA_ERRORS = [];

function renderLatexToMath(latex, displayMode = false, contextLabel = 'inline') {
  const cleaned = String(latex).trim();
  try {
    const mathml = temml.renderToString(cleaned, { displayMode, throwOnError: true });
    if (/<merror\b/i.test(mathml)) {
      throw new Error('Temml emitted <merror>');
    }
    const children = mathmlToDocxChildren(mathml);
    if (!children || !children.length) {
      throw new Error('mathmlToDocxChildren returned empty array');
    }
    return new DocxMath({ children });
  } catch (err) {
    FORMULA_ERRORS.push({ context: contextLabel, latex: cleaned, reason: err.message || String(err) });
    return new DocxMath({ children: [new MathRun(cleaned)] });
  }
}

function makeFont(eastAsia = '宋体', ascii = 'Times New Roman') {
  return { ascii, hAnsi: ascii, eastAsia, cs: ascii };
}

function makeRun(text, opts = {}) {
  const {
    size = 24,
    bold = false,
    italics = false,
    superScript = false,
    eastAsia = '宋体',
    ascii = 'Times New Roman',
    color,
  } = opts;
  const cfg = {
    text,
    size,
    bold,
    italics,
    superScript,
    font: makeFont(eastAsia, ascii),
  };
  if (color) cfg.color = color;
  return new TextRun(cfg);
}

/**
 * Parse inline text with:
 *   **bold**
 *   [1] / [1,2] / [1-3] superscript citations (when allowCitations=true)
 *   $...$ native Word OMML math
 */
function parseInline(text, baseOpts = {}) {
  const {
    size = 24,
    bold = false,
    eastAsia = '宋体',
    ascii = 'Times New Roman',
    allowCitations = true,
    color,
  } = baseOpts;

  const str = String(text ?? '');
  const children = [];
  const pattern = allowCitations
    ? /\*\*([^*]+)\*\*|\$([^$]+)\$|(\[\d+(?:[,\-–]\s*\d+)*\])/g
    : /\*\*([^*]+)\*\*|\$([^$]+)\$/g;

  let last = 0;
  let m;
  while ((m = pattern.exec(str)) !== null) {
    if (m.index > last) {
      children.push(makeRun(str.slice(last, m.index), { size, bold, eastAsia, ascii, color }));
    }
    if (m[1] !== undefined) {
      children.push(...parseInline(m[1], { size, bold: true, eastAsia, ascii, allowCitations, color }));
    } else if (m[2] !== undefined) {
      children.push(renderLatexToMath(m[2], false, 'inline'));
    } else if (allowCitations && m[3] !== undefined) {
      children.push(makeRun(m[3], { size, bold, eastAsia, ascii, superScript: true, color }));
    }
    last = m.index + m[0].length;
  }
  if (last < str.length) {
    children.push(makeRun(str.slice(last), { size, bold, eastAsia, ascii, color }));
  }
  if (!children.length) {
    children.push(makeRun('', { size, bold, eastAsia, ascii, color }));
  }
  return children;
}

function getPngDimensions(buf) {
  return {
    width: buf.readUInt32BE(16),
    height: buf.readUInt32BE(20),
  };
}

function buildBlock(item, baseDir) {
  const type = item.type;

  if (type === 'page_break') {
    return [new Paragraph({ children: [new PageBreak()] })];
  }

  if (type === 'title') {
    return [new Paragraph({
      alignment: AlignmentType.CENTER,
      indent: { firstLine: 0 },
      spacing: { before: 60, after: 200, line: 340, lineRule: LineRuleType.AUTO },
      children: [makeRun(item.text, { size: 36, bold: true, eastAsia: '黑体' })],
    })];
  }

  if (type === 'abstract_heading') {
    return [new Paragraph({
      alignment: AlignmentType.CENTER,
      indent: { firstLine: 0 },
      keepNext: true,
      spacing: { before: 100, after: 120, line: 300, lineRule: LineRuleType.AUTO },
      children: [makeRun(item.text || '摘 要', { size: 28, bold: true, eastAsia: '黑体' })],
    })];
  }

  if (type === 'keywords') {
    return [new Paragraph({
      alignment: AlignmentType.BOTH,
      indent: { firstLine: 0 },
      spacing: { before: 80, after: 60, line: 270, lineRule: LineRuleType.AUTO },
      children: [
        makeRun('关键词：', { size: 24, bold: true, eastAsia: '黑体' }),
        ...parseInline(item.text, { size: 24, allowCitations: false }),
      ],
    })];
  }

  if (type === 'h1') {
    return [new Paragraph({
      heading: HeadingLevel.HEADING_1,
      alignment: AlignmentType.LEFT,
      indent: { firstLine: 0 },
      keepNext: true,
      pageBreakBefore: Boolean(item.pageBreakBefore),
      spacing: { before: 240, after: 120, line: 300, lineRule: LineRuleType.AUTO },
      children: parseInline(item.text, { size: 30, bold: true, eastAsia: '黑体', allowCitations: false }),
    })];
  }

  if (type === 'h2') {
    return [new Paragraph({
      heading: HeadingLevel.HEADING_2,
      alignment: AlignmentType.LEFT,
      indent: { firstLine: 0 },
      keepNext: true,
      spacing: { before: 180, after: 80, line: 300, lineRule: LineRuleType.AUTO },
      children: parseInline(item.text, { size: 26, bold: true, eastAsia: '黑体', allowCitations: false }),
    })];
  }

  if (type === 'h3') {
    return [new Paragraph({
      heading: HeadingLevel.HEADING_3,
      alignment: AlignmentType.LEFT,
      indent: { firstLine: 0 },
      keepNext: true,
      spacing: { before: 120, after: 60, line: 300, lineRule: LineRuleType.AUTO },
      children: parseInline(item.text, { size: 24, bold: true, eastAsia: '黑体', allowCitations: false }),
    })];
  }

  if (type === 'p') {
    const firstLine = item.indent === false ? 0 : 480;
    const lineVal = item.compact ? 268 : 300;
    const afterVal = item.compact ? 36 : 60;
    return [new Paragraph({
      alignment: AlignmentType.BOTH,
      indent: { firstLine },
      spacing: { before: 0, after: afterVal, line: lineVal, lineRule: LineRuleType.AUTO },
      children: parseInline(item.text, { size: 24, allowCitations: item.allowCitations !== false }),
    })];
  }

  if (type === 'bullet') {
    return [new Paragraph({
      alignment: item.alignLeft ? AlignmentType.LEFT : AlignmentType.BOTH,
      indent: { left: 480, hanging: 240 },
      spacing: { before: 0, after: 50, line: 300, lineRule: LineRuleType.AUTO },
      children: [
        makeRun('•  ', { size: 24, bold: true, eastAsia: '宋体' }),
        ...parseInline(item.text, { size: 24, allowCitations: true }),
      ],
    })];
  }

  if (type === 'equation') {
    const mathObj = renderLatexToMath(item.latex, true, `eq(${item.number || ''})`);
    const children = [
      new TextRun({ text: '\t', size: 24 }),
      mathObj,
    ];
    if (item.number !== undefined && item.number !== null && String(item.number).trim() !== '') {
      children.push(new TextRun({ text: '\t', size: 24 }));
      children.push(makeRun(`(${item.number})`, { size: 22, eastAsia: '宋体', ascii: 'Times New Roman' }));
    }
    return [new Paragraph({
      alignment: AlignmentType.LEFT,
      indent: { firstLine: 0 },
      tabStops: [
        { type: TabStopType.CENTER, position: globalThis.Math.floor(CONTENT_W / 2) },
        { type: TabStopType.RIGHT, position: CONTENT_W },
      ],
      spacing: { before: 80, after: 80, line: 280, lineRule: LineRuleType.AUTO },
      children,
    })];
  }

  if (type === 'symbol_list') {
    // Tab-aligned 3-column academic three-line block (no w:tbl, preserves Table 1-6 numbering)
    const out = [];
    const tabStops = [
      { type: TabStopType.LEFT, position: 1850 },
      { type: TabStopType.LEFT, position: 6750 },
    ];
    // Header row
    out.push(new Paragraph({
      alignment: AlignmentType.LEFT,
      indent: { firstLine: 0 },
      keepNext: true,
      tabStops,
      border: {
        top: { style: BorderStyle.SINGLE, size: 12, color: '000000', space: 4 },
        bottom: { style: BorderStyle.SINGLE, size: 6, color: '000000', space: 4 },
      },
      spacing: { before: 100, after: 40, line: 270, lineRule: LineRuleType.AUTO },
      children: [
        makeRun('符号', { size: 21, bold: true, eastAsia: '黑体' }),
        makeRun('\t含义与物理说明', { size: 21, bold: true, eastAsia: '黑体' }),
        makeRun('\t单位', { size: 21, bold: true, eastAsia: '黑体' }),
      ],
    }));

    const rows = item.rows || [];
    rows.forEach((r, idx) => {
      const isLast = idx === rows.length - 1;
      const pCfg = {
        alignment: AlignmentType.LEFT,
        indent: { firstLine: 0 },
        keepNext: !isLast && idx < 2,
        tabStops,
        spacing: { before: 20, after: isLast ? 100 : 20, line: 265, lineRule: LineRuleType.AUTO },
        children: [
          ...parseInline(r[0], { size: 20, allowCitations: false }),
          makeRun('\t', { size: 20 }),
          ...parseInline(r[1], { size: 20, allowCitations: false }),
          makeRun('\t', { size: 20 }),
          ...parseInline(r[2], { size: 20, allowCitations: false }),
        ],
      };
      if (isLast) {
        pCfg.border = {
          bottom: { style: BorderStyle.SINGLE, size: 12, color: '000000', space: 4 },
        };
      }
      out.push(new Paragraph(pCfg));
    });
    return out;
  }

  if (type === 'table') {
    const out = [];
    if (item.caption) {
      out.push(new Paragraph({
        alignment: AlignmentType.CENTER,
        indent: { firstLine: 0 },
        keepNext: true,
        spacing: { before: 140, after: 60, line: 260, lineRule: LineRuleType.AUTO },
        children: parseInline(item.caption, { size: 21, bold: true, eastAsia: '黑体', allowCitations: false }),
      }));
    }

    const headers = item.headers || [];
    const rows = item.rows || [];
    const ncols = headers.length;
    const colWidths = item.colWidths
      ? item.colWidths
      : Array.from({ length: ncols }, (_, idx) =>
          idx === ncols - 1
            ? CONTENT_W - globalThis.Math.floor(CONTENT_W / ncols) * (ncols - 1)
            : globalThis.Math.floor(CONTENT_W / ncols)
        );
    const fontSize = item.fontSize || 19; // ~9.5pt

    const buildCell = (txt, colIdx, isHeader, isLastRow) => {
      const alignStr = (item.colAligns && item.colAligns[colIdx]) || 'center';
      const align = alignStr === 'left'
        ? AlignmentType.LEFT
        : (alignStr === 'right' ? AlignmentType.RIGHT : AlignmentType.CENTER);
      const cellCfg = {
        width: { size: colWidths[colIdx], type: WidthType.DXA },
        verticalAlign: VerticalAlign.CENTER,
        margins: { top: 45, bottom: 45, left: 65, right: 65 },
        borders: {
          top: isHeader ? THICK : NONE,
          bottom: isHeader ? THIN : (isLastRow ? THICK : NONE),
          left: NONE,
          right: NONE,
        },
        children: [new Paragraph({
          alignment: align,
          indent: { firstLine: 0 },
          spacing: { before: 0, after: 0, line: 230, lineRule: LineRuleType.AUTO },
          children: parseInline(txt, {
            size: fontSize,
            bold: isHeader,
            eastAsia: isHeader ? '黑体' : '宋体',
            allowCitations: false,
          }),
        })],
      };
      return new TableCell(cellCfg);
    };

    const tblRows = [];
    tblRows.push(new TableRow({
      tableHeader: true,
      cantSplit: true,
      children: headers.map((h, ci) => buildCell(h, ci, true, false)),
    }));
    rows.forEach((r, ri) => {
      const isLast = ri === rows.length - 1;
      tblRows.push(new TableRow({
        cantSplit: true,
        children: r.map((v, ci) => buildCell(v, ci, false, isLast)),
      }));
    });

    out.push(new Table({
      width: { size: CONTENT_W, type: WidthType.DXA },
      columnWidths: colWidths,
      alignment: AlignmentType.CENTER,
      borders: {
        top: THICK,
        bottom: THICK,
        left: NONE,
        right: NONE,
        insideHorizontal: NONE,
        insideVertical: NONE,
      },
      rows: tblRows,
    }));

    if (item.note) {
      out.push(new Paragraph({
        alignment: AlignmentType.BOTH,
        indent: { firstLine: 0 },
        keepLines: true,
        spacing: { before: 45, after: 100, line: 240, lineRule: LineRuleType.AUTO },
        children: parseInline(item.note, { size: 18, eastAsia: '宋体', allowCitations: false }),
      }));
    } else {
      out.push(new Paragraph({
        spacing: { before: 0, after: 60 },
        children: [],
      }));
    }
    return out;
  }

  if (type === 'figure') {
    const imgPath = path.isAbsolute(item.path) ? item.path : path.resolve(baseDir, item.path);
    const data = fs.readFileSync(imgPath);
    const { width, height } = getPngDimensions(data);
    // 1 cm ≈ 37.795 px at 96 dpi (docx ImageRun uses px at 96 dpi)
    const maxWpx = (item.widthCm || 14.2) * 37.795;
    const maxHpx = (item.maxHeightCm || 10.0) * 37.795;
    const scale = globalThis.Math.min(maxWpx / width, maxHpx / height, 1.0);
    const targetW = globalThis.Math.round(width * scale);
    const targetH = globalThis.Math.round(height * scale);

    const out = [
      new Paragraph({
        alignment: AlignmentType.CENTER,
        indent: { firstLine: 0 },
        keepNext: true,
        spacing: { before: 120, after: 40 },
        children: [new ImageRun({
          type: 'png',
          data,
          transformation: { width: targetW, height: targetH },
          altText: {
            title: path.basename(imgPath),
            description: item.caption || path.basename(imgPath),
            name: path.basename(imgPath),
          },
        })],
      }),
    ];
    if (item.caption) {
      out.push(new Paragraph({
        alignment: AlignmentType.CENTER,
        indent: { firstLine: 0 },
        spacing: { before: 20, after: 120, line: 250, lineRule: LineRuleType.AUTO },
        children: parseInline(item.caption, { size: 21, bold: true, eastAsia: '黑体', allowCitations: false }),
      }));
    }
    return out;
  }

  if (type === 'ref_heading') {
    return [new Paragraph({
      heading: HeadingLevel.HEADING_1,
      alignment: AlignmentType.LEFT,
      indent: { firstLine: 0 },
      keepNext: true,
      pageBreakBefore: Boolean(item.pageBreakBefore),
      spacing: { before: 240, after: 120, line: 300, lineRule: LineRuleType.AUTO },
      children: [makeRun('参考文献', { size: 30, bold: true, eastAsia: '黑体' })],
    })];
  }

  if (type === 'ref_item') {
    return [new Paragraph({
      alignment: AlignmentType.BOTH,
      indent: { left: 420, hanging: 420 },
      spacing: { before: 0, after: 45, line: 260, lineRule: LineRuleType.AUTO },
      children: parseInline(item.text, { size: 21, eastAsia: '宋体', allowCitations: false }),
    })];
  }

  throw new Error(`Unknown block type: ${type}`);
}

async function main() {
  const args = process.argv.slice(2);
  if (args.length < 2) {
    console.error('Usage: node render_docx.js <spec.json> <output.docx>');
    process.exit(1);
  }
  const specPath = path.resolve(args[0]);
  const outPath = path.resolve(args[1]);
  const spec = JSON.parse(fs.readFileSync(specPath, 'utf8'));
  const baseDir = path.dirname(specPath);

  const children = [];
  for (const item of spec.blocks) {
    children.push(...buildBlock(item, baseDir));
  }

  if (FORMULA_ERRORS.length > 0) {
    console.error(`[render_docx.js] ABORT: ${FORMULA_ERRORS.length} OMML formula parse error(s):`);
    for (const err of FORMULA_ERRORS) {
      console.error(`  - (${err.context}) ${err.latex} => ${err.reason}`);
    }
    process.exit(2);
  }

  const doc = new Document({
    creator: '',
    lastModifiedBy: '',
    title: '',
    subject: '',
    keywords: '',
    description: '',
    styles: {
      default: {
        document: {
          run: {
            size: 24,
            font: makeFont('宋体', 'Times New Roman'),
          },
          paragraph: {
            spacing: { line: 300, lineRule: LineRuleType.AUTO },
          },
        },
      },
    },
    sections: [
      {
        properties: {
          page: {
            size: { width: PAGE_W, height: PAGE_H },
            margin: { top: MARGIN_TB, bottom: MARGIN_TB, left: MARGIN_LR, right: MARGIN_LR },
          },
        },
        footers: {
          default: new Footer({
            children: [
              new Paragraph({
                alignment: AlignmentType.CENTER,
                indent: { firstLine: 0 },
                children: [
                  new TextRun({
                    children: [PageNumber.CURRENT],
                    size: 20,
                    font: makeFont('宋体', 'Times New Roman'),
                  }),
                ],
              }),
            ],
          }),
        },
        children,
      },
    ],
  });

  const buffer = await Packer.toBuffer(doc);
  fs.mkdirSync(path.dirname(outPath), { recursive: true });
  fs.writeFileSync(outPath, buffer);
  console.log(`[render_docx.js] Wrote ${outPath} (${buffer.length} bytes, 0 formula errors)`);
}

main().catch((err) => {
  console.error(err);
  process.exit(1);
});
