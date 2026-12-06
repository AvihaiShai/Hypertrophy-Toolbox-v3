// @vitest-environment jsdom
//
// Packet B of Testing Strategy Phase 3 step 12
// (https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/d9ff09105f6af769c64d33719017a475f05a7522/docs/testing_phase3/STEP12_JS_UNIT_GATE0.md §10).
//
// Covers showToast()'s legacy dispatch, the request-ID gate, default copy,
// String coercion, the inline action button, and call ordering. Case IDs
// B1..B45 map to §10.3 and the mutation matrix is §10.5 -- but see the
// KI-010 note below: §10.3's "47 cases" arithmetic and §10.5's kill sets
// are STALE as of the KI-010 fix and are annotated there, not here.
//
// Family IDs in the comments below use the a-d shorthand; the shipped case
// names interpolate the type instead, in describe.each row order:
// a = error, b = warning, c = success, d = info (so B45a is `B45-error`).
//
// KI-010 FIX, 2026-08-27. Gate 1 signed; plan and owner rulings in
// https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/52f88e048a09536b0f6af8d7d7a2bb6f23d0bd14/docs/toast_type_word_collision/PLANNING.md. B45 and B43 were
// CHARACTERIZATION cases pinning a defect; they are DELIBERATELY INVERTED
// here and parametrised over all four type words as B45a-d and B43a-d.
// B46a-d and B47a-d are new. If you are reviewing a diff that reverts the
// production fix, the red you see in this file is the INTENDED signal, not
// a regression.
//
// This module imports nothing, so there is deliberately no vi.mock here. Its
// only external dependency is the GLOBAL `bootstrap`, faked below (§10.4) --
// the first test in this repository to do so. Real Bootstrap is never
// imported: a Bootstrap upgrade is the visual and E2E tiers' problem, not
// this file's.
//
// toast.js has NO module-level mutable state (every binding in it is
// function-local, including `validTypes`), so there is deliberately no
// vi.resetModules() and no per-test re-import. §4.1 is discharged for this
// module by that fact, not by omission.
//
// TWO AUTHORING RULES APPLY TO EVERY CASE BELOW (§10.3):
//   1. No negative assertion stands alone. A bare not.toContain / not.toHaveBeen
//      passes just as happily when showToast() threw on line one and rendered
//      nothing. Every negative is paired with a positive proving the call ran.
//   2. Every legacy-signature case asserts the rendered BODY TEXT, not only the
//      class. `typeToClass[type] || 'bg-success'` means a BROKEN legacy branch
//      emits the same class a correct one does, so a class-only assertion
//      cannot tell "legacy dispatch ran" from "the fallback happened to agree".

import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import { showToast } from '../toast.js';

// Reduced from templates/base.html lines 236-263 (re-verified 2026-08-22).
// Kept because the module reads them: #liveToast's id (toast.js:261) and its
// EXACT at-rest class value (:314, :321), #toast-body's id (:255) and its position
// inside #liveToast (the nesting B40 depends on).
// Anchors re-measured 2026-08-27 against toast.js AS INTEGRATED (KI-011 + KI-010).
// The earlier :41/:88/:99/:35 reading predates KI-011 and the :80/:127/:138/:74
// reading applied KI-010's offset to it; neither resolves on the shipped file.
//
// Deliberately omitted, and safe to omit because toast.js never reads them:
//   data-testid="toast-container" (base.html:239)  - Playwright locators only
//   aria-live/aria-atomic on the CONTAINER (237-238) - owned by
//       e2e/ui-hardening.spec.ts:358-364 and the axe register
//   the container's inline style (241) and #liveToast's (248) - presentational;
//       jsdom does no layout, so neither could be asserted meaningfully
//
// The ABSENCE of any bg-* class here is load-bearing and is pinned by B42.
const TOAST_FIXTURE = `
<div class="position-fixed toast-container">
  <div id="liveToast" class="toast align-items-center text-white border-0"
       role="alert" aria-live="assertive" aria-atomic="true">
    <div class="d-flex">
      <div class="toast-body" id="toast-body"></div>
      <button type="button" class="btn-close btn-close-white me-2 m-auto"
              data-bs-dismiss="toast" aria-label="Close"></button>
    </div>
  </div>
</div>`;

