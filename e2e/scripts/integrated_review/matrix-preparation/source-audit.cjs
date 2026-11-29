const assert = require('node:assert/strict');
const { execFileSync } = require('node:child_process');
const { createHash } = require('node:crypto');
const fs = require('node:fs');
const path = require('node:path');
const postcss = require('postcss');
const scss = require('postcss-scss');
const selectors = require('postcss-selector-parser');
const stylelint = require('stylelint');
const { localGlyphIndex } = require('./glyphs.cjs');

const root = path.resolve(__dirname, '../../../..');
const navigationMerge = '5668cfa3c2d7b6ba1a7c180dd2245e56613b1600';
const controls = {
  'workout-log': '5dc83cef77c16ac59c84ca421da6f41cb414ab2b',
  'workout-plan': '8b023d1a458752e58d64274333d1307648767705',
  'weekly-summary': navigationMerge,
  'session-summary': navigationMerge,
  fatigue: navigationMerge,
  progression: 'be40b2af08b3efa96b40c7f195d7066ebc433d80',
  'body-composition': '39531bb32b9a085417be5967cde2740a00c930fd',
  backup: '39531bb32b9a085417be5967cde2740a00c930fd',
  'volume-splitter': 'a5099f579abd9beaf48a7781f2e7a53c50b93cba',
  'user-profile': 'd8d0c8df89849fc4e7f1977688feabe524a4b024',
  welcome: '1871fe2a28a71e8ab78840b6deddccb0d19bbee6',
};
const fullOID = /^[0-9a-f]{40}$/;
const shared = /^(?:ui-|btn(?:$|-)|badge(?:$|-)|modal(?:$|-)|card(?:$|-)|form-(?:control|select|label|check)|table(?:$|-)|tbl(?:$|[-_])|frame-calm|input-calm|button-calm|summary-table(?:$|-))/;
const logRetired = /^(?:tbl|frame-header|collapsible-frame|metric-lane|form-control|badge|container-fluid|page-header)$/;
const fatigueSelector = /\.fatigue(?:-|__)[-\w]*/;
const compiledPath = 'static/css/bootstrap.custom.min.css';
const sharedFiles = ['tokens.css', 'base.css', 'layout.css', 'components.css', 'theme-dark.css', 'a11y.css',
  'navbar.css', 'motion.css'].map(name => 'static/css/' + name);

function git(...args) {
  return execFileSync('git', args, { cwd: root, maxBuffer: 32e6 });
}

function exactCommit(value) {
  assert.match(value, fullOID);
  assert.equal(git('rev-parse', '--verify', `${value}^{commit}`).toString().trim(), value);
  return value;
}

function filesAt(revision, dir) {
  return git('ls-tree', '-r', '-z', '--name-only', revision, '--', dir).toString().split('\0').filter(Boolean);
}

function blob(revision, file) {
  const rows = git('ls-tree', revision, '--', file).toString().trim().split('\n');
  assert.equal(rows.length, 1);
  const entry = /^(?:100644|100755) blob ([0-9a-f]{40})\t([^\r\n]+)$/.exec(rows[0]);
  assert.ok(entry && entry[2] === file, `Expected one regular blob for ${revision} ${file}`);
  return git('cat-file', 'blob', entry[1]);
}

function digest(value) {
  return createHash('sha256').update(value).digest('hex');
}

function ancestry(node) {
  const parents = [];
  for (let parent = node; parent && parent.type !== 'root'; parent = parent.parent) {
    if (parent.type === 'atrule') parents.unshift({ at: `@${parent.name} ${parent.params}` });
    if (parent.type === 'rule') parents.unshift({ selector: parent.selector });
  }
  return parents;
}

function selectorBranches(parents) {
  let branches = [{ classes: [], ids: [], selectorMatches: [], themed: false, path: [] }];
  for (const section of parents.filter(parent => parent.selector)) {
    const groups = selectors().astSync(section.selector).nodes.map(branch => {
      const classes = [];
      const ids = [];
      const selectorMatches = [];
      let themed = false;
      const record = (node, symbols) => {
        symbols.push(node.value);
        const pseudos = [];
        for (let parent = node.parent; parent !== branch; parent = parent.parent) {
          if (parent.type === 'pseudo') pseudos.unshift(parent.value);
        }
        selectorMatches.push({ type: node.type, name: node.value, pseudos });
      };
      branch.walkClasses(node => record(node, classes));
      branch.walkIds(node => record(node, ids));
      branch.walkAttributes(node => { if (node.attribute === 'data-theme') themed = true; });
      return { classes, ids, selectorMatches, themed, selector: branch.toString() };
    });
    branches = branches.flatMap(parent => groups.map(branch => ({ classes: [...parent.classes, ...branch.classes],
      ids: [...parent.ids, ...branch.ids], selectorMatches: [...parent.selectorMatches, ...branch.selectorMatches],
      themed: parent.themed || branch.themed, path: [...parent.path, branch.selector] })));
  }
  return branches;
}

