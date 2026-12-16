'use strict';
// Evaluates pieces of e2e/scripts/contrast/contrast-probe.cjs from its source text,
// with stubs, so the expected case list and the verifier's message table can be
// bound to the unmodified probe (#921, E15). The probe itself never runs: it starts
// a browser when it is required, so it is read as text and nothing is required from it.
//
//   node tests/contrast_probe_source.cjs planned    -> {incoming: [...], candidate: [...]}
//   node tests/contrast_probe_source.cjs key        -> {line, text}  (the key expression in scenario())
//   node tests/contrast_probe_source.cjs callsites  -> {expectContrast: [...], legacyWarning: [...]}
//                                                     each entry also names its enclosing `function`
//   node tests/contrast_probe_source.cjs calls      -> {<top-level function>: [<top-level functions it calls>]}
//   node tests/contrast_probe_source.cjs errors     -> [{name, criteria, measured, stack}, ...]
//
// Every command prints one JSON document and exits 0, or prints the reason to
// stderr and exits 1.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');

const PROBE = path.resolve(__dirname, '..', 'e2e', 'scripts', 'contrast', 'contrast-probe.cjs');
const source = fs.readFileSync(PROBE, 'utf8').replace(/\r\n/g, '\n');

function lineOf(index) {
    return source.slice(0, index).split('\n').length;
}

// The top-level function that starts at `header`, up to its closing brace in column 0.
function functionText(header) {
    const start = source.indexOf(header);
    if (start < 0) throw new Error(`probe has no ${header}`);
    const end = source.indexOf('\n}\n', start);
    if (end < 0) throw new Error(`probe ${header} has no closing brace in column 0`);
    return source.slice(start, end + 3);
}

// Every journey the probe declares, as a stub whose `.name` is the journey's name.
function journeyStubs() {
    const names = [...source.matchAll(/^async function (\w+)\(page, base, evidence\)/gm)].map(match => match[1]);
    if (names.length === 0) throw new Error('probe declares no journeys');
    return names.map(name => `function ${name}() {}`).join('\n');
}

// The probe's own key expression (`const key = [...]` inside scenario()).
function keyExpression() {
    const header = 'async function scenario(';
    const scenario = functionText(header);
    const found = [...scenario.matchAll(/^\s*const key = (.+);$/gm)];
    if (found.length !== 1) throw new Error(`scenario() has ${found.length} key expressions`);
    return { line: lineOf(source.indexOf(header) + found[0].index + found[0][0].indexOf('const key')), text: found[0][1] };
}

function keyFunction() {
    return new Function('journey', 'width', 'theme', 'scale', 'variant', 'focused', `return ${keyExpression().text};`);
}

// Every top-level function, as [name, start offset, text].
function topLevelFunctions() {
    return [...source.matchAll(/^(?:async )?function (\w+)\(/gm)].map(match => {
        const end = source.indexOf('\n}\n', match.index);
        if (end < 0) throw new Error(`probe ${match[1]} has no closing brace in column 0`);
        return [match[1], match.index, source.slice(match.index, end + 3)];
    });
}

function enclosingFunction(index) {
    const found = topLevelFunctions().filter(([, start, text]) => index >= start && index < start + text.length);
    if (found.length !== 1) throw new Error(`offset ${index} lies in ${found.length} top-level functions`);
    return found[0][0];
}

// For each top-level function, the other top-level functions it calls by name.
function calls() {
    const functions = topLevelFunctions();
    const names = functions.map(([name]) => name);
    return Object.fromEntries(functions.map(([name, , text]) => {
        const body = text.slice(text.indexOf('{'));
        return [name, names.filter(other => other !== name && new RegExp(`\\b${other}\\(`).test(body))];
    }));
}

function planned() {
    const body = functionText('function plannedCases(');
    const key = keyFunction();
    const result = {};
    for (const phase of ['incoming', 'candidate']) {
        const cases = new Function(`${journeyStubs()}\n${body}\nreturn plannedCases(${JSON.stringify(phase)}, false);`)();
        result[phase] = cases.map(item => ({
            key: key(item.journey, item.width, item.theme, item.scale, item.variant, item.focused),
            journey: item.journey.name,
            width: item.width,
            theme: item.theme,
            scale: item.scale,
            variant: item.variant,
            focused: item.focused,
            criteria: item.criteria,
        }));
    }
    return result;
}

const CALL = /expectContrast\(\s*[\w.]+\s*,\s*'(old|readable)'\s*,\s*'([^']+)'\s*\)/g;
const LEGACY_WARNING = /assert\.ok\(evidence\.legacy\.minimum < 4\.5, '([^']+)'\);/g;

function callsites() {
    const calls = [...source.matchAll(CALL)];
    // One `expectContrast(` is the definition. Any other occurrence the pattern above
    // does not read would be a reading the verifier's table cannot see.
    const mentions = source.split('expectContrast(').length - 1;
    if (calls.length !== mentions - 1) {
        throw new Error(`probe mentions expectContrast( ${mentions} times but ${calls.length} calls match the call shape`);
    }
    return {
        expectContrast: calls.map(match => ({ name: match[2], criteria: match[1], line: lineOf(match.index),
            function: enclosingFunction(match.index) })),
        legacyWarning: [...source.matchAll(LEGACY_WARNING)].map(match => ({ message: match[1], line: lineOf(match.index),
            function: enclosingFunction(match.index) })),
    };
}

function stackOf(action) {
    try {
        action();
    } catch (error) {
        return error.stack;
    }
    throw new Error('the probe assertion did not throw');
}

// A value that misses each criterion, distinct per criterion so a test can tell
// which reading a measured value came from.
const MISSING = { old: 4.6123, readable: 3.2109 };

function errors() {
    const expectContrast = new Function('assert', 'validatePaint',
        `${functionText('function expectContrast(')}\nreturn expectContrast;`)(assert, reading => reading);
    const found = callsites().expectContrast.map(({ name, criteria }) => ({
        name, criteria, measured: MISSING[criteria],
        stack: stackOf(() => expectContrast(MISSING[criteria], criteria, name)),
    }));
    const statement = [...source.matchAll(LEGACY_WARNING)];
    if (statement.length !== 1) throw new Error(`probe has ${statement.length} legacy warning assertions`);
    const warning = new Function('assert', 'evidence', statement[0][0]);
    const measured = 4.6234;
    found.push({
        name: statement[0][1], criteria: 'old', measured,
        stack: stackOf(() => warning(assert, { legacy: { minimum: measured } })),
    });
    return found;
}

const commands = { planned, key: keyExpression, callsites, calls, errors };
const command = commands[process.argv[2]];
if (!command) {
    process.stderr.write(`usage: node ${path.basename(__filename)} ${Object.keys(commands).join('|')}\n`);
    process.exit(1);
}
try {
    process.stdout.write(JSON.stringify(command()));
} catch (error) {
    process.stderr.write(`${error.stack}\n`);
    process.exit(1);
}