let calls;              // the single ordered log, shared by every fake object
let currentInstance;    // what Toast.getInstance() returns; null by default.
                        // Read at CALL time, so a test may change it between
                        // showToast() returning and the action button click.
let errorSpy;           // the handle B38/B39/B40/B41 assert on

// Every fake method pushes onto ONE shared `calls` array rather than onto
// per-object counters. Because the OLD instance's dispose() and the NEW
// instance's constructor/show() append to the same array, the relative order of
// events across two different objects is directly readable. This is the only
// technique here that could not be expressed as independent per-method spies,
// and it is why a hand-written class is used rather than vi.fn() objects alone.
class FakeToast {
    constructor(element, options) {
        calls.push('construct');
        this.element = element;
        this.options = options;
        FakeToast.constructed.push(this);
    }
    show() { calls.push('show'); }
    hide() { calls.push('hide'); }
    dispose() { calls.push('dispose'); }
}
FakeToast.getInstance = () => {
    calls.push('getInstance');
    return currentInstance;
};

// An "already present" instance is a PLAIN OBJECT, never new FakeToast(...):
// constructing one would push 'construct' onto the log during arrange, before
// the module has done anything, and corrupt B27's and B36's expected arrays.
const makeInstance = () => ({
    show() { calls.push('show'); },
    hide() { calls.push('hide'); },
    dispose() { calls.push('dispose'); },
});

const liveToast = () => document.getElementById('liveToast');
const toastBody = () => document.getElementById('toast-body');

// The message span. toast.js:290-292 creates it and appends it to #toast-body,
// once, on the first render into an empty body (KI-011).
const messageSpan = () => toastBody().querySelector('span');
const bodyText = () => messageSpan()?.textContent;

// The action button, located through #liveToast and NEUTRAL about its direct
// parent (owner amendment, Gate 1, 2026-08-22). AMENDED 2026-08-27: the wipe
// defect this neutrality was reserved for (§10.7-R10) is FIXED. KI-011 (PR #426)
// removed the per-call `toastBody.innerHTML = ''` and moved the button into
// div.toast-action-slot, a CHILD of #toast-body, at :303-304. The neutrality is
// what let that relocation land without reding these cases, and it is kept for
// the same reason. These cases pin the button's TYPE, LABEL, ARIA-LABEL, GUARD
// and COERCION behavior; they must not pre-commit to a parent a fix could change.
//
// The fixture's own close button is excluded by its data-bs-dismiss attribute
// rather than by the action button's className -- :68's seven-class Bootstrap
// string is deliberately pinned by no case at any tier (§10.5), and matching on
// it here would smuggle that coupling in through the locator.
const actionButtons = () =>
    Array.from(liveToast().querySelectorAll('button:not([data-bs-dismiss="toast"])'));
const actionButton = () => actionButtons()[0] ?? null;

const bgClasses = () =>
    Array.from(liveToast().classList).filter((c) => c.startsWith('bg-')).sort();

const makeAction = (overrides = {}) => ({
    label: 'Undo',
    onClick: () => calls.push('onClick'),
    ...overrides,
});

beforeEach(() => {
    calls = [];
    currentInstance = null;
    // Static, so it MUST be reset per case or it accumulates across the file.
    FakeToast.constructed = [];
    errorSpy = vi.spyOn(console, 'error').mockImplementation(() => {});
    document.body.innerHTML = TOAST_FIXTURE;
    globalThis.bootstrap = { Toast: FakeToast };
});

