// Only a new document can acquire a new pin. A probe or another tab can
// invalidate this one, but neither can authorize an edit of the old page.
const valid = value => /^[0-9a-f]{12}4[0-9a-f]{3}[89ab][0-9a-f]{15}$/.test(value);
const pin = globalThis.document?.querySelector('meta[name="ht-generation"]')?.content;
export const pageGeneration = valid(pin) ? pin : null;

const STALE = { code: 'STALE_GENERATION', message: 'This page is out of date. Refresh it before making changes.' };
export const UNAVAILABLE = { code: 'GENERATION_UNAVAILABLE', message: 'Restart the app, then refresh this page before making changes.' };
const UNCHECKED = { code: 'GENERATION_UNCHECKED', message: 'Could not check this page. Check again or refresh before making changes.' };
const CHANNEL = 'ht:erased';
let channel;
let blocked;
let pending;
let queue = new AbortController();
let erasing = false;
let deferredCheck = false;

export function isGenerationError(error) {
    return error?.code === STALE.code || error?.code === UNAVAILABLE.code || error?.code === UNCHECKED.code;
}

export function generationBlocked() {
    return Boolean(blocked);
}

export function isPageStale() {
    return blocked === STALE;
}

// Keep the original queue cancelled even if a later probe succeeds.
export function writeQueueSignal() {
    return queue.signal;
}

export function assertWritable() {
    if (blocked) throw blocked;
}

export function beforeWrite() {
    assertWritable();
    if (pending) return waitForCheck(queue.signal);
}

// A failed probe pauses new writes. It cannot turn an already dispatched
// save or a lost reply into a refusal. Only discard a retired page's result.
export function afterWrite() {
    if (isPageStale()) throw STALE;
}

async function waitForCheck(signal) {
    while (pending) {
        await pending;
        signal.throwIfAborted();
    }
}

function block(reason) {
    blocked = reason;
    queue.abort(reason);
    globalThis.document?.dispatchEvent(new CustomEvent('ht:generation-blocked', { detail: reason }));
}

function showWarning(reason, erase = false) {
    block(reason);
    const dialog = globalThis.document?.getElementById('generation-warning');
    if (!dialog) return;
    const message = erase ? 'Nothing was erased by this request. ' + reason.message : reason.message;
    document.getElementById('generation-message').textContent = message;
    document.getElementById('generation-check').hidden = reason !== UNCHECKED;
    // Native modal inertness covers dynamically added controls and open
    // Bootstrap dialogs, even if a caller enables its buttons in finally.
    if (!dialog.open) dialog.showModal();
    document.getElementById('generation-refresh').focus();
}

export function rejectGeneration(error, url) {
    // A later 503 from another request cannot undo a known retirement.
    if (!isGenerationError(error) || blocked === STALE) return;
    showWarning(error.code === STALE.code ? STALE : UNAVAILABLE, url === '/erase-data');
}

async function compare(signal) {
    try {
        const response = await fetch('/', { cache: 'no-store', redirect: 'error', signal });
        const current = response.headers.get('X-HT-Generation');
        // Drain the HTML without adopting any state from it.
        await response.text();
        if (response.ok) {
            if (!valid(current)) return UNAVAILABLE;
            return current === pageGeneration ? null : STALE;
        }
    } catch {
        // An offline or timed-out check cannot establish that edits are safe.
    }
    return UNCHECKED;
}

function recheck() {
    if (blocked && blocked !== UNCHECKED) return;
    // A probe during our own erase could observe its commit before the POST
    // returns. Let Home deliver the receipt, or check again on failure.
    if (erasing) {
        deferredCheck = true;
        return;
    }
    const check = compare(AbortSignal.timeout(10000)).then(reason => {
        if (pending !== check) return;
        pending = undefined;
        if (blocked && blocked !== UNCHECKED) return;
        if (reason) showWarning(reason);
        else if (blocked) {
            blocked = undefined;
            queue = new AbortController();
            document.getElementById('generation-warning').close();
        }
    });
    pending = check;
}

function invalidate(previous) {
    if (previous === pageGeneration && blocked !== STALE) showWarning(STALE);
}

function initPageGeneration() {
    const dialog = document.getElementById('generation-warning');
    if (!dialog) {
        // An older cached document can load the upgraded wrapper.
        block(UNAVAILABLE);
        const prompt = document.createElement('dialog');
        prompt.setAttribute('role', 'alertdialog');
        prompt.setAttribute('aria-label', 'Refresh after upgrading');
        prompt.textContent = STALE.message + ' ';
        const refresh = document.createElement('button');
        refresh.textContent = 'Refresh page';
        refresh.addEventListener('click', () => location.reload());
        prompt.addEventListener('cancel', event => event.preventDefault());
        prompt.append(refresh);
        document.body.append(prompt);
        prompt.showModal();
        return;
    }
    document.getElementById('generation-refresh').addEventListener('click', () => location.reload());
    document.getElementById('generation-check').addEventListener('click', recheck);
    dialog.addEventListener('cancel', event => event.preventDefault());
    if (!pageGeneration) {
        if (document.querySelector('#welcome, .error-page-container')) {
            // Keep Home and error details readable even without metadata.
            block(UNAVAILABLE);
            const erase = document.getElementById('eraseDataBtn');
            if (erase) erase.disabled = true;
            document.getElementById('generation-notice').hidden = false;
        } else showWarning(UNAVAILABLE);
        return;
    }
    try {
        channel = new BroadcastChannel(CHANNEL);
        channel.onmessage = event => invalidate(event.data);
    } catch {
        window.addEventListener('storage', event => {
            if (event.key === CHANNEL) invalidate(event.newValue);
        });
    }
    window.addEventListener('pageshow', event => {
        if (!event.persisted) return;
        if (blocked === STALE) showWarning(STALE);
        else recheck();
    });
    document.addEventListener('visibilitychange', () => {
        if (!document.hidden) recheck();
    });
    recheck();
}

// The Home confirmation and settings can import the wrapper independently
// of app.js. Start the compare-only check when this module first loads.
if (globalThis.document?.getElementById('main-content')) initPageGeneration();

export function beginErase() {
    erasing = true;
}

export function finishErase(success) {
    erasing = false;
    if (success) {
        block(STALE);
        try {
            if (channel) channel.postMessage(pageGeneration);
            else localStorage.setItem(CHANNEL, pageGeneration);
        } catch {
            // Other tabs still probe on return when messaging is unavailable.
        }
    } else if (deferredCheck) recheck();
    deferredCheck = false;
}
