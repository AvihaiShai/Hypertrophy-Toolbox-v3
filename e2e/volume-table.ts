import type { Locator, Page } from '@playwright/test';
import { expect } from './strict-fixtures';

export function readVolumeFields(table: Locator, fields: string[], expectedRows: number, cards: boolean) {
  return table.evaluate((element, { fields, expectedRows, cards }) => {
    const table = element as HTMLTableElement;
    const drawn = (node: Element) => {
      const rect = node.getBoundingClientRect();
      const style = getComputedStyle(node);
      return rect.width > 1 && rect.height > 1 && node.checkVisibility({ opacityProperty: true, visibilityProperty: true }) &&
        !node.closest('[hidden]') && !/^inset\(50%/.test(style.clipPath);
    };
    const fits = (inner: DOMRect, outer: DOMRect) => inner.left >= outer.left - 1 && inner.right <= outer.right + 1;
    const rows = Array.from(table.tBodies[0].rows).filter(row => row.cells.length > 1);
    const headings = Array.from(table.tHead?.rows[0].cells ?? []);
    const orderedHeadings = headings.length === fields.length && headings.every((heading, i) =>
      heading.scope === 'col' && heading.textContent?.trim() === fields[i] &&
      (cards ? !drawn(heading) || !drawn(heading.closest('thead')!) : drawn(heading) && drawn(heading.closest('thead')!)));
    const pane = table.parentElement!.getBoundingClientRect();
    const errors: string[] = [];
    for (const [rowIndex, row] of rows.entries()) {
      const rowBox = row.getBoundingClientRect();
      if (!drawn(row) || !fits(rowBox, pane) || row.cells.length !== fields.length) errors.push(`${rowIndex}: row geometry`);
      const buttons = [...row.querySelectorAll('button')];
      if (fields.at(-1) === 'Actions') {
        if (buttons.length !== 3 || buttons.some(button => !drawn(button) || !fits(button.getBoundingClientRect(), rowBox))) {
          errors.push(`${rowIndex}: one set of reachable history actions`);
        }
        if (cards && row.cells.length === fields.length) {
          const actionCell = row.cells[fields.length - 1].getBoundingClientRect();
          if (actionCell.width + 2 < row.cells[0].getBoundingClientRect().width ||
              !buttons.slice(1).every(button => fits(button.getBoundingClientRect(), actionCell))) {
            errors.push(`${rowIndex}: full-width actions field`);
          }
        }
      }
      for (const [index, cell] of Array.from(row.cells).entries()) {
        const name = fields[index];
        const box = cell.getBoundingClientRect();
        if (!drawn(cell) || !fits(box, rowBox) || cell.scrollWidth > cell.clientWidth + 1) {
          errors.push(`${rowIndex}: ${name} is clipped`);
          continue;
        }
        if (cards) {
          const pseudo = getComputedStyle(cell, '::before');
          const paintedPseudo = pseudo.content.slice(1, -1) === name && pseudo.display !== 'none' &&
            pseudo.visibility === 'visible' && Number(pseudo.opacity) > 0 && pseudo.color !== 'rgba(0, 0, 0, 0)';
          const paintedLabel = [...cell.children].some(child => child.textContent?.trim() === name && drawn(child));
          if (!paintedPseudo && !paintedLabel) errors.push(`${rowIndex}: missing painted ${name} label`);
          // A label alone does not stand in for the row value.
          const content = [...cell.childNodes].filter(child => child.nodeType === Node.TEXT_NODE ||
            (child as Element).textContent?.trim() !== name).map(child => child.textContent?.trim()).join('');
          if (!content && !cell.querySelector('button')) errors.push(`${rowIndex}: missing ${name} value`);
        } else {
          const header = headings[index]?.getBoundingClientRect();
          if (!header || Math.abs(header.left - box.left) > 1 || Math.abs(header.right - box.right) > 1) {
            errors.push(`${rowIndex}: ${name} lies outside its column`);
          }
        }
      }
    }
    return { rows: rows.length, expectedRows, orderedHeadings, errors };
  }, { fields, expectedRows, cards });
}

export async function removeFirstVolumeFieldLabel(page: Page, table: Locator, label: string) {
  await table.locator('tbody tr').first().locator('td').first().evaluate((cell, label) => {
    cell.setAttribute('data-test-hidden-label', '');
    for (const child of cell.children) {
      if (child.textContent?.trim() === label) child.setAttribute('data-test-hidden-label', '');
    }
  }, label);
  return page.addStyleTag({ content: `
    td[data-test-hidden-label]::before { content: none !important; }
    td > [data-test-hidden-label] { display: none !important; }
  ` });
}

function volumeBoundaryGeometry(table: Locator, cards: boolean) {
  return table.evaluate((element, cards) => {
    const [first, second] = Array.from((element as HTMLTableElement).tBodies[0].rows);
    const drawn = (node: Element) => {
      const box = node.getBoundingClientRect();
      return box.width > 1 && box.height > 1 && node.checkVisibility({ opacityProperty: true, visibilityProperty: true });
    };
    if (!first || !second || first.nextElementSibling !== second || first.cells.length !== 4 || second.cells.length !== 4 ||
        ![first, second, ...first.cells, ...second.cells].every(drawn)) return { genuine: false, edges: [] };
    const firstBox = first.getBoundingClientRect();
    const secondBox = second.getBoundingClientRect();
    if (firstBox.bottom > secondBox.top + 1) return { genuine: false, edges: [] };

    const pairs = cards
      ? [[first, 'bottom', second], [second, 'top', first]] as const
      : [[first.cells[0], 'bottom', second.cells[0]], [second.cells[0], 'top', first.cells[0]]] as const;
    const edges = pairs.flatMap(([node, side, neighbor]) => {
      const style = getComputedStyle(node);
      const kind = style.getPropertyValue(`border-${side}-style`);
      const width = parseFloat(style.getPropertyValue(`border-${side}-width`));
      if (width <= 0 || !['solid', 'double'].includes(kind)) return [];
      const box = node.getBoundingClientRect();
      const adjacent = neighbor.getBoundingClientRect();
      const bottom = side === 'bottom';
      const boundary = box[side];
      const gap = secondBox.top - firstBox.bottom;
      return [{
        width,
        border: style.getPropertyValue(`border-${side}-color`),
        x: [0.25, 0.5, 0.75].map(fraction => Math.floor(box.left + fraction * box.width)),
        line: Math.floor(boundary + (bottom ? -width : width) / 2),
        own: Math.floor(boundary + (bottom ? -1 : 1) * (width + 3)),
        across: Math.floor(cards && gap >= 2 ? (firstBox.bottom + secondBox.top) / 2 :
          bottom ? adjacent.top + 3 : adjacent.bottom - 3),
      }];
    });
    return { genuine: true, edges };
  }, cards);
}

/** Sample the painted border and the two adjacent surfaces, including translucent gradients and stripes. */
async function readVolumeBoundary(page: Page, table: Locator, cards: boolean) {
  const { genuine, edges } = await volumeBoundaryGeometry(table, cards);
  if (!edges.length) return { genuine, ratio: 0, width: 0, border: '' };
  const raster = (await page.screenshot({ scale: 'css' })).toString('base64');
  const painted = await page.evaluate(async ({ raster, edges }) => {
    const image = new Image();
    image.src = `data:image/png;base64,${raster}`;
    await image.decode();
    const canvas = document.createElement('canvas');
    canvas.width = image.width;
    canvas.height = image.height;
    const context = canvas.getContext('2d', { willReadFrequently: true })!;
    context.drawImage(image, 0, 0);
    const luminance = (x: number, y: number) => Array.from(context.getImageData(x, y, 1, 1).data).slice(0, 3)
      .map(channel => channel / 255)
      .map(value => value <= 0.04045 ? value / 12.92 : ((value + 0.055) / 1.055) ** 2.4)
      .reduce((total, value, i) => total + value * [0.2126, 0.7152, 0.0722][i], 0);
    const contrast = (a: number, b: number) => (Math.max(a, b) + 0.05) / (Math.min(a, b) + 0.05);
    return edges.map(edge => {
      const sampleLines = [edge.line - 1, edge.line, edge.line + 1];
      if (edge.x.some(x => x < 0 || x >= image.width) ||
          [edge.own, edge.across, ...sampleLines].some(y => y < 0 || y >= image.height)) return { ...edge, ratio: 0 };
      // Rounding can shift a one-pixel border by a device pixel. Each sampled
      // line must agree across the field, so isolated text cannot be the divider.
      const ratio = Math.max(...sampleLines.map(y => Math.min(...edge.x.map(x => {
        const border = luminance(x, y);
        return Math.min(contrast(border, luminance(x, edge.own)), contrast(border, luminance(x, edge.across)));
      }))));
      return { ...edge, ratio };
    }).sort((a, b) => b.ratio - a.ratio)[0];
  }, { raster, edges });
  return { genuine, ...painted };
}

export async function expectVolumeBoundary(page: Page, table: Locator, cards: boolean) {
  await page.mouse.move(1, 1);
  await table.locator('tbody tr').first().evaluate(row => row.scrollIntoView({ block: 'center', behavior: 'instant' }));
  const reading = await readVolumeBoundary(page, table, cards);
  expect.soft(reading.genuine, 'two neighboring production rows visibly render').toBe(true);
  expect.soft(reading.width, 'a physical divider separates the adjacent rows').toBeGreaterThan(0);
  expect.soft(reading.ratio, `divider color ${reading.border} against both adjacent surfaces`).toBeGreaterThanOrEqual(3);
  const hideBorder = await page.addStyleTag({ content: `
    #results-body > tr:nth-child(-n + 2), #results-body > tr:nth-child(-n + 2) > td {
      border-top-width: 0 !important; border-bottom-width: 0 !important;
    }
  ` });
  try {
    const missing = await readVolumeBoundary(page, table, cards);
    expect(missing.genuine, 'the mutation preserves visible genuine rows').toBe(reading.genuine);
    expect(missing.ratio, 'the same oracle rejects the suppressed divider').toBeLessThan(3);
    expect(missing.width).toBe(0);
  } finally {
    await hideBorder.evaluate(node => (node as Element).remove());
  }
  return reading;
}