afterEach(() => {
    delete globalThis.bootstrap;  // never leak the global into another file
    vi.restoreAllMocks();         // undoes the console.error spy
    document.body.innerHTML = '';
});

describe('showToast - modern signatures', () => {
    it('B1: success adds bg-success and renders the message', () => {
        showToast('success', 'Saved');
        expect(bgClasses()).toEqual(['bg-success']);
        expect(bodyText()).toBe('Saved');
    });

    it('B2: error adds bg-danger', () => {
        showToast('error', 'Nope');
        expect(bgClasses()).toEqual(['bg-danger']);
    });

    it('B3: warning adds bg-warning', () => {
        showToast('warning', 'Careful');
        expect(bgClasses()).toEqual(['bg-warning']);
    });

    it('B4: info adds bg-info', () => {
        showToast('info', 'FYI');
        expect(bgClasses()).toEqual(['bg-info']);
    });
});

// Rule 2: every row here asserts the rendered BODY TEXT, not only the class.
describe('showToast - legacy signature', () => {
    it('B5: a bare message dispatches to success and renders that message', () => {
        showToast('Bare message');
        expect(bodyText()).toBe('Bare message');   // NOT the word "success"
        expect(bgClasses()).toEqual(['bg-success']);
    });

    it('B6: (message, true) dispatches to error', () => {
        showToast('Broke', true);
        expect(bodyText()).toBe('Broke');
        expect(bgClasses()).toEqual(['bg-danger']);
    });

    it('B7: (message, false) dispatches to success', () => {
        // The class alone survives N1 -- typeToClass[type] || 'bg-success'
        // yields bg-success either way. Only the body text distinguishes them.
        showToast('Fine', false);
        expect(bodyText()).toBe('Fine');
        expect(bgClasses()).toEqual(['bg-success']);
    });

    it('B8: a non-boolean second argument is not an error flag', () => {
        // Also survives N1 on class alone; the body text is the kill.
        showToast('Msg', 'not-a-boolean');
        expect(bodyText()).toBe('Msg');
        expect(bgClasses()).toEqual(['bg-success']);
    });

    it('B9: an object third argument survives legacy normalisation', () => {
        showToast('Broke', true, { requestId: 'R1' });
        expect(bodyText()).toBe('Broke (Request ID: R1)');
        expect(bgClasses()).toEqual(['bg-danger']);
    });
});

describe('showToast - numeric options, both signatures', () => {
    it('B10: modern numeric third argument becomes the delay', () => {
        showToast('success', 'm', 5000);
        expect(FakeToast.constructed).toHaveLength(1);
        expect(FakeToast.constructed[0].options).toEqual({ delay: 5000 });
    });

    it('B11: legacy numeric third argument becomes the delay', () => {
        // Survives N1 on class AND on delay; only the body text is decisive.
        showToast('m', false, 5000);
        expect(FakeToast.constructed).toHaveLength(1);
        expect(FakeToast.constructed[0].options).toEqual({ delay: 5000 });
        expect(bodyText()).toBe('m');
        expect(bgClasses()).toEqual(['bg-success']);
    });
});

