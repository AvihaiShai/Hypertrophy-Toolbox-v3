const fs = require('node:fs');
const path = require('node:path');
const postcss = require('postcss');
const selectors = require('postcss-selector-parser');
const values = require('postcss-value-parser');
const { modalOwners, routeFamilies, sharedSheets } = require('./css_motion_scope.cjs');

const tokenValues = {
  '--dur-fast': '150ms',
  '--dur-base': '240ms',
  '--ease-out': 'cubic-bezier(0.22,1,0.36,1)',
};
const reducedMotion = 'prefers-reduced-motion:reduce';
const retiredNames = new Set([
  'page-enter', 'fadein', 'slideinright', 'slideinup', 'slidein', 'picker-appear',
  'picker-appear-up', 'glowpulse', 'icon-pop', 'nav-icon-pop', 'naviconpop', 'pulse-glow',
  'float', 'shimmer', 'heartbeat',
]);

const word = /^-?[a-z][a-z\d-]*$/i;
const cssTime = /^[+-]?(?:\d*\.\d+|\d+)(?:ms|s)$/i;
const zeroTime = /^[+-]?(?:0*\.0+|0+)(?:ms|s)$/i;
const timingKeyword = /^(?:ease(?:-in|-out|-in-out)?|linear|step-start|step-end)$/i;

function normalized(value) {
  return value.replace(/\s+/g, '').replace(/(?<![\d.])\.(\d)/g, '0.$1');
}

// The same PostCSS parser used by the CSS audit. Function contents are kept
// intact, so commas in var(), cubic-bezier(), and :has() cannot split a list.
function valueList(value) {
  const result = [[]];
  for (const token of values(value).nodes) {
    if (token.type === 'div' && token.value === ',') result.push([]);
    else if (token.type !== 'space' && token.type !== 'comment') {
      result.at(-1).push(values.stringify(token));
    }
  }
  return result;
}

