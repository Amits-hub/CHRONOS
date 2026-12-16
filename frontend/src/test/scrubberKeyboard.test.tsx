import { describe, it, expect, vi } from 'vitest';
import { render, screen, fireEvent } from '@testing-library/react';
import { TimeScrubber } from '../components/TimeScrubber';

describe('scrubber keyboard handling', () => {
  const releases = ['2015-12-18', '2022-05-04', '2022-12-29'];

  it('handles arrow right (+1 day) and arrow left (-1 day)', () => {
    const onDateChange = vi.fn();
    render(
      <TimeScrubber
        asOf="2018-06-01"
        onDateChange={onDateChange}
        releases={releases}
      />
    );

    const slider = screen.getByRole('slider');

    // ArrowRight -> +1 day = 2018-06-02
    fireEvent.keyDown(slider, { key: 'ArrowRight' });
    expect(onDateChange).toHaveBeenCalledWith('2018-06-02');

    onDateChange.mockClear();

    // ArrowLeft -> -1 day = 2018-05-31
    fireEvent.keyDown(slider, { key: 'ArrowLeft' });
    expect(onDateChange).toHaveBeenCalledWith('2018-05-31');
  });

  it('handles shift + arrow (+30 days)', () => {
    const onDateChange = vi.fn();
    render(
      <TimeScrubber
        asOf="2018-06-01"
        onDateChange={onDateChange}
        releases={releases}
      />
    );

    const slider = screen.getByRole('slider');

    // Shift + ArrowRight -> +30 days = 2018-07-01
    fireEvent.keyDown(slider, { key: 'ArrowRight', shiftKey: true });
    expect(onDateChange).toHaveBeenCalledWith('2018-07-01');
  });

  it('handles Home (earliest date) and End (latest date)', () => {
    const onDateChange = vi.fn();
    render(
      <TimeScrubber
        asOf="2018-06-01"
        onDateChange={onDateChange}
        releases={releases}
      />
    );

    const slider = screen.getByRole('slider');

    // Home -> MIN_DATE_STR (2015-01-01)
    fireEvent.keyDown(slider, { key: 'Home' });
    expect(onDateChange).toHaveBeenCalledWith('2015-01-01');

    onDateChange.mockClear();

    // End -> MAX_DATE_STR (2025-12-31)
    fireEvent.keyDown(slider, { key: 'End' });
    expect(onDateChange).toHaveBeenCalledWith('2025-12-31');
  });
});