// This file is the SOLE exact-string guard for the two default-copy strings
// (owner ruling 3, Gate 1, 2026-08-22). A deliberate copy change MUST update
// these cases in the same PR; the red is the intended review signal, not an
// obstacle.
//
// Disclosed rather than dressed up: B15a/B15b pin a default that NO production
// call site can currently reach -- no caller passes a null message with type
// 'warning' or 'info'. That is the same "defensive but unreachable" idiom as
// the N13 equivalence, and it is recorded here so a reader does not mistake the
// coverage for reachability.
describe('showToast - default copy, one case per type', () => {
    it('B12: error + null message uses the error copy', () => {
        showToast('error', null);
        expect(bodyText()).toBe('An unexpected error occurred.');
    });

    it('B13: error + an explicitly supplied undefined message uses the error copy', () => {
        // ARITY IS LOAD-BEARING HERE, and this case is what pins it.
        //
        // The KI-010 predicate treats argument 2 as ABSENT via
        // `arguments.length < 2`, NOT via `message === undefined` (owner ruling
        // OD-6). So an explicitly supplied `undefined` is still a MODERN call and
        // still gets the error default copy on bg-danger. The rejected spelling
        // would have rendered 'error' on bg-SUCCESS here -- a modern error call
        // silently repainted green, which is why it was rejected.
        //
        // Contrast B43a: showToast('error') with NO second argument renders
        // 'error' on bg-success. The two calls differ only in arity.
        //
        // If showToast is ever rewritten with rest parameters, `arguments` is
        // unavailable in an arrow function -- carry the check across as
        // `args.length < 2` or this case and B43a stop disagreeing.
        showToast('error', undefined);
        expect(bodyText()).toBe('An unexpected error occurred.');
        expect(bgClasses()).toEqual(['bg-danger']);
    });

    it('B14: success + null message uses the non-error copy', () => {
        showToast('success', null);
        expect(bodyText()).toBe('Action completed successfully.');
    });

    it('B15a: warning + null message uses the non-error copy', () => {
        showToast('warning', null);
        expect(bodyText()).toBe('Action completed successfully.');
    });

    it('B15b: info + null message uses the non-error copy', () => {
        // One case per type, so a regression in one type cannot hide behind a
        // sibling's assertion inside a shared row.
        showToast('info', null);
        expect(bodyText()).toBe('Action completed successfully.');
    });
});

// B16/B17 pin a COERCION CONTRACT, not desired output.
describe('showToast - message coercion', () => {
    it('B16: a numeric message is stringified', () => {
        showToast('success', 42);
        expect(bodyText()).toBe('42');
    });

    it('B17: an object message renders as [object Object]', () => {
        // This pins what String() does TODAY, not what the product should show.
        // A future improvement that renders objects sensibly is EXPECTED to red
        // this case, and that red means "update the case", not "revert the
        // improvement".
        showToast('success', { a: 1 });
        expect(bodyText()).toBe('[object Object]');
    });

    it('B18: markup in a message is rendered as text, never as HTML', () => {
        showToast('success', '<b>x</b>');
        expect(bodyText()).toBe('<b>x</b>');
        expect(toastBody().querySelector('b')).toBeNull();
    });
});

// Every row asserts the EXACT full body text with toBe (rule 1), never
// not.toContain('Request ID') -- which would pass just as happily on a
// showToast() that died before rendering anything.
describe('showToast - request-ID gate', () => {
    it('B19: error + a request ID appends the suffix', () => {
        showToast('error', 'Nope', { requestId: 'R1' });
        expect(bodyText()).toBe('Nope (Request ID: R1)');
    });

    it('B20: success + a request ID does not', () => {
        showToast('success', 'Nope', { requestId: 'R1' });
        expect(bodyText()).toBe('Nope');
    });

    it('B21: warning + a request ID does not', () => {
        showToast('warning', 'Nope', { requestId: 'R1' });
        expect(bodyText()).toBe('Nope');
    });

    it('B22: info + a request ID does not', () => {
        showToast('info', 'Nope', { requestId: 'R1' });
        expect(bodyText()).toBe('Nope');
    });

    it('B23: error + an empty request ID does not', () => {
        // N10's predicted kill, but N10 reds four other cases too, so nothing
        // isolates this one.
        showToast('error', 'Nope', { requestId: '' });
        expect(bodyText()).toBe('Nope');
    });
});

