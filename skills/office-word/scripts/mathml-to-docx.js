/**
 * mathml-to-docx.js - Convert MathML to docx Math components
 * Based on vace/markdown-docx (MIT License)
 */

'use strict';

const {
  MathRun, MathFraction, MathRadical, MathSuperScript, MathSubScript,
  MathSubSuperScript, MathSum, MathIntegral, XmlComponent,
} = require('docx');
const { XMLParser } = require('fast-xml-parser');

let LO_COMPAT = false;

// ─────────────────────────────────────────────────────────────────────────────
// OMML Matrix helpers
// ─────────────────────────────────────────────────────────────────────────────

class MathMatrixElement extends XmlComponent {
  constructor(children) {
    super('m:e');
    for (const child of children) this.root.push(child);
  }
}

class MathMatrixRow extends XmlComponent {
  constructor(cells) {
    super('m:mr');
    for (const cell of cells) this.root.push(new MathMatrixElement(cell));
  }
}

class MathMatrix extends XmlComponent {
  constructor(rows) {
    super('m:m');
    for (const row of rows) this.root.push(new MathMatrixRow(row));
  }
}

class MathNoBarFraction extends XmlComponent {
  constructor(numChildren, denChildren) {
    super('m:f');
    const fPr = new XmlComponent('m:fPr');
    const fType = new XmlComponent('m:type');
    fType.root.push({ _attr: { 'm:val': 'noBar' } });
    fPr.root.push(fType);
    this.root.push(fPr);
    const numEl = new XmlComponent('m:num');
    for (const c of numChildren) numEl.root.push(c);
    const denEl = new XmlComponent('m:den');
    for (const c of denChildren) denEl.root.push(c);
    this.root.push(numEl);
    this.root.push(denEl);
  }
}

class MathAccent extends XmlComponent {
  constructor(accentChar, baseChildren) {
    super('m:acc');
    const accPr = new XmlComponent('m:accPr');
    const chr = new XmlComponent('m:chr');
    chr.root.push({ _attr: { 'm:val': accentChar } });
    accPr.root.push(chr);
    this.root.push(accPr);
    this.root.push(new MathMatrixElement(baseChildren));
  }
}

// Map ASCII/spacing accent chars from Temml MathML <mover> to combining marks for Word OMML <m:acc>
const ACCENT_MAP = {
  '^': '\u0302', 'ˆ': '\u0302', '\u02c6': '\u0302', '\u0302': '\u0302',
  '~': '\u0303', '˜': '\u0303', '\u02dc': '\u0303', '\u0303': '\u0303',
  '¯': '\u0304', 'ˉ': '\u0304', '‾': '\u0304', '−': '\u0304', '-': '\u0304', '\u0304': '\u0304',
  '˙': '\u0307', '·': '\u0307', '.': '\u0307', '\u0307': '\u0307',
  '¨': '\u0308', '\u0308': '\u0308',
  '→': '\u20d7', '\u20d7': '\u20d7',
  'ˇ': '\u030c', '\u030c': '\u030c',
  '˘': '\u0306', '\u0306': '\u0306',
  '´': '\u0301', '\u0301': '\u0301',
  '`': '\u0300', '\u0300': '\u0300',
};

// ─────────────────────────────────────────────────────────────────────────────
// Main conversion function
// ─────────────────────────────────────────────────────────────────────────────

function mathmlToDocxChildren(mathml, opts) {
  const parser = new XMLParser({
    ignoreAttributes: false,
    attributeNamePrefix: '',
    textNodeName: 'text',
    preserveOrder: true,
    trimValues: false,
  });
  const json = parser.parse(mathml);
  const mathNode = findFirst(json, 'math');
  LO_COMPAT = !!(opts && opts.libreOfficeCompat);

  if (!mathNode) return [];
  // CRITICAL: Only unwrap a DIRECT <semantics> child; NEVER recursively search for <mrow>
  // (otherwise <math><msub><mi>y</mi><mrow>1:t</mrow></msub></math> drops <msub> and <mi>y</mi>!).
  const topKids = childrenOf(mathNode);
  const directSem = topKids.find((n) => tagName(n) === 'semantics');
  if (directSem) {
    const semKids = childrenOf(directSem).filter((n) => tagName(n) !== 'annotation' && tagName(n) !== 'annotation-xml');
    return walkChildren(semKids);
  }
  return walkChildren(topKids);
}

// ─────────────────────────────────────────────────────────────────────────────
// Walk children
// ─────────────────────────────────────────────────────────────────────────────

function walkChildren(nodes) {
  let out = [];
  for (let i = 0; i < nodes.length; i++) {
    const n = nodes[i];
    out = out.concat(walkNode(n));
  }
  return out;
}

// ─────────────────────────────────────────────────────────────────────────────
// Walk single node
// ─────────────────────────────────────────────────────────────────────────────

