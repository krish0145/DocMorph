import { useCallback, useEffect, useState } from 'react';
import { getCapabilities, getHealth } from '../services/api';
import type { CapabilitiesResponse, HealthResponse } from '../types/api';

export interface BackendStatusState {
  loading: boolean;
  online: boolean;
  health: HealthResponse | null;
  capabilities: CapabilitiesResponse | null;
  error: string | null;
  refresh: () => void;
}

export function useBackendStatus(): BackendStatusState {
  const [loading, setLoading] = useState(true);
  const [online, setOnline] = useState(false);
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [capabilities, setCapabilities] = useState<CapabilitiesResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [tick, setTick] = useState(0);

  const refresh = useCallback(() => setTick((prev) => prev + 1), []);

  useEffect(() => {
    const controller = new AbortController();
    let active = true;

    async function load() {
      setLoading(true);
      setError(null);
      try {
        const [h, c] = await Promise.all([
          getHealth(controller.signal),
          getCapabilities(controller.signal),
        ]);
        if (!active) return;
        setHealth(h);
        setCapabilities(c);
        setOnline(true);
      } catch (err) {
        if (!active || (err instanceof DOMException && err.name === 'AbortError')) return;
        setOnline(false);
        setHealth(null);
        setCapabilities(null);
        setError('Backend API is currently unreachable. Start the FastAPI server on port 8000.');
      } finally {
        if (active) setLoading(false);
      }
    }

    void load();
    return () => {
      active = false;
      controller.abort();
    };
  }, [tick]);

  return { loading, online, health, capabilities, error, refresh };
}