describe('showToast - background class handling', () => {
    it('B24: a stale background class is removed', () => {
        liveToast().classList.add('bg-danger');
        showToast('success', 'm');
        expect(bgClasses()).toEqual(['bg-success']);
    });

    it('B25: all four stale classes are removed before info is added', () => {
        liveToast().classList.add('bg-success', 'bg-danger', 'bg-warning', 'bg-info');
        showToast('info', 'm');
        expect(bgClasses()).toEqual(['bg-info']);
    });

    it('B25b: all four stale classes are removed before success is added', () => {
        // This is the ONLY case in the matrix that distinguishes N31, a partial
        // classList.remove. MEASURED: B24 and B25 are both blind to it -- under
        // B25 (all four pre-set, then info) pristine and mutant both read
        // ["bg-info"]. The E2E tier cannot catch it either: ui-hardening.spec.ts
        // goes success -> error, and its not.toContain('bg-info') is vacuous
        // because bg-info was never set.
        liveToast().classList.add('bg-success', 'bg-danger', 'bg-warning', 'bg-info');
        showToast('success', 'm');
        expect(bgClasses()).toEqual(['bg-success']);
    });

    it('B26: a second toast clears the first message', () => {
        showToast('success', 'first');
        showToast('success', 'second');
        expect(toastBody().querySelectorAll('span')).toHaveLength(1);
        expect(bodyText()).toBe('second');
    });
});

// `calls` is a CUMULATIVE log for the whole test, not a per-phase one.
describe('showToast - dispose, construct, show ordering', () => {
    it('B27: an existing instance is disposed BEFORE the new one is constructed', () => {
        // The single deep-equality check pins both "dispose happened" and "it
        // happened before construction". That order IS the KI-004 mitigation,
        // so pinning it is the point: a refactor that preserves semantics but
        // reorders getInstance would red this case, and that red means "confirm
        // intent", not "flaky test".
        currentInstance = makeInstance();
        showToast('success', 'm');
        expect(calls).toEqual(['getInstance', 'dispose', 'construct', 'show']);
    });

    it('B28: with no existing instance there is no dispose', () => {
        showToast('success', 'm');
        expect(calls).toEqual(['getInstance', 'construct', 'show']);
    });

    it('B29: the constructor receives the element and the default delay', () => {
        showToast('success', 'm');
        expect(FakeToast.constructed).toHaveLength(1);
        expect(FakeToast.constructed[0].element).toBe(liveToast());
        expect(FakeToast.constructed[0].options).toEqual({ delay: 3000 });
        expect(calls.filter((c) => c === 'show')).toHaveLength(1);
    });
});

