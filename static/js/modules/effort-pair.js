// A decimal string can round to an integer (or underflow to zero) in Number().
// Check the position of its last nonzero digit before trusting the conversion.
function isWholeDecimal(raw) {
    const match = /^[+-]?(\d+(?:\.\d*)?|\.\d+)(?:e([+-]?\d+))?$/i.exec(raw.trim());
    if (!match) return false;
    const [, mantissa, exponent = '0'] = match;
    const [integer, fraction = ''] = mantissa.split('.');
    const significant = (integer + fraction).replace(/0+$/, '');
    return !significant || significant.length <= integer.length + Number(exponent);
}

/** Derive a new pair only from an explicit whole-number edit. */
export function effortPair(field, raw) {
    if (typeof raw !== 'number' && !(typeof raw === 'string' && isWholeDecimal(raw))) return null;
    const value = Number(raw);
    if (!Number.isInteger(value) || value < 0 || value > 10) return null;
    return field === 'rir' ? { rir: value, rpe: 10 - value } : { rir: 10 - value, rpe: value };
}

/** Add and session storage must use a complete displayed pair. */
export function displayedEffort(rir, rpe) {
    const pair = effortPair('rir', rir);
    return pair && pair.rpe === effortPair('rpe', rpe)?.rpe ? pair : null;
}

/** Use only for new suggestions and remembered controls, never for stored rows. */
export function draftEffort(rir, rpe) {
    return effortPair('rir', rir) ?? effortPair('rpe', rpe) ?? { rir: 3, rpe: 7 };
}
