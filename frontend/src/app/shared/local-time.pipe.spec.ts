import { LocalTimePipe } from './local-time.pipe';

describe('LocalTimePipe', () => {
  const pipe = new LocalTimePipe();
  const iso = '2026-11-27T09:43:41Z';

  it('shows date and time in the local format', () => {
    expect(pipe.transform(iso)).toBe(new Date(iso).toLocaleString());
  });

  it('shows only the time when asked', () => {
    expect(pipe.transform(iso, 'time')).toBe(new Date(iso).toLocaleTimeString());
  });

  it('shows nothing for a missing time', () => {
    expect(pipe.transform(null)).toBe('');
    expect(pipe.transform(undefined)).toBe('');
  });
});