// PLACEMENT-NEUTRAL BY OWNER AMENDMENT (Gate 1, 2026-08-22).
//
// These cases require the action button to exist WITHIN #liveToast and enforce
// its type, label, aria-label, guard and coercion behavior. They deliberately
// do NOT pin its direct parent.
//
// AMENDED 2026-08-27 (Packet U3a integration). This block used to read "toast.js
// appends it to #toast-body today, and that is exactly the implementation detail
// implicated in the measured wipe defect (§10.7-R10): the body clear means any
// subsequent toast from anywhere destroys the button ... That defect is PINNED,
// NOT FIXED". BOTH HALVES ARE NOW FALSE, and the amendment is prose, not a
// re-numbering:
//   - KI-011 (PR #426, 5b35966) FIXED the wipe. There is no per-call
//     toastBody.innerHTML clear any more; :289 replaceChildren() runs only on the
//     first render into an empty body.
//   - The button no longer goes into #toast-body directly. :303-304 appends it
//     into div.toast-action-slot, a CHILD of #toast-body.
// The placement-neutrality below is exactly what let that relocation land green,
// which is the whole reason the parent is not asserted -- so it is KEPT, and the
// six cases stayed green through KI-011 and through this packet's ten mutation
// arms. The original defect narrative is preserved in §10.7-R10 as history.
describe('showToast - action button construction', () => {
    it('B30: a valid action appends a button inside #liveToast', () => {
        showToast('success', 'm', { action: makeAction({ label: 'Activate' }) });
        expect(actionButtons()).toHaveLength(1);
        expect(actionButton().type).toBe('button');
        expect(actionButton().textContent).toBe('Activate');
    });

    it('B31: action.ariaLabel becomes the accessible name', () => {
        // An a11y assertion, deliberately in scope. What is OUT of scope is
        // live-region and role semantics -- role="alert", aria-live,
        // aria-atomic -- which toast.js never touches and which
        // ui-hardening.spec.ts, accessibility.spec.ts and the axe register own.
        showToast('success', 'm', {
            action: makeAction({ label: 'Activate', ariaLabel: 'Activate this plan' }),
        });
        expect(actionButton().getAttribute('aria-label')).toBe('Activate this plan');
    });

    it('B32: with no ariaLabel the attribute is absent, not "undefined"', () => {
        showToast('success', 'm', { action: makeAction({ label: 'Activate' }) });
        // Non-null FIRST, so the negative below cannot pass on a missing button.
        expect(actionButton()).not.toBeNull();
        expect(actionButton().hasAttribute('aria-label')).toBe(false);
    });

    it('B33: a non-function onClick appends no button', () => {
        showToast('success', 'm', { action: { label: 'Activate', onClick: 'nope' } });
        expect(actionButtons()).toHaveLength(0);
        // Paired positives: the call ran to completion and nothing errored.
        expect(bodyText()).toBe('m');
        expect(errorSpy).not.toHaveBeenCalled();
    });

    it('B34: a falsy label appends no button', () => {
        showToast('success', 'm', { action: makeAction({ label: '' }) });
        expect(actionButtons()).toHaveLength(0);
        expect(bodyText()).toBe('m');
        expect(errorSpy).not.toHaveBeenCalled();
    });

    it('B35: a numeric label is stringified', () => {
        // Like B16/B17, this pins String coercion, not desired output.
        showToast('success', 'm', { action: makeAction({ label: 5 }) });
        expect(actionButton().textContent).toBe('5');
    });
});

describe('showToast - action button click behavior', () => {
    it('B36: the click hides the live instance BEFORE running onClick', () => {
        showToast('success', 'm', { action: makeAction() });
        // Arranged AFTER showToast() returns, for fidelity rather than
        // bookkeeping: setting it before means the module DISPOSES that
        // instance at :105, and a disposed instance is not what production's
        // getInstance returns when the user clicks moments later. This models
        // the real sequence -- showToast() constructs a live instance, and the
        // click finds that one. The fake honours it because getInstance reads
        // the variable at call time.
        currentInstance = makeInstance();
        calls.length = 0;   // isolate the click from showToast()'s own entries
        actionButton().click();
        // 'getInstance' is the click's OWN first entry: the handler at
        // toast.js:136 calls bootstrap.Toast.getInstance(toastElement) itself, so
        // ['hide','onClick'] is not achievable. `hide` BEFORE `onClick` is the
        // assertion this case exists for.
        expect(calls).toEqual(['getInstance', 'hide', 'onClick']);
    });

    it('B37: with no live instance the click still runs onClick and hides nothing', () => {
        showToast('success', 'm', { action: makeAction() });
        // currentInstance left null for the whole case. Together with B36 this
        // proves the click branch is driven by what getInstance returns AT
        // CLICK TIME, not by what showToast() saw.
        calls.length = 0;
        actionButton().click();
        expect(calls).toEqual(['getInstance', 'onClick']);
    });

    it('B38: a throwing onClick is caught and logged', () => {
        const boom = new Error('boom');
        showToast('success', 'm', {
            action: makeAction({ onClick: () => { throw boom; } }),
        });
        errorSpy.mockClear();
        // NOT wrapped in expect(...).not.toThrow(): an exception thrown inside a
        // DOM event listener does not propagate out of .click() in jsdom, so
        // such a wrapper passes with OR without the try/catch at toast.js:141-145
        // and would be a false green. The errorSpy assertion below is the only
        // thing that kills N23 -- MEASURED against the N23 shape, the spy's call
        // count is 0.
        actionButton().click();
        expect(errorSpy).toHaveBeenCalledWith('Toast action handler failed:', expect.any(Error));
    });
});

