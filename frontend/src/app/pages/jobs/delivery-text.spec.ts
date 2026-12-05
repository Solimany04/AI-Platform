import { JobDetail } from '../../core/api/models';
import { DELIVERY, JOB_DETAIL } from '../../../testing/fixtures';
import { deliveryText, jobIsOpen, progressPct } from './delivery-text';

describe('deliveryText', () => {
  const running: JobDetail = { ...JOB_DETAIL, status: 'running', question_count: 5, polls: null };

  it('describes polls going out while the PC works', () => {
    expect(deliveryText({ ...DELIVERY, status: 'pending', sent_count: 0 }, running)).toBe(
      'Each poll goes out as soon as your PC makes it.',
    );
    expect(deliveryText({ ...DELIVERY, status: 'pending', sent_count: 2 }, running)).toBe(
      'Sent 2 of 5 so far; the rest follow as your PC makes them.',
    );
    expect(deliveryText({ ...DELIVERY, status: 'sending', sent_count: 3 }, running)).toBe(
      'Sending: 3 of 5 polls.',
    );
  });

  it('describes the end state, counting the finished polls', () => {
    expect(deliveryText({ ...DELIVERY, status: 'sent', sent_count: 2 }, JOB_DETAIL)).toBe(
      'Sent 2 polls.',
    );
    expect(deliveryText({ ...DELIVERY, status: 'pending' }, JOB_DETAIL)).toBe('Not sent.');
    expect(
      deliveryText(
        { ...DELIVERY, status: 'failed', sent_count: 1, last_error: 'Bot was blocked.' },
        JOB_DETAIL,
      ),
    ).toBe('Stopped after 1 of 2 polls. Bot was blocked.');
  });
});

describe('jobIsOpen', () => {
  it('is open while queued or running', () => {
    expect(jobIsOpen({ ...JOB_DETAIL, status: 'queued' })).toBe(true);
    expect(jobIsOpen({ ...JOB_DETAIL, status: 'running' })).toBe(true);
  });

  it('stays open while a delivery is still going out', () => {
    const job = { ...JOB_DETAIL, deliveries: [{ ...DELIVERY, status: 'sending' as const }] };
    expect(jobIsOpen(job)).toBe(true);
  });

  it('is closed when finished and delivered, or before loading', () => {
    expect(jobIsOpen(JOB_DETAIL)).toBe(false);
    expect(jobIsOpen({ ...JOB_DETAIL, status: 'cancelled', deliveries: [] })).toBe(false);
    expect(jobIsOpen(null)).toBe(false);
  });
});

describe('progressPct', () => {
  it('takes the newest event with a percentage', () => {
    expect(progressPct(JOB_DETAIL)).toBe(100);
    expect(progressPct({ ...JOB_DETAIL, events: JOB_DETAIL.events.slice(0, 2) })).toBe(50);
    expect(progressPct({ ...JOB_DETAIL, events: [] })).toBe(0);
  });
});