function walkNode(node) {
  const tag = tagName(node);
  if (!tag) {
    const t = node.text?.toString() || '';
    return t ? [new MathRun(t)] : [];
  }
  const kids = childrenOf(node);

  switch (tag) {
    case 'mrow':
      return walkChildren(kids);
      
    case 'mi':
    case 'mn':
      return textFrom(kids);
      
    case 'mo':
      return textFrom(kids);
    
    case 'mtext':
      return textFrom(kids);
      
    case 'msup': {
      const [base, sup] = firstN(kids, 2);
      return [new MathSuperScript({ children: walkNode(base), superScript: walkNode(sup) })];
    }
    
    case 'msub': {
      const [base, sub] = firstN(kids, 2);
      return [new MathSubScript({ children: walkNode(base), subScript: walkNode(sub) })];
    }
    
    case 'msubsup': {
      const [base, sub, sup] = firstN(kids, 3);
      return [new MathSubSuperScript({ children: walkNode(base), subScript: walkNode(sub), superScript: walkNode(sup) })];
    }
    
    case 'mfrac': {
      const [num, den] = firstN(kids, 2);
      const attrs = node[':@'] || {};
      const lt = String(attrs.linethickness ?? attrs['@_linethickness'] ?? '').trim().toLowerCase();
      if (lt === '0' || lt === '0pt' || lt === '0px' || lt === '0em') {
        return [new MathNoBarFraction(walkNode(num), walkNode(den))];
      }
      return [new MathFraction({ numerator: walkNode(num), denominator: walkNode(den) })];
    }
    
    case 'msqrt': {
      const [body] = firstN(kids, 1);
      return [new MathRadical({ children: walkNode(body) })];
    }
    
    case 'mroot': {
      const [body, degree] = firstN(kids, 2);
      return [new MathRadical({ children: walkNode(body), degree: walkNode(degree) })];
    }
    
    case 'munder': {
      const [base, under] = firstN(kids, 2);
      const opText = directText(childrenOf(base));
      if (opText.includes('∑')) {
        return [new MathSum({ children: [], subScript: walkNode(under), superScript: [] })];
      }
      if (opText.includes('∫')) {
        return [new MathIntegral({ children: [], subScript: walkNode(under), superScript: [] })];
      }
      // Preserve subscript semantics for operators like \min_{x \in S}, \max_x, \lim_{n \to \infty}
      return [new MathSubScript({ children: walkNode(base), subScript: walkNode(under) })];
    }
    
    case 'mover': {
      const [base, over] = firstN(kids, 2);
      const opText = directText(childrenOf(base));
      if (opText.includes('∑')) {
        return [new MathSum({ children: [], subScript: [], superScript: walkNode(over) })];
      }
      if (opText.includes('∫')) {
        return [new MathIntegral({ children: [], subScript: [], superScript: walkNode(over) })];
      }
      const overText = directText(childrenOf(over)).trim();
      const comb = ACCENT_MAP[overText];
      if (comb) {
        return [new MathAccent(comb, walkNode(base))];
      }
      return [...walkNode(base), ...walkNode(over)];
    }
    
    case 'munderover': {
      const [base, under, over] = firstN(kids, 3);
      const opText = directText(childrenOf(base));
      if (opText.includes('∑')) {
        if (LO_COMPAT) {
          return naryAsSubSup('∑', walkNode(under), walkNode(over), []);
        }
        return [new MathSum({ children: [], subScript: walkNode(under), superScript: walkNode(over) })];
      }
      if (opText.includes('∫')) {
        if (LO_COMPAT) {
          return naryAsSubSup('∫', walkNode(under), walkNode(over), []);
        }
        return [new MathIntegral({ children: [], subScript: walkNode(under), superScript: walkNode(over) })];
      }
      if (opText.includes('∏')) {
        return naryAsSubSup('∏', walkNode(under), walkNode(over), []);
      }
      return [new MathSubSuperScript({ children: walkNode(base), subScript: walkNode(under), superScript: walkNode(over) })];
    }
    
    case 'mtable': {
      const rows = kids.filter((k) => tagName(k) === 'mtr');
      if (LO_COMPAT) {
        // LibreOffice compatibility: use bracket notation
        const parts = [];
        parts.push(new MathRun('['));
        rows.forEach((row, ri) => {
          if (ri > 0) parts.push(new MathRun('; '));
          const cells = childrenOf(row).filter((c) => tagName(c) === 'mtd');
          cells.forEach((cell, ci) => {
            if (ci > 0) parts.push(new MathRun(', '));
            parts.push(...walkChildren(childrenOf(cell)));
          });
        });
        parts.push(new MathRun(']'));
        return parts;
      }
      const rowsCells = rows.map((row) => {
        const cells = childrenOf(row).filter((c) => tagName(c) === 'mtd');
        return cells.map((cell) => walkChildren(childrenOf(cell)));
      });
      return [new MathMatrix(rowsCells)];
    }
    
    default:
      return walkChildren(kids);
  }
}

// ─────────────────────────────────────────────────────────────────────────────
// Helper functions
// ─────────────────────────────────────────────────────────────────────────────

function tagName(node) {
  const keys = Object.keys(node).filter((k) => k !== 'text' && k !== ':@');
  return keys[0] || null;
}

function childrenOf(node) {
  const tag = tagName(node);
  if (!tag) return [];
  const val = node[tag];
  return Array.isArray(val) ? val : (val ? [val] : []);
}

function textFrom(nodes) {
  const texts = nodes.map((n) => (n.text ?? '').toString()).join('');
  return texts ? [new MathRun(texts)] : [];
}

function directText(nodes) {
  return nodes.map((n) => (n.text ?? '').toString()).join('');
}

function naryAsSubSup(op, lower, upper, body) {
  return [new MathSubSuperScript({ children: [new MathRun(op)], subScript: lower, superScript: upper }), ...body];
}

function findFirst(nodes, name) {
  for (const n of nodes) {
    if (tagName(n) === name) return n;
    const inner = findFirst(childrenOf(n), name);
    if (inner) return inner;
  }
  return null;
}

function firstN(nodes, n) {
  return nodes.slice(0, n);
}

module.exports = { mathmlToDocxChildren };