// Produced by removing an `id` ATTRIBUTE, never a node. #toast-body is nested
// inside #liveToast (base.html 243/251/262), so deleting the #liveToast element
// would take the body with it and drive B40 down B39's path, passing for the
// wrong reason.
describe('showToast - missing-DOM early returns', () => {
    it('B39: an unresolvable #toast-body logs and returns', () => {
        toastBody().removeAttribute('id');
        // The leading guard IS load-bearing here, unlike in B38: N25 kills this
        // case by TypeError, not by the console assertion. With the return at
        // :80 deleted, :99 dereferences a null toastBody and throws, which
        // would make the assertions below unreachable rather than failing
        // informatively.
        expect(() => showToast('success', 'm')).not.toThrow();
        expect(errorSpy).toHaveBeenCalledWith('Error: toast-body not found in the DOM!');
        expect(calls).toEqual([]);                   // Bootstrap never touched
        expect(FakeToast.constructed).toHaveLength(0);
    });

    it('B40: an unresolvable #liveToast logs and returns', () => {
        liveToast().removeAttribute('id');
        // Same leading guard: N26 throws at :127 on a null toastElement.
        expect(() => showToast('success', 'm')).not.toThrow();
        expect(errorSpy).toHaveBeenCalledWith('Error: liveToast not found in the DOM!');
        expect(calls).toEqual([]);
        expect(FakeToast.constructed).toHaveLength(0);
    });

    it('B41: with both unresolvable only the toast-body error fires', () => {
        const body = toastBody();
        const live = liveToast();
        live.removeAttribute('id');
        body.removeAttribute('id');
        showToast('success', 'm');
        // Deep-equalled as a single-entry array, not asserted as "the toast-body
        // message appears somewhere" -- this proves lookup order (:74 before
        // :80), which a toHaveBeenCalledWith would not.
        expect(errorSpy.mock.calls).toEqual([['Error: toast-body not found in the DOM!']]);
    });
});

