import type { Locator } from '@playwright/test';
import { gutter } from './frame-check';

export function modalStyle(modal: Locator) {
  return modal.evaluate(element => {
    const read = (selector: string, properties: string[]) => {
      const node = element.querySelector(selector);
      if (!node) return null;
      const style = getComputedStyle(node);
      return Object.fromEntries(properties.map(property => [property, style.getPropertyValue(property)]));
    };
    const dialog = element.querySelector('.modal-dialog')!;
    const rect = dialog.getBoundingClientRect();
    const round = (value: number) => Math.round(value * 2) / 2;
    const tokens = document.createElement('span');
    tokens.style.cssText =
      'position:absolute; visibility:hidden; background:var(--surface-2); box-shadow:var(--shadow-elev-2);' +
      'color:var(--ui-primary); border:1px solid var(--ui-danger-fill);';
    element.append(tokens);
    const tokenStyle = getComputedStyle(tokens);
    const expected = {
      surface: tokenStyle.backgroundColor, shadow: tokenStyle.boxShadow,
      primary: tokenStyle.color, danger: tokenStyle.borderTopColor,
    };
    tokens.remove();
    const boxStyles = ['background-color', 'background-image', 'backdrop-filter', 'border-top-width',
      'border-top-style', 'border-top-color', 'border-top-left-radius', 'box-shadow', 'padding-top'];
    return {
      dialog: { left: round(rect.left), right: round(rect.right), width: round(rect.width) },
      content: read('.modal-content', boxStyles)!,
      header: read('.modal-header', boxStyles)!,
      title: read('.modal-title', ['color', 'font-size', 'line-height', 'font-weight'])!,
      body: read('.modal-body', boxStyles)!,
      footer: read('.modal-footer', boxStyles),
      controls: [...element.querySelectorAll('button, .modal-footer a[href]')]
        .filter(node => node.getClientRects().length)
        .map(node => {
          const style = getComputedStyle(node);
          return {
            text: node.getAttribute('aria-label') || node.textContent?.trim(),
            height: round(node.getBoundingClientRect().height),
            fill: style.backgroundColor, image: style.backgroundImage, color: style.color,
            footer: !!node.closest('.modal-footer'),
            close: node.matches('.btn-close'),
          };
        }),
      expected,
    };
  });
}

type ModalStyle = Awaited<ReturnType<typeof modalStyle>>;
const transparent = 'rgba(0, 0, 0, 0)';

export function modalProblems(
  style: ModalStyle, spec: { id: string; width: number; fill: '--ui-primary' | '--ui-danger-fill' | null }, width: number,
) {
  const problems: string[] = [];
  const must = (condition: boolean, symptom: string) => { if (!condition) problems.push(symptom); };
  must(style.content['background-color'] === style.expected.surface, 'opaque modal surface');
  must(style.content['border-top-left-radius'] === '16px', '16 px radius');
  must(style.content['border-top-width'] === '1px', '1 px border');
  must(style.content['box-shadow'] === style.expected.shadow, 'elevation shadow');
  for (const [part, properties] of [['content', style.content], ['header', style.header], ['footer', style.footer]] as const) {
    if (properties) {
      must(properties['backdrop-filter'] === 'none', part + ' backdrop filter');
      must(properties['background-image'] === 'none', part + ' background image');
    }
  }
  must([transparent, style.expected.surface].includes(style.header['background-color']), 'plain header');
  must(style.title['font-size'] === '18px' && style.title['line-height'] === '24px' &&
    style.title['font-weight'] === '600', 'title typography');
  must(style.body['padding-top'] === '16px', 'body padding');
  if (style.footer) must(style.footer['padding-top'] === '16px', 'footer padding');
  const expectedFill = spec.fill === '--ui-primary' ? style.expected.primary : style.expected.danger;
  const filled = style.controls.filter(button => button.footer &&
    (button.fill === style.expected.primary || button.fill === style.expected.danger || button.image !== 'none'));
  must(filled.length === (spec.fill ? 1 : 0) &&
    (!spec.fill || (filled[0]?.fill === expectedFill && filled[0]?.image === 'none')),
  'footer confirm is the only filled primary or danger action');
  if (spec.id === 'goalSettingModal' || spec.id === 'deleteGoalModal' || spec.id === 'deleteVolumePlanModal') {
    const footer = style.controls.filter(button => button.footer);
    const names = spec.id === 'goalSettingModal' ? ['Close', 'Save Goal'] : ['Cancel', 'Delete'];
    must(footer.length === names.length && footer.every((button, index) =>
      button.text === names[index] && button.image === 'none' &&
      (button.text === 'Delete' ? button.fill === style.expected.danger : [transparent, style.expected.surface].includes(button.fill))),
    'footer keeps the neutral actions and fills only Delete');
  }
  const gutterWidth = gutter(width);
  must(style.dialog.left >= gutterWidth - 0.5 && style.dialog.right <= width - gutterWidth + 0.5 &&
    style.dialog.width <= spec.width + 0.5, 'dialog width and side gutters');
  const close = style.controls.find(control => control.close);
  must(!!close && close.height >= (width < 768 ? 44 : 40) - 0.5, 'close target');
  if (width < 768) {
    must(style.controls.every(control => control.height >= 43.5), 'phone control heights');
  }
  return problems;
}