function transitionEntries(value) {
  return valueList(value).map(tokens => {
    const entry = { properties: [], durations: [], easings: [], behavior: [] };
    for (const token of tokens) {
      if (timingKeyword.test(token) || /^(?:cubic-bezier|steps|linear)\(/i.test(token) || /^var\(\s*--ease-/.test(token)) {
        entry.easings.push(token);
      } else if (cssTime.test(token) || /^var\(\s*--dur-/.test(token)) {
        entry.durations.push(token);
      } else if (/^(?:normal|allow-discrete)$/i.test(token)) {
        entry.behavior.push(token);
      } else {
        entry.properties.push(token);
      }
    }
    return entry;
  });
}

function usesToken(value, token) {
  if (!/^var\(/.test(value)) return false;
  const [call, ...rest] = values(value).nodes;
  if (rest.length || call.unclosed) return false;
  const args = valueList(values.stringify(call.nodes));
  // A literal fallback is safe only when its value matches the exact token.
  const [name, fallback, ...extra] = args.map(parts => parts.join(''));
  return name === token && !extra.length &&
    (fallback === undefined || normalized(fallback) === tokenValues[token]);
}

function selectorFacts(head) {
  const facts = { atoms: new Set(), states: new Set() };
  const negationOrRelation = node => {
    for (let parent = node.parent; parent; parent = parent.parent) {
      if (parent.type === 'pseudo' && [':not', ':has'].includes(parent.value)) return true;
    }
    return false;
  };
  const parsed = selectors().astSync(head);
  parsed.walk(node => {
    if (negationOrRelation(node)) return;
    const prefix = { class: '.', id: '#', tag: '', universal: '', pseudo: '' }[node.type];
    if (prefix === undefined) return;
    const written = prefix + node.value;
    if (node.type === 'pseudo') facts.states.add(written);
    else facts.atoms.add(written);
  });
  return facts;
}

function declarations(css, file) {
  const root = postcss.parse(css, { from: file });
  const records = [];
  const keyframes = [];
  const factsBySelector = new Map();
  root.walkAtRules(/^(?:-webkit-)?keyframes$/i, rule => keyframes.push(rule));
  root.walkDecls(node => {
    const rules = [];
    const conditions = [];
    for (let parent = node.parent; parent; parent = parent.parent) {
      if (parent.type === 'atrule') conditions.unshift(`@${parent.name} ${parent.params}`);
      if (parent.type === 'rule') rules.unshift(parent.selector);
    }
    const head = rules.join(' → ');
    const inKeyframes = conditions.some(condition => /^@(?:-webkit-)?keyframes\b/i.test(condition));
    const selector = rules.length && !inKeyframes ? rules.map(rule => {
      if (!factsBySelector.has(rule)) factsBySelector.set(rule, selectorFacts(rule));
      return factsBySelector.get(rule);
    }) : [];
    records.push({ file, node, prop: node.prop.startsWith('--') ? node.prop : node.prop.toLowerCase(),
      value: node.value.trim(), selector, head, conditions, inKeyframes });
  });
  return { records, keyframes };
}

function mentions(record, ...names) {
  return record.selector.some(facts => names.some(name => facts.atoms.has(name)));
}

function state(record, name) {
  return record.selector.some(facts => facts.states.has(name));
}

function isScoped(record) {
  if (sharedSheets.includes(record.file)) return true;
  return record.file.startsWith('pages-') && (
    record.selector.some(facts => [...facts.atoms].some(atom => atom.startsWith('.ui-'))) ||
    (routeFamilies[record.file] || []).some(([, ...families]) => mentions(record, ...families))
  );
}

function overlayProperties(record) {
  if (mentions(record, '#navbarNav', '.navbar-collapse', '#navbar', '.navbar') && mentions(record, '.collapsing')) {
    return ['height', 'block-size'];
  }
  if (mentions(record, '.modal-dialog') && mentions(record, '.modal', '.fade')) return ['transform'];
  if (mentions(record, '.modal', '.modal-backdrop') && mentions(record, '.fade')) {
    return ['opacity'];
  }
  if (mentions(record, '.ui-drawer', '.vp-drawer', '#vpDrawer')) return ['transform', 'visibility'];
  return [];
}

function discontinuity(record) {
  return mentions(record, '.frame-content', '#workout-estimate-trace', '.workout-estimate-trace',
    '#filters-form', '#profile-onboarding-content', '.log-details') ||
    (mentions(record, '.collapse-toggle', '.workout-estimate-trace-toggle', '#workout-estimate-trace-toggle') &&
      mentions(record, 'i', 'svg', '.toggle-icon', '.fa-chevron-down'));
}

function describe(record, issue) {
  const { line, column } = record.node.source.start;
  const where = [...record.conditions, record.head].filter(Boolean).join(' / ');
  return `${record.file}:${line}:${column} [${where}] ${record.prop}: ${record.value}${record.node.important ? ' !important' : ''} — ${issue}`;
}

const namedProperty = property => word.test(property) &&
  !/^(all|none|initial|inherit|unset|revert|revert-layer)$/i.test(property);
const timingFields = ['property', 'duration', 'timing-function'];
const timingDeclaration = record => record.prop === 'transition' ||
  timingFields.some(field => record.prop === `transition-${field}`);

function transitionFields(record) {
  if (record.prop !== 'transition') return { [record.prop.slice('transition-'.length)]: valueList(record.value).flat() };
  if (record.value.toLowerCase() === 'none') return { property: ['none'], duration: ['0s'], 'timing-function': ['ease'] };
  const entries = transitionEntries(record.value);
  return {
    property: entries.map(entry => entry.properties[0] ?? 'all'),
    duration: entries.map(entry => entry.durations[0] ?? '0s'),
    'timing-function': entries.map(entry => entry.easings[0] ?? 'ease'),
  };
}

function localTransitionRules(records) {
  const bySelector = new Map();
  for (const record of records) {
    if (!isScoped(record) || record.inKeyframes || !timingDeclaration(record)) continue;
    const head = record.head.replace(/\s+/g, ' ').trim();
    if (!bySelector.has(head)) bySelector.set(head, []);
    bySelector.get(head).push(record);
  }

  // Resolve the same authored selector, layer and applicable conditions. An
  // unconditional owner can supply a media override. A sibling query or a
  // different route cannot. Cross-selector and cross-layer winners remain a
  // browser concern. This models order and importance within one such owner.
  const layerPath = record => record.conditions.filter(condition => condition.startsWith('@layer ')).join(' / ');
  return [...bySelector.values()].flatMap(declarations => {
    const contexts = new Map();
    for (const record of declarations) {
      const route = sharedSheets.includes(record.file) ? null : record.file;
      contexts.set(JSON.stringify([route, record.conditions]), { record, route });
    }
    return [...contexts.values()].map(({ record, route }) => {
      const fields = {};
      for (const declaration of declarations) {
        if (!sharedSheets.includes(declaration.file) && declaration.file !== route) continue;
        if (layerPath(declaration) !== layerPath(record) ||
            !declaration.conditions.every(condition => record.conditions.includes(condition))) continue;
        for (const [field, list] of Object.entries(transitionFields(declaration))) {
          if (!fields[field]?.declaration.node.important || declaration.node.important) {
            fields[field] = { declaration, list };
          }
        }
      }
      return { record, fields };
    });
  });
}

function transitionChannels(fields) {
  const repeated = (field, index) => fields[field]?.list[index % fields[field].list.length];
  return (fields.property?.list ?? []).map((property, index) => ({
    property, duration: repeated('duration', index), easing: repeated('timing-function', index),
  }));
}

function checkLocalTiming({ record, fields }, invalid) {
  if (Object.values(fields).some(field => invalid.has(field.declaration))) return [];
  if (!Object.values(fields).some(field => field.declaration.prop !== 'transition')) return [];
  const properties = fields.property?.list;
  const duration = fields.duration;
  if (properties?.length === 1 && properties[0].toLowerCase() === 'none') return [];
  if (!properties?.every(namedProperty)) {
    return duration?.list.some(value => !zeroTime.test(value)) ? [
      describe(duration.declaration, 'nonzero transition-duration needs a named transition-property to avoid implicit all'),
    ] : [];
  }
  if (!duration) return [describe(fields.property.declaration, 'named transition-property requires an authored transition-duration')];

  const errors = [];
  for (const channel of transitionChannels(fields)) {
    if (zeroTime.test(channel.duration)) continue;
    const token = overlayProperties(record).includes(channel.property.toLowerCase()) ? '--dur-base' : '--dur-fast';
    if (!usesToken(channel.duration, token)) {
      errors.push(describe(duration.declaration, `transition-duration for ${channel.property} must reference ${token}`));
    }
    if (!channel.easing || !usesToken(channel.easing, '--ease-out')) {
      errors.push(describe(fields['timing-function']?.declaration ?? duration.declaration,
        `transition-timing-function for ${channel.property} must reference --ease-out`));
    }
  }
  return errors;
}

function checkTransitions(records) {
  const errors = [];
  const invalid = new Set();
  for (const record of records) {
    if (!isScoped(record) || record.inKeyframes) continue;
    const { prop, value, conditions } = record;
    const lower = value.toLowerCase();
    const report = issue => {
      invalid.add(record);
      errors.push(describe(record, issue));
    };
    const reduced = conditions.some(condition => normalized(condition).includes(reducedMotion));
    const allowedBase = overlayProperties(record);
    if ((prop === 'transition' || prop.startsWith('transition-')) && mentions(record, '.ui-modal-fade')) {
      report('retired modal opt-in cannot own a transition; use the shared .modal.fade');
      continue;
    }
    if (prop === 'transition') {
      if (lower === 'none') continue;
      if (reduced) report('reduced-motion declarations must suppress travel');
      if (discontinuity(record)) report('in-page disclosure must be instant');
      for (const entry of transitionEntries(value)) {
        const [property] = entry.properties;
        if (entry.properties.length !== 1 || !namedProperty(property)) {
          report('transition requires an explicit named property (implicit or explicit all is broad)');
          continue;
        }
        const duration = allowedBase.includes(property.toLowerCase()) ? '--dur-base' : '--dur-fast';
        if (entry.durations.length < 1 || entry.durations.length > 2 ||
            (!usesToken(entry.durations[0], duration) && !zeroTime.test(entry.durations[0]))) {
          report(`transition duration must reference ${duration}`);
        }
        if (entry.durations.length === 2 && !zeroTime.test(entry.durations[1])) report('transition delay must be zero');
        if (entry.easings.length !== 1 || !usesToken(entry.easings[0], '--ease-out')) {
          report('transition timing must reference --ease-out');
        }
        if (entry.behavior.length > 1) report('transition has multiple behavior keywords');
      }
    } else if (prop === 'transition-property') {
      if (lower === 'none') continue;
      if (valueList(value).some(entry => entry.length !== 1 || !namedProperty(entry[0]))) {
        report('transition-property requires named properties');
      }
      if (discontinuity(record)) report('in-page disclosure must be instant');
    } else if (prop === 'transition-duration') {
      const entries = valueList(value);
      if (entries.some(entry => entry.length !== 1 ||
        (!zeroTime.test(entry[0]) && (reduced || !['--dur-fast', '--dur-base'].some(token => usesToken(entry[0], token)))))) {
        report('transition-duration must reference --dur-fast or --dur-base, or be zero when instant');
      }
    } else if (prop === 'transition-timing-function' && valueList(value).some(entry =>
      entry.length !== 1 || !usesToken(entry[0], '--ease-out'))) {
      report('transition-timing-function must reference --ease-out');
    } else if (prop === 'transition-delay' && valueList(value).some(entry =>
      entry.length !== 1 || !zeroTime.test(entry[0]))) {
      report('transition-delay must be zero');
    } else if (prop.startsWith('-webkit-transition')) {
      report('use the checked unprefixed transition property');
    }
  }
  for (const rule of localTransitionRules(records)) errors.push(...checkLocalTiming(rule, invalid));
  return [...new Set(errors)];
}

function checkTokenReassignments(records) {
  const errors = [];
  const definitions = new Map();
  for (const record of records) {
    if (!Object.hasOwn(tokenValues, record.prop)) continue;
    const canonical = record.file === 'tokens.css' && record.head === ':root' && !record.conditions.length;
    if (canonical && !definitions.has(record.prop)) {
      definitions.set(record.prop, record);
      if (normalized(record.value) !== tokenValues[record.prop] || record.node.important) {
        errors.push(describe(record, `token must remain ${tokenValues[record.prop]}`));
      }
    } else if (isScoped(record) || state(record, ':root') || mentions(record, 'html', 'body', '*') ||
      /^\[data-(?:bs-)?theme\b[^\]]*\]$/.test(record.head)) {
      errors.push(describe(record, 'scoped motion token cannot be reassigned'));
    }
  }
  for (const token of Object.keys(tokenValues)) {
    if (!definitions.has(token)) errors.push(`tokens.css :root is missing ${token}`);
  }
  return errors;
}

const animated = record => /^(?:-webkit-)?animation(?:-name)?$/.test(record.prop);
const valueWords = value => valueList(value).flat().map(token => token.toLowerCase());

function checkDecoration(records, keyframes) {
  const errors = [];
  for (const [file, rule] of keyframes) {
    const name = rule.params.replace(/^['"]|['"]$/g, '').toLowerCase();
    if (retiredNames.has(name)) errors.push(`${file}:${rule.source.start.line} retired @keyframes ${rule.params}`);
  }
  for (const record of records) {
    const { value, prop } = record;
    if (record.inKeyframes) continue;
    if (animated(record) && valueWords(value).some(token => retiredNames.has(token.replace(/^['"]|['"]$/g, '')))) {
      errors.push(describe(record, 'retired decorative animation is still wired'));
    }
    if (animated(record) && value !== 'none' && (
      mentions(record, '.execution-style-picker', '#error-message-container') ||
      state(record, ':root') ||
      (['components.css', 'layout.css', 'motion.css'].includes(record.file) &&
        mentions(record, '.container', '.container-fluid', '.alert'))
    )) errors.push(describe(record, 'entry surface must have no animation'));
    if (isScoped(record) && (state(record, ':hover') || state(record, ':active')) &&
      ((/^(?:-webkit-)?transform$/.test(prop) && /(?:translate(?!z\(0\))|scale)\w*\(/i.test(normalized(value))) ||
        (/^(?:translate|scale)$/.test(prop) && value !== 'none' && value !== '0' && value !== '1'))) {
      errors.push(describe(record, 'hover or press changes position or scale'));
    }
    if (animated(record) && value !== 'none' && discontinuity(record)) {
      errors.push(describe(record, 'in-page disclosure must be instant'));
    }
  }
  return errors;
}

function parseSheets(sheets) {
  const records = [];
  const keyframes = [];
  for (const [file, css] of Object.entries(sheets)) {
    const sheet = declarations(css, file);
    records.push(...sheet.records);
    keyframes.push(...sheet.keyframes.map(rule => [file, rule]));
  }
  return { records, keyframes };
}

const atReducedPreference = record => record.conditions.some(condition =>
  /^@media\(prefers-reduced-motion:reduce\)$/i.test(normalized(condition)));

function checkReduction(records) {
  const errors = [];
  for (const property of ['transition', 'animation']) {
    const universal = ['*', '*::before', '*::after'];
    const guard = records.find(record => record.file === 'motion.css' && atReducedPreference(record) &&
      record.prop === property && record.value === 'none' && record.node.important &&
      universal.every(selector => record.node.parent.selectors?.includes(selector)));
    if (!guard) errors.push(`motion.css must suppress ${property} on elements and pseudo-elements under reduce`);
  }
  // Removing the optional smooth CSS also closes the gap. If it remains, the
  // same owner or a universal reduced preference guard must explicitly reset it.
  for (const record of records.filter(record => record.prop === 'scroll-behavior' && record.value === 'smooth')) {
    const ordinaryOnly = record.conditions.some(condition =>
      /^@media\(prefers-reduced-motion:no-preference\)$/i.test(normalized(condition)));
    if (ordinaryOnly) continue;
    const suppression = records.find(other =>
      other.prop === 'scroll-behavior' && other.value === 'auto' && atReducedPreference(other) &&
      (other.head === record.head || (
        other.node.important && other.node.parent.selectors?.includes('*') && sharedSheets.includes(other.file)
      )) && (other.node.important || records.indexOf(other) > records.indexOf(record)));
    if (!suppression) errors.push(describe(record, 'smooth scrolling needs a winning reduced-motion reset'));
  }
  return errors;
}

function checkOverlayChannels(records) {
  const errors = [];
  const rules = localTransitionRules(records);
  for (const [label, property, matches] of [
    ['phone Collapse', 'height', record => mentions(record, '.collapsing') && mentions(record, '#navbarNav', '.navbar-collapse', '#navbar', '.navbar')],
    ['Bootstrap modal root', 'opacity', record => mentions(record, '.modal') && mentions(record, '.fade') && !mentions(record, '.modal-dialog', '.ui-modal-fade')],
    ['Bootstrap dialog', 'transform', record => mentions(record, '.modal-dialog')],
    ['Plan Volume drawer', 'transform', record => mentions(record, '#vpDrawer', '.vp-drawer', '.ui-drawer')],
  ]) {
    const found = rules.some(({ record, fields }) => !atReducedPreference(record) && matches(record) &&
      transitionChannels(fields).some(channel => channel.property === property &&
        usesToken(channel.duration ?? '', '--dur-base') && usesToken(channel.easing ?? '', '--ease-out')));
    if (!found) errors.push(`${label} requires an app-owned ${property} transition using --dur-base and --ease-out`);
  }
  return errors;
}

function checkFunctionalFeedback(records, keyframes) {
  const errors = [];
  for (const [file, targets, name, duration] of [
    ['motion.css', ['.is-success'], 'success-pulse', /^(1s|1000ms)$/],
    ['motion.css', ['.skeleton'], 'skeleton-shimmer', /^(1\.5s|1500ms)$/],
    ['a11y.css', ['.is-invalid-required'], 'shake-invalid', /^(0?\.4s|400ms)$/],
    ['components.css', ['.value-changed'], 'inputValuePulse', /^(0?\.3s|300ms)$/],
    ['components.css', ['.btn-swap-icon--spinner'], 'swapButtonSpin', /^(0?\.7s|700ms)$/],
    ['components.css', ['.row-swapped'], 'swapHighlight', /^(2s|2000ms)$/],
    ['components.css', ['.row-swapped'], 'swapHighlightDark', /^(2s|2000ms)$/],
    ['pages-workout-plan.css', ['.cascade-dropdown', '.is-invalid-required'], 'shake', /^(0?\.3s|300ms)$/],
    ['pages-workout-plan.css', ['.superset-partner-dragging'], 'partner-pulse', /^(0?\.8s|800ms)$/],
  ]) {
    const owner = records.find(record => record.file === file && !atReducedPreference(record) &&
      targets.every(target => mentions(record, target)) && record.prop === 'animation' &&
      valueList(record.value).some(parts => parts.includes(name) && parts.some(part => duration.test(part))));
    const definition = keyframes.some(([sheet, rule]) => sheet === file && rule.params === name);
    if (!owner || !definition) errors.push(`${file} ${targets.join(' ')} lost the ordinary ${name} feedback or its approved duration`);
  }
  const marker = records.find(record => record.file === 'pages-workout-plan.css' &&
    mentions(record, '.superset-partner-dragging') && record.prop === 'outline' && /\bdashed\b/.test(record.value) &&
    !atReducedPreference(record));
  if (!marker) errors.push('Plan drag partner requires its static dashed marker in both preferences');
  return errors;
}

function checkCompositor(records) {
  const recordsOfInterest = records.filter(record => record.prop === 'will-change' ||
    (/^(?:-webkit-)?transform$/.test(record.prop) && /translatez\(/i.test(record.value)));
  const actual = recordsOfInterest.map(record => [record.file, record.head.replace(/\s+/g, ' '), record.prop, record.value,
    record.conditions.join(' / '), record.node.important === true].join(' | ')).sort();
  const pinned = [
    'layout.css | .tbl-wrap | -webkit-transform | translateZ(0) |  | false',
    'layout.css | .tbl-wrap | transform | translateZ(0) |  | false',
    'layout.css | .tbl-wrap | will-change | scroll-position |  | false',
    'layout.css | .tbl, .tbl--responsive | -webkit-transform | translateZ(0) |  | false',
    'layout.css | .tbl, .tbl--responsive | transform | translateZ(0) |  | false',
    'components.css | .table | -webkit-transform | translateZ(0) |  | false',
    'components.css | .table | transform | translateZ(0) |  | false',
    'components.css | :where(#workout, .workout-log-page, .summary-frame) → .frame-header | transform | translateZ(0) |  | false',
    'components.css | :where(#workout, .workout-log-page, .summary-frame) → .frame-header | will-change | contents |  | false',
  ].sort();
  return [
    ...pinned.filter(rule => !actual.includes(rule)).map(rule => `missing compositor declaration ${rule}`),
    ...actual.filter((rule, index) => !pinned.includes(rule) || actual.indexOf(rule) !== index)
      .map(rule => `unexpected compositor declaration ${rule}`),
  ];
}

function checkMotionImportance(records) {
  return records.filter(record => isScoped(record) && record.node.important &&
    /^(?:transition|animation|scroll-behavior)(?:-|$)/.test(record.prop) &&
    !(atReducedPreference(record) && ['none', 'auto', '0s', '0ms'].includes(record.value)) &&
    !(record.file === 'motion.css' && mentions(record, '.theme-animating', '.is-success')) &&
    !(record.file === 'components.css' && (
      (record.prop === 'animation' && mentions(record, '.modal-open', '.frame-content')) ||
      (record.prop.startsWith('transition') && mentions(record, '.btn', '.input-calm-inset', '.glass-neumorph-card', '.table-calm'))
    ))).map(record => describe(record, 'new !important on a motion declaration'));
}

function checkLocalLegacyTransitions(records) {
  const expected = new Map([
    ['.muscle-region', 'fill 0.2s ease, stroke 0.2s ease, stroke-width 0.2s ease, filter 0.2s ease'],
    ['.muscle-tooltip', 'opacity 0.15s ease, visibility 0.15s ease'],
    ['.legend-item', 'background-color 0.15s ease'],
    ['.legend-checkbox', 'background-color 0.15s ease, border-color 0.15s ease'],
    ['.legend-group-header', 'background-color 0.15s ease'],
    ['.workout-estimate-fatigue-nudge-btn', 'background 160ms ease, border-color 160ms ease, color 160ms ease'],
    ['.workout-estimate-trace-action', 'background 160ms ease, border-color 160ms ease, color 160ms ease'],
  ]);
  const found = records.filter(record => record.file === 'pages-workout-plan.css' &&
    record.prop.startsWith('transition') && expected.has(record.head));
  return [...expected].flatMap(([selector, value]) => {
    const rules = found.filter(record => record.head === selector);
    if (rules.length === 1 && rules[0].prop === 'transition' &&
        normalized(rules[0].value) === normalized(value)) return [];
    if (rules.length) return rules.map(rule => describe(rule, `legacy Plan timing must remain ${value}`));
    return [`pages-workout-plan.css ${selector} lost its existing local transition`];
  });
}

function walkFiles(directory, extensions) {
  return fs.readdirSync(directory, { withFileTypes: true }).flatMap(entry => {
    const file = path.join(directory, entry.name);
    if (entry.isDirectory()) return walkFiles(file, extensions);
    return extensions.includes(path.extname(file)) ? [file] : [];
  });
}

function checkSlowToken(root) {
  const source = [
    ...walkFiles(path.join(root, 'static/css'), ['.css']),
    ...walkFiles(path.join(root, 'scss'), ['.scss']),
    ...walkFiles(path.join(root, 'templates'), ['.html']),
    ...walkFiles(path.join(root, 'static/js'), ['.js']).filter(file => !file.endsWith('.test.js')),
  ];
  return source.flatMap(file => fs.readFileSync(file, 'utf8').replace(/\/\*[\s\S]*?\*\//g, comment =>
    comment.replace(/[^\n]/g, ' ')).split('\n').flatMap((line, index) =>
    /--dur-slow\b/.test(line) ? [`${path.relative(root, file)}:${index + 1} retired --dur-slow: ${line.trim()}`] : []));
}

function inventory(root) {
  const base = fs.readFileSync(path.join(root, 'templates/base.html'), 'utf8');
  const links = html => [...html.matchAll(/filename=['"]css\/([^'"]+\.css)['"]/g)].map(match => match[1]);
  const shared = links(base).filter(file => file !== 'bootstrap.custom.min.css');
  const routeBundles = [];
  const foundModals = [];
  for (const file of walkFiles(path.join(root, 'templates'), ['.html'])) {
    const html = fs.readFileSync(file, 'utf8');
    const relative = path.relative(path.join(root, 'templates'), file).replaceAll(path.sep, '/');
    routeBundles.push(...links(html).filter(file => file.startsWith('pages-')));
    for (const [tag] of html.matchAll(/<div\b[^>]*\bclass=["'][^"']*\bmodal\s+fade\b[^"']*["'][^>]*>/g)) {
      const id = tag.match(/\bid=["']([^"']+)["']/)?.[1];
      foundModals.push(`${relative}#${id}`);
    }
  }
  const expectedModals = Object.entries(modalOwners).flatMap(([template, ids]) => ids.map(id => `${template}#${id}`));
  const issues = [];
  if (JSON.stringify(shared.toSorted()) !== JSON.stringify(sharedSheets.toSorted())) issues.push(`unexpected global app CSS inventory ${shared}`);
  if (JSON.stringify(foundModals.toSorted()) !== JSON.stringify(expectedModals.toSorted())) issues.push(`fading modal owners changed: ${foundModals.sort().join(', ')}`);
  const cssBeforeRoutes = links(base.split('{% block page_css %}', 1)[0]).filter(file => shared.includes(file));
  const cssAfterRoutes = shared.slice(cssBeforeRoutes.length);
  const css = Object.fromEntries([...cssBeforeRoutes, ...new Set(routeBundles), ...cssAfterRoutes].map(file => [
    file, fs.readFileSync(path.join(root, 'static/css', file), 'utf8'),
  ]));
  return { css, issues };
}

function checkFeedbackOwners(root) {
  const owners = [
    ['workout-plan-add-exercise.js', /classList\.add\(['"]is-success['"]\)/, /fa-spin[^>]*>\s*<\/i>\s*Adding/],
    ['workout-plan-replacement.js', /classList\.add\(['"]row-swapped['"]\)/, /getSwapButtonLoadingMarkup\(\)/],
    ['workout-controls-animation.js', /classList\.add\(['"]value-changed['"]\)/],
    ['workout-plan-table.js', /classList\.add\(['"]superset-partner-dragging['"]\)/, /classList\.remove\(['"]superset-partner-dragging['"]\)/],
    ['muscle-selector.js', /class=["']skeleton["']/],
    ['fetch-wrapper.js', /\.id = ['"]global-loading-indicator['"]/, /class=["']spinner-border\b/],
    ['workout-log.js', /fa-spin[^>]*>\s*<\/i>\s*Importing/, /fa-spin[^>]*>\s*<\/i>\s*Clearing/],
    ['backup-center.js', /fa-spin[^>]*>\s*<\/i>\s*Working/, /fa-spin[^>]*>\s*<\/i>\s*Saving/],
  ];
  return owners.flatMap(([file, ...cues]) => {
    const source = fs.readFileSync(path.join(root, 'static/js/modules', file), 'utf8');
    return cues.filter(cue => !cue.test(source)).map(cue => `${file} lost the feedback hook ${cue}`);
  });
}

function checkInlineTokenReassignments(root) {
  const assignToken = /\bsetProperty\(\s*['"]--(?:dur-fast|dur-base|ease-out)['"]|--(?:dur-fast|dur-base|ease-out)\s*:/;
  const sources = [
    ...walkFiles(path.join(root, 'templates'), ['.html']),
    ...walkFiles(path.join(root, 'static/js'), ['.js']).filter(file => !file.endsWith('.test.js')),
  ];
  return sources.flatMap(file => fs.readFileSync(file, 'utf8').split('\n').flatMap((line, index) =>
    assignToken.test(line) ? [`${path.relative(root, file)}:${index + 1} scoped motion token cannot be reassigned`] : []));
}

function applicationReport(root) {
  const { css, issues } = inventory(root);
  const { records, keyframes } = parseSheets(css);
  return {
    inventory: issues,
    d19: checkTransitions(records),
    tokens: [...checkTokenReassignments(records), ...checkInlineTokenReassignments(root)],
    retireSlow: checkSlowToken(root),
    d20: checkDecoration(records, keyframes),
    d22: checkOverlayChannels(records),
    functional: [...checkFunctionalFeedback(records, keyframes), ...checkFeedbackOwners(root)],
    reduction: checkReduction(records),
    compositor: checkCompositor(records),
    importance: checkMotionImportance(records),
    legacy: checkLocalLegacyTransitions(records),
  };
}

if (require.main === module) {
  const [mode, argument] = process.argv.slice(2);
  if (mode === 'app') {
    process.stdout.write(JSON.stringify(applicationReport(path.resolve(argument))));
  } else if (mode === 'fixture') {
    const { records } = parseSheets(JSON.parse(fs.readFileSync(0, 'utf8')));
    process.stdout.write(JSON.stringify([...checkTransitions(records), ...checkTokenReassignments(records)]));
  } else {
    throw new Error('expected app <root> or fixture');
  }
}
