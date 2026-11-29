import type { Locator, Page } from '@playwright/test';
import { expect } from './strict-fixtures';

export async function readRangePaint(slider: Locator, start: number, end: number) {
  const raster = (await slider.screenshot({ scale: 'css' })).toString('base64');
  return slider.evaluate(async (node, { raster, start, end }) => {
    const host = getComputedStyle(node);
    const trackToken = host.getPropertyValue('--volume-track-optimal').trim();
    const image = new Image();
    image.src = `data:image/png;base64,${raster}`;
    await image.decode();
    const canvas = document.createElement('canvas');
    canvas.width = image.width;
    canvas.height = image.height;
    const context = canvas.getContext('2d', { willReadFrequently: true })!;
    const rgb = (colour: string) => {
      context.clearRect(0, 0, 1, 1);
      context.fillStyle = colour;
      context.fillRect(0, 0, 1, 1);
      return Array.from(context.getImageData(0, 0, 1, 1).data).slice(0, 3);
    };
    const band = rgb(trackToken);
    const indigo = rgb(host.getPropertyValue('--ui-primary').trim());
    context.drawImage(image, 0, 0);
    // At value zero the thumb is outside both recommendation ranges. Search
    // the center lines for a contiguous run, excluding the isolated thumb.
    const center = Math.floor(image.height / 2);
    const runs: number[][] = [];
    for (let y = center - 2; y <= center + 2; y += 1) {
      const line = context.getImageData(0, y, image.width, 1).data;
      let first = -1;
      for (let x = 0; x <= image.width; x += 1) {
        const match = x < image.width && band.every((v, i) => Math.abs(v - line[x * 4 + i]) <= 1);
        if (match && first < 0) first = x;
        if (!match && first >= 0) {
          runs.push([first, x]);
          first = -1;
        }
      }
    }
    const endpoints = runs.filter(([left, right]) => {
      const tolerance = 2.5;
      return Math.abs(left - image.width * start / 60) <= tolerance && Math.abs(right - image.width * end / 60) <= tolerance;
    }).at(0) ?? [];
    return { width: image.width, band, indigo, endpoints, hostImage: host.backgroundImage, hostColour: host.backgroundColor };
  }, { raster, start, end });
}

export function clearRangeHost(reading: Awaited<ReturnType<typeof readRangePaint>>) {
  return reading.hostImage === 'none' && reading.hostColour === 'rgba(0, 0, 0, 0)';
}

export async function rangePaintMutations(page: Page, slider: Locator, start: number, end: number) {
  const track = await page.addStyleTag({ content: `
    #sliders input[data-muscle="Neck"]::-webkit-slider-runnable-track { background-image: none !important; }
  ` });
  try {
    expect((await readRangePaint(slider, start, end)).endpoints, 'the raster rejects a removed native band').toEqual([]);
  } finally {
    await track.evaluate(node => (node as Element).remove());
  }

  const host = await page.addStyleTag({ content: `
    #sliders input[data-muscle="Neck"] { background-image: linear-gradient(red, red) !important; }
  ` });
  try {
    expect(clearRangeHost(await readRangePaint(slider, start, end)), 'the oracle rejects a duplicate host gradient').toBe(false);
  } finally {
    await host.evaluate(node => (node as Element).remove());
  }
}
