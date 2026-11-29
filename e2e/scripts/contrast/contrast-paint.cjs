const assert = require('node:assert/strict');
const path = require('node:path');

const TARGET = 'html[data-theme] body :is(#liveToast .toast-message, [data-contrast-probe])[data-contrast-probe][data-contrast-probe][data-contrast-probe]';
const HIGHLIGHT = selector => `${selector}::selection`;

function paintStyle(selected, ink) {
    const selector = selected ? HIGHLIGHT(TARGET) : TARGET;
    const stroke = ink === undefined ? ''
        : `color: ${ink} !important; -webkit-text-fill-color: ${ink} !important;`;
    const transition = selected ? '' : 'transition-property: none !important;';
    return `${selector} { text-shadow: none !important; ${transition} ${stroke} }`;
}

function clipFor(rectangles, viewport) {
    const minX = Math.max(0, Math.floor(Math.min(...rectangles.map(rect => rect.left))) - 1);
    const minY = Math.max(0, Math.floor(Math.min(...rectangles.map(rect => rect.top))) - 1);
    const maxX = Math.min(viewport.width, Math.ceil(Math.max(...rectangles.map(rect => rect.right))) + 1);
    const maxY = Math.min(viewport.height, Math.ceil(Math.max(...rectangles.map(rect => rect.bottom))) + 1);
    assert.ok(maxX > minX && maxY > minY, 'Expected a positive viewport crop');
    return { x: minX, y: minY, width: maxX - minX, height: maxY - minY };
}

async function mark(locator) {
    await locator.evaluate(node => node.setAttribute('data-contrast-probe', ''));
}

async function unmark(locator) {
    await locator.evaluate(node => node.removeAttribute('data-contrast-probe'));
}