function scanSource(source, file) {
  const tree = (file.endsWith('.scss') ? scss : postcss).parse(source, { from: file });
  const important = [];
  const declarations = [];
  const selectorsWithDeclarations = [];
  const c8 = [];
  const logC9 = [];
  const clearLogModalRules = [];
  const compiled = { fatigue: [], unrelated: [] };
  tree.walkDecls(node => {
    const declaration = { parents: ancestry(node), property: node.prop, value: node.value, file,
      important: Boolean(node.important), line: node.source.start.line, column: node.source.start.column };
    declarations.push(declaration);
    if (node.important) important.push(declaration);
  });
  const visit = rule => {
    const parents = ancestry(rule);
    const ownDeclarations = rule.nodes.filter(node => node.type === 'decl')
      .map(node => ({ property: node.prop, value: node.value, important: Boolean(node.important),
        line: node.source.start.line, column: node.source.start.column }));
    for (const branch of selectorBranches(parents)) {
      const report = { file, line: rule.source.start?.line ?? 1, column: rule.source.start?.column ?? 1, parents,
        selectorPath: branch.path, declarations: ownDeclarations, ...branch };
      if (ownDeclarations.length) selectorsWithDeclarations.push(report);
      if (branch.themed && branch.classes.some(name => name.startsWith('ui-'))) c8.push(report);
      if (file.endsWith('/pages-workout-log.css')) {
        if (branch.ids.includes('clearLogModal')) clearLogModalRules.push(report);
        else if (branch.classes.some(name => logRetired.test(name)) || ownDeclarations.some(item => item.important)) logC9.push(report);
      }
      if (file === compiledPath && rule.type === 'rule') {
        const branchKind = branch.path.some(item => fatigueSelector.test(item)) ? 'fatigue' : 'unrelated';
        compiled[branchKind].push([parents.filter(item => item.at), branch.path,
          ownDeclarations.map(({ property, value, important }) => [property, value, important])]);
      }
    }
  };
  tree.walkRules(visit);
  tree.walkAtRules(at => { if (at.nodes?.some(node => node.type === 'decl')) visit(at); });
  if (tree.nodes.some(node => node.type === 'decl')) visit(tree);
  return { source, important, declarations, selectorsWithDeclarations, c8, logC9, clearLogModalRules, compiled };
}

function scan(revision, file) {
  return scanSource(blob(revision, file).toString('utf8'), file);
}

function indexOwners(sources) {
  const index = new Map();
  for (const source of sources) for (const rule of source.selectorsWithDeclarations) {
    if (rule.file === compiledPath && rule.selectorPath.some(selector => fatigueSelector.test(selector))) continue;
    const rules = [
      ...rule.selectorMatches.map(symbol => [symbol.type + ':' + symbol.name, { pseudos: symbol.pseudos }]),
      ...rule.declarations.filter(item => item.property.startsWith('--')).map(item => ['property:' + item.property, item]),
    ];
    for (const [key, evidence] of rules) {
      const items = index.get(key) ?? [];
      items.push({ file: rule.file, line: rule.line, column: rule.column, selectorPath: rule.selectorPath,
        atRules: rule.parents.filter(item => item.at), evidence });
      index.set(key, items);
    }
  }
  return index;
}

