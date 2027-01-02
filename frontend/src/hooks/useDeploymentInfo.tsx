import { createContext, useContext, useEffect, useState, type ReactNode } from 'react';
import { GITHUB_URL, getCapabilities } from '../services/api';
import type { LimitsInfo } from '../types/api';

interface DeploymentInfo {
  loaded: boolean;
  deploymentMode: 'local' | 'cloud';
  isCloud: boolean;
  sourceUrl: string;
  limits: LimitsInfo | null;
}

const DEFAULT_INFO: DeploymentInfo = {
  loaded: false,
  deploymentMode: 'local',
  isCloud: false,
  sourceUrl: GITHUB_URL || 'https://github.com/krish0145/DocMorph',
  limits: null,
};

const DeploymentContext = createContext<DeploymentInfo>(DEFAULT_INFO);

export function DeploymentProvider({ children }: { children: ReactNode }) {
  const [info, setInfo] = useState<DeploymentInfo>(DEFAULT_INFO);

  useEffect(() => {
    const controller = new AbortController();
    let active = true;

    getCapabilities(controller.signal)
      .then((cap) => {
        if (!active) return;
        const mode = cap.deployment_mode === 'cloud' ? 'cloud' : 'local';
        setInfo({
          loaded: true,
          deploymentMode: mode,
          isCloud: mode === 'cloud',
          sourceUrl: cap.source_url || GITHUB_URL || 'https://github.com/krish0145/DocMorph',
          limits: cap.limits,
        });
      })
      .catch(() => {
        if (!active) return;
        setInfo((prev) => ({ ...prev, loaded: true }));
      });

    return () => {
      active = false;
      controller.abort();
    };
  }, []);

  return <DeploymentContext.Provider value={info}>{children}</DeploymentContext.Provider>;
}

export function useDeploymentInfo(): DeploymentInfo {
  return useContext(DeploymentContext);
}
