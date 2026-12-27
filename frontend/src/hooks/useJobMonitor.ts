import { useCallback, useEffect, useRef, useState } from 'react';
import { getJob, API_BASE_URL } from '../services/api';
import type { JobRecord } from '../types/api';

const TERMINAL = new Set(['completed', 'failed', 'cancelled', 'expired']);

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
      const tick = async () => {
        if (cancelled) return;
        try {
          const data = await getJob(jobId);
          if (cancelled) return;
          setJob(data);
          if (TERMINAL.has(data.status)) return;
        } catch (err) {
          if (!cancelled) {
            setError(err instanceof Error ? err.message : 'Unable to fetch job status.');
          }
          return;
        }
        pollTimer = window.setTimeout(tick, 500);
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