async function capture(page, { output, key, regions, selected = false, referenceFootprint = [] }) {
    assert.ok(regions.length && regions.every(region => region.rects.length), 'Expected paint regions with bounds');
    const clip = clipFor(regions.flatMap(region => region.rects), page.viewportSize());
    const shot = async (suffix, style) => (
        await page.screenshot({
            path: path.join(output, `${key}-${suffix}.png`),
            clip, scale: 'css', caret: 'hide', timeout: 4000, ...(style ? { style } : {}),
        })
    ).toString('base64');
    await shot('ordinary-crop');
    const read = {
        actual: await shot('ink', paintStyle(selected)),
        blank: await shot('backdrop', paintStyle(selected, 'transparent')),
        black: await shot('black-witness', paintStyle(selected, '#000')),
        white: await shot('white-witness', paintStyle(selected, '#fff')),
    };
    const reading = await page.evaluate(async ({ read, clip, regions, referenceFootprint }) => {
        async function decode(raster) {
            const image = new Image();
            image.src = `data:image/png;base64,${raster}`;
            await image.decode();
            const canvas = document.createElement('canvas');
            canvas.width = image.width;
            canvas.height = image.height;
            const ctx = canvas.getContext('2d', { willReadFrequently: true });
            ctx.drawImage(image, 0, 0);
            if (canvas.width !== clip.width || canvas.height !== clip.height) {
                throw new Error('Viewport crop changed size');
            }
            return ctx.getImageData(0, 0, canvas.width, canvas.height).data;
        }

        const [actual, blank, black, white] = await Promise.all(
            [read.actual, read.blank, read.black, read.white].map(decode)
        );
        const channels = [0, 1, 2];
        const rgb = (pixels, index) => channels.map(channel => pixels[index + channel]);
        const largestDelta = (a, b) => Math.max(...a.map((value, channel) => Math.abs(value - b[channel])));
        const bounds = Object.fromEntries(regions.map(region => [region.name, []]));
        const linear = value => value <= 0.04045 ? value / 12.92 : ((value + 0.055) / 1.055) ** 2.4;
        const luminance = color => color.reduce(
            (sum, channel, index) => sum + linear(channel / 255) * [0.2126, 0.7152, 0.0722][index], 0
        );
        const inside = (x, y, rect) => x >= rect.left && x < rect.right && y >= rect.top && y < rect.bottom;
        const median = values => values.sort((a, b) => a - b)[Math.floor(values.length / 2)];
        const footprint = [];
        let unstableOffGlyph = 0;
        let checkedOffGlyph = 0;

        for (let y = 0; y < clip.height; y++) {
            for (let x = 0; x < clip.width; x++) {
                const offset = (y * clip.width + x) * 4;
                const seen = rgb(actual, offset);
                const backdrop = rgb(blank, offset);
                const blackInk = rgb(black, offset);
                const whiteInk = rgb(white, offset);
                const delta = channels.map(channel => whiteInk[channel] - blackInk[channel]);
                if (Math.max(...delta) <= 1) {
                    checkedOffGlyph++;
                    if (largestDelta(backdrop, blackInk) > 3 || largestDelta(backdrop, seen) > 3) {
                        unstableOffGlyph++;
                    }
                }
                if (Math.min(...delta) < 48) continue;
                const xView = clip.x + x + 0.5;
                const yView = clip.y + y + 0.5;
                const names = regions.filter(region => region.rects.some(rect => inside(xView, yView, rect)));
                if (!names.length) continue;
                const inferred = channels.map(channel => Math.max(0, Math.min(255,
                    255 * (seen[channel] - blackInk[channel]) / delta[channel]
                )));
                const pixel = { x: xView, y: yView, seen, backdrop, inferred, coverage: Math.min(...delta) / 255 };
                footprint.push({ x: xView, y: yView, backdrop });
                for (const region of names) bounds[region.name].push(pixel);
            }
        }

        function summarize(samples) {
            if (!samples.length) return { sampleCount: 0 };
            const strongest = Math.max(...samples.map(sample => sample.coverage));
            const cores = samples.filter(sample => sample.coverage >= Math.max(0.50, strongest - 0.12));
            if (!cores.length) return { sampleCount: samples.length, coreCount: 0 };
            const foreground = channels.map(channel => Math.round(median(cores.map(sample => sample.inferred[channel]))));
            const ink = luminance(foreground);
            let minimum = Infinity;
            let worst;
            for (const sample of samples) {
                const background = luminance(sample.backdrop);
                const ratio = (Math.max(ink, background) + 0.05) / (Math.min(ink, background) + 0.05);
                if (ratio < minimum) {
                    minimum = ratio;
                    worst = { x: sample.x, y: sample.y, backdrop: sample.backdrop, raw_pixel: sample.seen };
                }
            }
            const core = cores.reduce((best, sample) => sample.coverage > best.coverage ? sample : best);
            return {
                sampleCount: samples.length, coreCount: cores.length, maximumCoverage: strongest,
                foreground, minimum, worst, representative: core,
                footprintBounds: [
                    Math.min(...samples.map(sample => sample.x)), Math.max(...samples.map(sample => sample.x)),
                    Math.min(...samples.map(sample => sample.y)), Math.max(...samples.map(sample => sample.y)),
                ],
            };
        }

        const readings = Object.fromEntries(Object.entries(bounds).map(([name, samples]) => [name, summarize(samples)]));
        // Native number inputs expose no DOM Range for their internal value.
        // Split the witnessed run near equal advance boundaries at the lowest-ink columns.
        for (const region of regions.filter(candidate => candidate.digits)) {
            const samples = bounds[region.name];
            if (!samples.length) continue;
            const first = Math.min(...samples.map(sample => sample.x));
            const last = Math.max(...samples.map(sample => sample.x)) + 1;
            const advance = (last - first) / region.digits.length;
            const cuts = [first];
            for (let index = 1; index < region.digits.length; index++) {
                const nominal = first + advance * index;
                const options = [];
                for (let column = Math.round(nominal - advance * 0.2);
                    column <= Math.round(nominal + advance * 0.2); column++) {
                    const ink = samples.filter(sample => Math.abs(sample.x - column) <= 0.5).length;
                    options.push({ column, score: ink + Math.abs(nominal - column) * 0.1 });
                }
                cuts.push(options.sort((a, b) => a.score - b.score)[0].column);
            }
            cuts.push(last);
            for (let index = 0; index < region.digits.length; index++) {
                readings[`digit_${index + 1}_${region.digits[index]}`] =
                    summarize(samples.filter(sample => sample.x >= cuts[index] && sample.x < cuts[index + 1]));
            }
        }
        const referenceBackdrop = referenceFootprint.map(({ x, y }) => {
            const column = x - clip.x - 0.5;
            const row = y - clip.y - 0.5;
            if (!Number.isInteger(column) || !Number.isInteger(row) || column < 0
                || row < 0 || column >= clip.width || row >= clip.height) {
                throw new Error('The selected backdrop is outside the registered digit crop');
            }
            return rgb(blank, (row * clip.width + column) * 4);
        });
        return { clip, regions: readings, checkedOffGlyph, unstableOffGlyph, footprint, referenceBackdrop };
    }, { read, clip, regions, referenceFootprint });
    const expectedRegions = regions.flatMap(({ name, digits }) => [name,
        ...Array.from(digits || '', (digit, index) => `digit_${index + 1}_${digit}`)]);
    assert.deepEqual(Object.keys(reading.regions).sort(), expectedRegions.sort(), 'Missing or unexpected paint regions');
    return reading;
}

