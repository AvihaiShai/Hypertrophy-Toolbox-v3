import { expect, test } from './strict-fixtures';
import { captureBands } from './visual-helpers';

test('Profile stock mobile keeps two contiguous bands across the surface boundaries', () => {
  for (const theme of ['light', 'dark']) {
    const name = `user-profile-mobile-${theme}.png`;
    for (const [height, firstBand] of [
      [2, 1], [12_001, 6_000], [16_384, 8_192], [16_385, 10_000],
      [20_000, 10_000], [20_001, 10_000], [32_768, 16_384],
    ]) {
      expect(captureBands(name, height)).toEqual([
        { y: 0, height: firstBand },
        { y: firstBand, height: height - firstBand },
      ]);
    }
    for (const unsupported of [0, 1, 32_769]) {
      expect(() => captureBands(name, unsupported)).toThrow(/cannot fit the two approved capture segments/);
    }
  }
});

test('stock Profile tablet and desktop and other native captures keep their own size rules', () => {
  for (const viewport of ['tablet', 'desktop']) {
    const name = `user-profile-${viewport}-light.png`;
    expect(captureBands(name, 16_384)).toEqual([{ y: 0, height: 16_384 }]);
    expect(() => captureBands(name, 16_385)).toThrow(/surface limit/);
  }
  for (const name of ['workout-log-mobile-light.png', 'user-profile-mobile-light.png.extra']) {
    expect(captureBands(name, 16_384)).toEqual([{ y: 0, height: 16_384 }]);
    expect(captureBands(name, 20_001)).toEqual([
      { y: 0, height: 10_000 }, { y: 10_000, height: 10_000 }, { y: 20_000, height: 1 },
    ]);
  }
});
