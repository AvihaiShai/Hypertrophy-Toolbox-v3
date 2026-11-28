import type { Locator } from '@playwright/test';

export const BACKUP_FIELDS = ['Routine', 'Exercise', 'Sets', 'Rep Range', 'Weight', 'RIR', 'RPE', 'Superset'];

/** Measure the production table after its data rows settle. A status row is never a data row. */
export function readSmallTable(table: Locator, fields: string[], expectedRows: number, cards: boolean, numeric: number[]) {
  return table.evaluate((node, { fields, expectedRows, cards, numeric }) => {
    const table = node as HTMLTableElement;
    const painted = (el: Element) => {
      if (!el.checkVisibility({ opacityProperty: true, visibilityProperty: true })) return false;
      let { top, right, bottom, left } = el.getBoundingClientRect();
      // The responsive table clips its native headings to an empty inset rectangle.
      // Bounding boxes and checkVisibility() still report the original, zoomed box.
      for (let current: Element | null = el; current; current = current.parentElement) {
        const style = getComputedStyle(current);
        const inset = /^inset\(([-.\d%px ]+)(?: round .+)?\)$/.exec(style.clipPath);
        if (!inset) continue;
        const [topInset, rightInset = topInset, bottomInset = topInset, leftInset = rightInset] =
          inset[1].trim().split(/\s+/);
        const box = current.getBoundingClientRect();
        const zoom = current.currentCSSZoom;
        const length = (offset: string, size: number) => offset.endsWith('%') ?
          parseFloat(offset) * size / 100 : parseFloat(offset) * zoom;
        top = Math.max(top, box.top + length(topInset, box.height));
        right = Math.min(right, box.right - length(rightInset, box.width));
        bottom = Math.min(bottom, box.bottom - length(bottomInset, box.height));
        left = Math.max(left, box.left + length(leftInset, box.width));
      }
      return right > left && bottom > top;
    };
    const fits = (inner: DOMRect, outer: DOMRect) => inner.left >= outer.left - 1 && inner.right <= outer.right + 1;
    const clip = table.parentElement!;
    const headers = Array.from(table.tHead?.querySelectorAll('th') ?? []);
    const rows = Array.from(table.tBodies[0]?.rows ?? []).filter(row => row.cells.length > 1);
    const values = rows.map(row => Array.from(row.cells).map(cell => {
      const clone = cell.cloneNode(true) as HTMLElement;
      for (const child of clone.children) {
        if (child.textContent?.trim() === cell.dataset.label) child.remove();
      }
      return clone.textContent?.trim() ?? '';
    }));
    const paintedLabels = (cell: HTMLTableCellElement, index: number) => {
      const label = fields[index];
      const explicit = Array.from(cell.children).find(child => child.textContent?.trim() === label && painted(child));
      if (explicit) return getComputedStyle(explicit).fontSize === '12px' && fits(explicit.getBoundingClientRect(), cell.getBoundingClientRect());
      const pseudo = getComputedStyle(cell, '::before');
      return pseudo.content.replace(/^["'](.*)["']$/, '$1') === label &&
        pseudo.fontSize === '12px' && pseudo.display !== 'none' && pseudo.visibility === 'visible' &&
        parseFloat(pseudo.opacity) > 0 && pseudo.color !== 'rgba(0, 0, 0, 0)';
    };
    const orderedFields = rows.length === expectedRows && rows.every(row =>
      painted(row) && row.cells.length === fields.length && Array.from(row.cells).every((cell, index) => {
        const style = getComputedStyle(cell);
        const box = cell.getBoundingClientRect();
        const header = headers[index]?.getBoundingClientRect();
        return painted(cell) && cell.dataset.label === fields[index] && style.fontSize === '14px' &&
          fits(box, clip.getBoundingClientRect()) && cell.scrollWidth <= cell.clientWidth + 1 &&
          (cards ? paintedLabels(cell, index) : !!header &&
            Math.abs(box.left - header.left) <= 1 && Math.abs(box.right - header.right) <= 1 &&
            (!numeric.includes(index) || ['right', 'end'].includes(style.textAlign) &&
              style.fontVariantNumeric.includes('tabular-nums')));
      }));
    const orderedHeaders = headers.length === fields.length && headers.every((header, index) =>
      header.scope === 'col' && header.textContent?.trim() === fields[index] &&
      (cards ? !painted(header) : painted(header) && getComputedStyle(header).fontSize === '12px'));

    const parse = (color: string) => color.match(/[\d.]+/g)?.map(Number) ?? [];
    const compose = (color: number[], bg: number[]) => {
      const alpha = color[3] ?? 1;
      return color.slice(0, 3).map((value, i) => value * alpha + bg[i] * (1 - alpha));
    };
    const backdrop = (el: Element | null) => {
      const layers = [];
      for (let current = el; current; current = current.parentElement) {
        const style = getComputedStyle(current);
        const stripe = style.boxShadow.includes('inset') && style.boxShadow.includes('9999px') &&
          style.boxShadow.match(/rgba?\([^)]+\)/)?.[0];
        if (stripe) layers.push(parse(stripe));
        layers.push(parse(style.backgroundColor));
      }
      return layers.reverse().reduce((bg, layer) => compose(layer, bg), [255, 255, 255]);
    };
    const luminance = (rgb: number[]) => rgb
      .map(v => v / 255)
      .map(v => v <= 0.04045 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4))
      .reduce((total, v, index) => total + v * [0.2126, 0.7152, 0.0722][index], 0);
    const contrast = (color: number[], bg: number[]) => {
      const a = luminance(compose(color, bg)), b = luminance(bg);
      return (Math.max(a, b) + 0.05) / (Math.min(a, b) + 0.05);
    };
    let separator = 0;
    if (rows.length >= 2 && rows[0].nextElementSibling === rows[1] && rows.slice(0, 2).every(painted)) {
      const edge = cards ? rows[0] : rows[0].cells[0];
      const style = getComputedStyle(edge);
      const width = parseFloat(cards ? style.borderTopWidth : style.borderBottomWidth);
      const kind = cards ? style.borderTopStyle : style.borderBottomStyle;
      const color = parse(cards ? style.borderTopColor : style.borderBottomColor);
      if (width > 0 && kind !== 'none' && kind !== 'hidden' && color.length >= 3) {
        separator = cards ? contrast(color, backdrop(rows[0].parentElement)) :
          Math.min(contrast(color, backdrop(edge)), contrast(color, backdrop(rows[1].cells[0])));
      }
    }
    return {
      rows: rows.length, values, orderedFields, orderedHeaders, separator: Math.floor(separator * 1000) / 1000,
      paintedHeaders: headers.filter(painted).map(header => header.textContent?.trim()),
      paintedFieldCounts: rows.map(row => Array.from(row.cells).filter(painted).length),
      tableWidth: Math.round(table.getBoundingClientRect().width),
      paneWidth: Math.round(clip.getBoundingClientRect().width),
    };
  }, { fields, expectedRows, cards, numeric });
}