function validatePaint(reading) {
    assert.ok(reading.checkedOffGlyph > 0, 'Expected stable off-glyph witnesses');
    assert.ok(reading.unstableOffGlyph < Math.max(3, reading.checkedOffGlyph * 0.007),
        'Diagnostic witnesses moved the background or lost the state');
    const regions = Object.entries(reading.regions);
    assert.ok(regions.length, 'Expected measured paint regions');
    for (const [name, region] of regions) {
        assert.ok(region.sampleCount > 0 && region.coreCount > 0, `${name} did not supply representative ink`);
        assert.ok(Number.isFinite(region.minimum), `${name} has no numeric contrast`);
    }
    return Math.min(...regions.map(([, region]) => region.minimum));
}

function verifySelection(normal, selected) {
    assert.deepEqual(selected.clip, normal.clip, 'Selection changed the registered crop');
    const inset = normal.regions.digits.footprintBounds;
    const highlight = selected.regions.digits.footprintBounds;
    assert.ok(inset.every((value, index) => Math.abs(value - highlight[index]) <= 1),
        'Selection changed the real digit footprint');
    const unselected = new Set(normal.footprint.map(({ x, y }) => `${x},${y}`));
    const overlap = selected.footprint.filter(({ x, y }) => unselected.has(`${x},${y}`)).length;
    // Opaque highlights can switch Chromium's antialiasing. Compare shared
    // ink separately from the background at every registered glyph pixel.
    assert.ok(overlap >= Math.min(unselected.size, selected.footprint.length) * 0.8,
        'The painted selected and unselected digits do not align');
    assert.equal(selected.referenceBackdrop.length, normal.footprint.length,
        'Selection did not sample the corresponding backdrop of all the unselected ink');
    const highlighted = normal.footprint.filter(({ backdrop }, index) =>
        Math.max(...backdrop.map((value, channel) => Math.abs(value - selected.referenceBackdrop[index][channel]))) >= 6
    ).length;
    assert.equal(highlighted, unselected.size, 'The highlight did not cover every registered digit pixel');
    return { unselected: unselected.size, selected: selected.footprint.length, overlap, highlighted };
}

async function focusPaint(page, output, close, makeFocused) {
    const button = await close.boundingBox();
    assert.ok(button && button.width > 0 && button.height > 0);
    const clip = clipFor([{
        left: button.x - 7, top: button.y - 7,
        right: button.x + button.width + 7, bottom: button.y + button.height + 7,
    }], page.viewportSize());
    async function shot(suffix) {
        return (await page.screenshot({
            path: path.join(output, `close-${suffix}.png`), clip, scale: 'css', caret: 'hide', timeout: 4000,
        })).toString('base64');
    }
    const before = await shot('unfocused');
    await makeFocused();
    assert.deepEqual(await close.boundingBox(), button, 'Close shifted when focus moved');
    const focused = await shot('focused');
    const changed = await page.evaluate(async rasters => {
        const colors = await Promise.all(rasters.map(async raster => {
            const image = new Image();
            image.src = `data:image/png;base64,${raster}`;
            await image.decode();
            const canvas = document.createElement('canvas');
            canvas.width = image.width;
            canvas.height = image.height;
            const context = canvas.getContext('2d', { willReadFrequently: true });
            context.drawImage(image, 0, 0);
            return context.getImageData(0, 0, image.width, image.height).data;
        }));
        const luminance = (image, offset) => [0.2126, 0.7152, 0.0722].reduce((sum, weight, channel) => {
            const value = image[offset + channel] / 255;
            return sum + weight * (value <= 0.04045 ? value / 12.92 : ((value + 0.055) / 1.055) ** 2.4);
        }, 0);
        let count = 0;
        for (let offset = 0; offset < colors[0].length; offset += 4) {
            const a = luminance(colors[0], offset);
            const b = luminance(colors[1], offset);
            if ((Math.max(a, b) + 0.05) / (Math.min(a, b) + 0.05) >= 3) count++;
        }
        return count;
    }, [before, focused]);
    assert.ok(changed >= Math.floor(Math.min(button.width, button.height)), 'No contrasting Close focus pixels');
    return { clip, contrastingPixels: changed };
}

module.exports = { capture, validatePaint, verifySelection, mark, unmark, focusPaint };
