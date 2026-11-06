import { useEffect, useState } from 'react';
import { Outlet } from 'react-router-dom';
import { Loader2 } from 'lucide-react';
import { bootstrapAuth } from '@/services/api';

export default function AuthBootstrap() {
  const [isReady, setIsReady] = useState(false);

  useEffect(() => {
    let mounted = true;

    bootstrapAuth().finally(() => {
      if (mounted) setIsReady(true);
    });

    return () => {
      mounted = false;
    };
  }, []);

  if (!isReady) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-slate-50">
        <Loader2 className="h-5 w-5 animate-spin text-slate-400" />
      </div>
    );
  }

  return <Outlet />;
}