function ownership(scanned, ownerIndex) {
  const entries = scanned.selectorsWithDeclarations.flatMap(rule => {
    const sharedSelectors = rule.selectorMatches.map(match => ({
      ...match, key: match.type + ':' + match.name,
      family: match.type === 'class' && shared.test(match.name),
    })).filter(match => match.family || ownerIndex.has(match.key));
    const assignedProperties = rule.declarations.filter(item => item.property.startsWith('--'))
      .map(item => ({ ...item, key: 'property:' + item.property, ownerFound: ownerIndex.has('property:' + item.property) }));
    if (!sharedSelectors.length && !assignedProperties.length) return [];
    return [{ ...rule, sharedSelectors, assignedProperties }];
  });
  const used = [...new Set(entries.flatMap(entry => [...entry.sharedSelectors, ...entry.assignedProperties].map(item => item.key)))];
  return { entries, referencedOwners: Object.fromEntries(used.filter(key => ownerIndex.has(key)).map(key => [key, ownerIndex.get(key)])) };
}

function unmatched(before, after) {
  const key = row => JSON.stringify([row.parents, row.property, row.value]);
  const count = new Map();
  for (const row of before) count.set(key(row), (count.get(key(row)) || 0) + 1);
  return after.filter(row => {
    const id = key(row);
    const available = count.get(id) || 0;
    if (!available) return true;
    count.set(id, available - 1);
    return false;
  });
}

function navigation(head, archivedSource) {
  const files = ['7-days.gif', 'dividers.gif', 'icons8-bench-press.gif', 'icons8-growth.gif', 'icons8-to-do.gif',
    'notebook.gif', 'icons8-session-50.png'];
  const templates = filesAt(head, 'templates').filter(file => file.endsWith('.html'));
  assert.ok(templates.length);
  const retiredReferences = [];
  for (const file of templates) for (const [index, line] of blob(head, file).toString('utf8').split(/\r?\n/).entries()) {
    for (const name of files.filter(name => line.includes(name))) retiredReferences.push({ file, line: index + 1, name });
  }
  const retained = files.map(name => {
    const file = `static/images/${name}`;
    const data = blob(head, file);
    return { file, bytes: data.length, sha256: digest(data), matchesNavigationMerge: data.equals(blob(navigationMerge, file)) };
  });
  const test = blob(head, 'tests/test_visual_selector_contracts.py').toString('utf8');
  const mapping = /^NAVIGATION = \(([^]*?)^\)/m.exec(test)[1];
  const expectedFontHash = /^SOLID_FONT_SHA256 = "([0-9a-f]{64})"/m.exec(test)[1];
  const css = blob(head, 'static/vendor/fontawesome/css/all.min.css').toString('utf8');
  const font = 'static/vendor/fontawesome/webfonts/fa-solid-900.woff2';
  const fontHash = digest(blob(head, font));
  assert.equal(fontHash, digest(fs.readFileSync(path.join(archivedSource, font))));
  const index = localGlyphIndex(path.join(archivedSource, font));
  const signedMap = [...mapping.matchAll(/\("(nav-[\w-]+)", "([^\"]+)", "([^\"]+)", "([\w-]+)", "([\da-f]+)", (\d+)\)/g)]
    .map(([, id, href, label, glyph, code, expected]) => ({ id, href, label, glyph, code, expected: Number(expected),
      cssCode: new RegExp(`\\.fa-${glyph}:before\\{content:"\\\\${code}"`).test(css), glyphIndex: index(parseInt(code, 16)) }));
  const packaging = blob(head, 'tests/test_package_asset_staging.py').toString('utf8').includes('static/images/icons8-session-50.png');
  return { checkedTemplates: templates.length, retiredReferences, retained, packaging, fontHash, expectedFontHash, signedMap,
    pass: retiredReferences.length === 0 && retained.every(item => item.bytes > 0 && item.matchesNavigationMerge) &&
    packaging && fontHash === expectedFontHash && new Set(signedMap.map(item => item.id)).size === 12 &&
    signedMap.every(item => item.cssCode && item.glyphIndex === item.expected && item.glyphIndex > 0) };
}

async function lint(file, source) {
  const data = await stylelint.lint({ code: source, codeFilename: path.join(root, file), quietDeprecationWarnings: true });
  const result = data.results[0];
  assert.equal(result.invalidOptionWarnings.length, 0);
  assert.equal(result.parseErrors.length, 0);
  return result.warnings.map(({ severity, rule, line, column, text }) => ({ severity, rule, line, column, text }));
}