describe('showToast - anti-vacuity and API sharp edges', () => {
    it('B42: the fixture carries no bg-* class at rest', () => {
        // Without this, a future fixture edit that added one would make B1-B4
        // pass with the module never adding a class.
        expect(liveToast()).not.toBeNull();
        expect(toastBody()).not.toBeNull();
        expect(bgClasses()).toEqual([]);
    });

    // B43a-d: INVERTED from the pre-fix characterization case B43 (KI-010).
    //
    // B43 used to assert that showToast('success') renders the default copy, and
    // its comment claimed an omitted second argument is "behaviourally identical
    // to showToast('success', undefined)". BOTH are now false by design: the
    // predicate distinguishes them on `arguments.length`, so a one-argument call
    // is a LEGACY bare message and renders the type word itself. B13 holds the
    // other half of that pair.
    //
    // DISCLOSED, not dressed up, and stated as MEASURED rather than as intuition:
    // arm 5b (dropping the `arguments.length < 2` conjunct) reds ALL FOUR of these,
    // not just the first. No individual member is uniquely required, because the
    // shipped predicate contains no per-type branch. The family defends against a
    // FUTURE per-type implementation -- the same "defensive but unreachable" idiom
    // as B15a/B15b.
    describe.each([
        ['error'], ['warning'], ['success'], ['info'],
    ])('B43: a single-argument call renders the message, not the default copy', (type) => {
        it(`B43-${type}: showToast('${type}') renders "${type}" on bg-success`, () => {
            showToast(type);
            expect(bodyText()).toBe(type);
            expect(bgClasses()).toEqual(['bg-success']);
        });
    });

    it('B44: a falsy-but-defined message is rendered, not replaced', () => {
        // MEASURED: the `message !== undefined && message !== null` guard at
        // :88 is perturbed by no other case. Mutating it to `if (message)`
        // leaves B1, B12, B14, B16 and B17 all indistinguishable; only an empty
        // (or zero) message tells the two apart. Without this case the module
        // could silently regress to replacing a deliberate empty message with
        // boilerplate copy.
        showToast('success', '');
        expect(bodyText()).toBe('');
    });

    // B45a-d: INVERTED from the pre-fix characterization case B45 (KI-010).
    //
    // B45 used to assert the DEFECT: showToast('error', true) rendered the body
    // text "true" and swallowed the caller's message. It now renders the message.
    // The inversion is deliberate and signed; see the file header.
    //
    // Severity comes from the boolean and NEVER from the message, so all four
    // land on bg-danger -- showToast('warning', true) is RED by design, not by
    // accident.
    //
    // DISCLOSED, as measured: arm 5a (dropping the `typeof message === 'boolean'`
    // conjunct) reds all four, and so does arm 5c' (narrowing it to
    // `message === false`). No individual member is uniquely required. After the
    // fix this family is also insensitive to validTypes membership entirely --
    // removing 'warning' from the set leaves B45-warning green.
    describe.each([
        ['error'], ['warning'], ['success'], ['info'],
    ])('B45: a legacy call whose message IS a type word renders that message', (type) => {
        it(`B45-${type}: showToast('${type}', true) renders "${type}" on bg-danger`, () => {
            showToast(type, true);
            expect(bodyText()).toBe(type);
            expect(bgClasses()).toEqual(['bg-danger']);
        });
    });

    // B46a-d: the SEVERITY INVERSION half of KI-010, pinned for the first time.
    //
    // Pre-fix, showToast('error', false) rendered "false" on bg-DANGER: a caller
    // asking for a success toast whose message was the word "error" got a red
    // toast reading "false". Every earlier description of KI-010 used the
    // isError=true form, where the class agreed with the type word by
    // coincidence; with false the class and the intent disagreed.
    //
    // THIS FAMILY AND B47 ARE THE ONLY THINGS THAT KILL THE NARROWING MUTATION.
    // Measured: spelling the conjunct `message === true` instead of
    // `typeof message === 'boolean'` is INDISTINGUISHABLE from the correct
    // predicate against every pre-fix case in this file. Arm 5c reds B46 and B47
    // together -- 8 cases -- and nothing else. Without them, the most plausible
    // mis-implementation of this fix ships green.
    describe.each([
        ['error'], ['warning'], ['success'], ['info'],
    ])('B46: a legacy call with isError=false renders the message on success', (type) => {
        it(`B46-${type}: showToast('${type}', false) renders "${type}" on bg-success`, () => {
            showToast(type, false);
            expect(bodyText()).toBe(type);
            expect(bgClasses()).toEqual(['bg-success']);
        });
    });

    // B47a-d: the request-ID suffix DROP on the newly-legacy path (owner ruling
    // OD-11 -- pinned rather than accepted unpinned).
    //
    // Pre-fix, showToast('error', false, {requestId: 'R1'}) was a modern call and
    // rendered "false (Request ID: R1)" on bg-danger. Post-fix it is legacy, so
    // legacyIsError=false sets type='success', and the suffix gate is
    // error-only -- the request ID is DROPPED. That is a real behaviour change
    // on a debugging affordance and nothing pinned it before this case existed.
    //
    // DISCLOSED: no arm reds this family alone. Arm 5c (narrowing isFlag to
    // `message === true`) reds it together with B46; it has no kill independent
    // of that family.
    describe.each([
        ['error'], ['warning'], ['success'], ['info'],
    ])('B47: a legacy isError=false call drops the request-ID suffix', (type) => {
        it(`B47-${type}: showToast('${type}', false, {requestId}) renders "${type}" with no suffix`, () => {
            showToast(type, false, { requestId: 'R1' });
            expect(bodyText()).toBe(type);
            expect(bgClasses()).toEqual(['bg-success']);
        });
    });
});
