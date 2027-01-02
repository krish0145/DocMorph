import { useCallback, useEffect, useRef, useState } from 'react';
import { ApiError, API_BASE_URL, getJob } from '../services/api';
import type { JobRecord } from '../types/api';

const TERMINAL = new Set(['completed', 'failed', 'cancelled', 'expired']);
const POLL_INTERVALS_MS = [1500, 2000, 3000, 4000];
const MAX_RATE_LIMIT_RETRIES = 6;
const MAX_RETRY_WAIT_MS = 180_000;

export function useJobMonitor(jobId: string | null) {
  const [job, setJob] = useState<JobRecord | null>(null);
  const [error, setError] = useState<string | null>(null);
  const sourceRef = useRef<EventSource | null>(null);

  const reset = useCallback(() => {
    sourceRef.current?.close();
    sourceRef.current = null;
    setJob(null);
    setError(null);
  }, []);

  useEffect(() => {
    if (!jobId) {
      reset();
      return;
    }

    let cancelled = false;
    let pollTimer: number | undefined;

    const startPolling = () => {
      let pollCount = 0;
      let rateLimitRetries = 0;
      let retryWaitUsedMs = 0;

      const tick = async () => {
        if (cancelled) return;
        let nextDelayMs =
          POLL_INTERVALS_MS[Math.min(pollCount, POLL_INTERVALS_MS.length - 1)];

        try {
          const data = await getJob(jobId);
          if (cancelled) return;
          rateLimitRetries = 0;
          pollCount += 1;
          setError(null);
          setJob(data);
          if (TERMINAL.has(data.status)) return;
        } catch (err) {
          if (cancelled) return;
          if (
            err instanceof ApiError &&
            err.status === 429 &&
            rateLimitRetries < MAX_RATE_LIMIT_RETRIES
          ) {
            rateLimitRetries += 1;
            const waitSec = Math.min(60, Math.max(1, err.retryAfterSeconds ?? 2 ** rateLimitRetries));
            const waitMs = waitSec * 1000;
            if (retryWaitUsedMs + waitMs <= MAX_RETRY_WAIT_MS) {
              retryWaitUsedMs += waitMs;
              setError(`Rate limited temporarily — retrying status check in ${waitSec}s…`);
              pollTimer = window.setTimeout(tick, waitMs);
              return;
            }
          }
          setError(err instanceof Error ? err.message : 'Unable to fetch job status.');
          return;
        }
        pollTimer = window.setTimeout(tick, nextDelayMs);
      };
      void tick();
    };

    try {
      const es = new EventSource(`${API_BASE_URL}/api/v1/jobs/${encodeURIComponent(jobId)}/events`, {
        withCredentials: true,
      });
      sourceRef.current = es;

      const handlePayload = (event: MessageEvent<string>) => {
        try {
          const parsed = JSON.parse(event.data) as JobRecord;
          if (!cancelled) {
            setJob(parsed);
            if (TERMINAL.has(parsed.status)) {
              es.close();
            }
          }
        } catch {
          // ignore malformed SSE heartbeat
        }
      };

      es.onmessage = handlePayload;
      es.addEventListener('done', handlePayload as EventListener);
      es.onerror = () => {
        es.close();
        if (!cancelled) {
          startPolling();
        }
      };
    } catch {
      startPolling();
    }

    return () => {
      cancelled = true;
      sourceRef.current?.close();
      if (pollTimer) window.clearTimeout(pollTimer);
    };
  }, [jobId, reset]);

  return { job, setJob, error, reset };
}
