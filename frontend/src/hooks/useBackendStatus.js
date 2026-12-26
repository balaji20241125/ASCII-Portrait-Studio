import { useCallback, useEffect, useState } from 'react';
import { checkBackendHealth } from '../services/api';

/**
 * Checks FastAPI backend availability on mount and exposes a manual refresh.
 */
export function useBackendStatus() {
  const [status, setStatus] = useState('checking'); // 'checking' | 'online' | 'offline'
  const [version, setVersion] = useState(null);

  const verify = useCallback(async () => {
    setStatus('checking');
    try {
      const data = await checkBackendHealth();
      if (data?.status === 'ok') {
        setStatus('online');
        setVersion(data.version || null);
      } else {
        setStatus('offline');
        setVersion(null);
      }
    } catch {
      setStatus('offline');
      setVersion(null);
    }
  }, []);

  useEffect(() => {
    let active = true;
    const runInitialCheck = async () => {
      try {
        const data = await checkBackendHealth();
        if (!active) return;
        if (data?.status === 'ok') {
          setStatus('online');
          setVersion(data.version || null);
        } else {
          setStatus('offline');
        }
      } catch {
        if (active) {
          setStatus('offline');
        }
      }
    };
    runInitialCheck();
    return () => {
      active = false;
    };
  }, []);

  return { status, version, refresh: verify };
}