async function main() {
  const run = fs.realpathSync(process.argv[2]);
  assert.equal(path.dirname(run), __dirname);
  assert.match(path.basename(run), /^run-/);
  const manifest = JSON.parse(fs.readFileSync(path.join(run, 'source.json'), 'utf8'));
  const head = exactCommit(manifest.head);
  const incoming = exactCommit(manifest.homeSquash);
  const deltas = {};
  const c8 = [];
  const all = new Set(filesAt(head, 'static/css').filter(file => file.endsWith('.css') && !file.endsWith('.min.css')));
  all.delete('static/css/tokens.css');
  all.add('scss/_fatigue.scss');
  const analyzed = new Map([...all].map(file => [file, scan(head, file)]));
  for (const item of analyzed.values()) c8.push(...item.c8);
  const compiled = scan(head, compiledPath);
  const compiledIncoming = scan(incoming, compiledPath);
  c8.push(...compiled.c8);
  const log = analyzed.get('static/css/pages-workout-log.css');
  const ownerCache = new Map();
  function owners(revision) {
    if (!ownerCache.has(revision)) {
      const tracked = new Set(filesAt(revision, 'static/css'));
      ownerCache.set(revision, indexOwners([...sharedFiles, compiledPath].filter(file => tracked.has(file))
        .map(file => scan(revision, file))));
    }
    return ownerCache.get(revision);
  }
  for (const [group, control] of Object.entries(controls)) {
    exactCommit(control);
    const file = group === 'fatigue' ? 'scss/_fatigue.scss' : `static/css/pages-${group}.css`;
    const before = scan(control, file);
    const base = scan(incoming, file);
    const after = analyzed.get(file);
    deltas[group] = { file, control, incoming, head, controlCount: before.important.length, incomingCount: base.important.length,
      deliveredCount: after.important.length, addedFromGroupControl: unmatched(before.important, after.important),
      addedFromIncoming: unmatched(base.important, after.important), removedFromIncoming: unmatched(after.important, base.important),
      remainingImportant: after.important,
      declarationInventory: { control: before.declarations, incoming: base.declarations, head: after.declarations },
      sharedFamilyAndTokenReferences: { control: ownership(before, owners(control)),
        incoming: ownership(base, owners(incoming)), head: ownership(after, owners(head)) },
      lint: { control: await lint(file, before.source), incoming: await lint(file, base.source), head: await lint(file, after.source) } };
  }
  const compiledDigest = tree => Object.fromEntries(Object.entries(tree.compiled)
    .map(([key, values]) => [key, { selectorCount: values.length, sha256: digest(JSON.stringify(values)) }]));
  const report = {
    head, incoming, stylelintAndSelectorToolchain: manifest.inputs['package-lock.json'],
    stylelintConfigSha256: digest(fs.readFileSync(path.join(root, '.stylelintrc.json'))), deltas, c8,
    logC9: { outsideClearLogModal: log.logC9, importantCount: log.important.length,
      checkedFrameCeiling: 242, pass: log.logC9.length === 0 && log.important.length < 242 },
    currentLog: { importantCount: log.important.length, clearLogModalRules: log.clearLogModalRules,
      pass: log.important.length === 0 && log.clearLogModalRules.length === 0 },
    fatigueCompilation: { importPath: 'scss/custom-bootstrap.scss', source: 'scss/_fatigue.scss', emitted: compiledPath,
      importPresent: /^@import "fatigue";/m.test(blob(head, 'scss/custom-bootstrap.scss').toString('utf8')),
      incoming: compiledDigest(compiledIncoming), head: compiledDigest(compiled),
      sourceOwnership: ownership(analyzed.get('scss/_fatigue.scss'), owners(head)),
      emittedOwnership: ownership({ selectorsWithDeclarations: compiled.selectorsWithDeclarations
        .filter(rule => rule.selectorPath.some(selector => fatigueSelector.test(selector))) }, owners(head)) },
    navigation: navigation(head, path.join(run, 'source')),
    sharedOwnershipReview: 'pending independent declaration-and-state review',
  };
  fs.writeFileSync(path.join(run, 'source-audit.json'), JSON.stringify(report, null, 2) + '\n');
  console.log(JSON.stringify({ head, c8: c8.length, logC9: report.logC9.pass, currentLog: report.currentLog.pass,
    navigation: report.navigation.pass,
    sourceFindingsRequiringReview: Object.values(deltas).flatMap(group => group.addedFromGroupControl).length }));
}

if (require.main === module) main().catch(error => { console.error(error); process.exitCode = 1; });

module.exports = { indexOwners, ownership, scanSource };
