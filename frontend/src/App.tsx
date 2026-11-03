import { useState } from 'react';
import axios from 'axios';
import { Server, CheckCircle2, XCircle, Loader2 } from 'lucide-react';

function App() {
  const [status, setStatus] = useState<'idle' | 'loading' | 'connected' | 'error'>('idle');
  const [message, setMessage] = useState<string>('');

  const testConnection = async () => {
    setStatus('loading');
    try {
      const response = await axios.get(`${import.meta.env.VITE_API_URL}/status`);
      if (response.data.status === 'OK') {
        setStatus('connected');
        setMessage(response.data.message);
      }
    } catch (error) {
      setStatus('error');
      setMessage('Failed Connect to Server.');
      console.error(error);
    }
  };

  return (
    <div className="min-h-screen bg-white flex flex-col items-center justify-center p-6 text-slate-950 font-sans">
      <div className="max-w-md w-full">
        {/* Header Section */}
        <div className="flex flex-col items-center text-center space-y-2 mb-8">
          <div className="h-12 w-12 bg-slate-100 rounded-lg border border-slate-200 flex items-center justify-center mb-2">
            <Server className="w-6 h-6 text-slate-900" strokeWidth={1.5} />
          </div>
          <h1 className="text-xl font-semibold tracking-tight">
            System Configuration
          </h1>
        </div>

        {/* Action Button */}
        <button
          onClick={testConnection}
          disabled={status === 'loading'}
          className="w-full h-10 inline-flex items-center justify-center rounded-md bg-slate-900 px-4 py-2 text-sm font-medium text-slate-50 transition-colors hover:bg-slate-900/90 disabled:pointer-events-none disabled:opacity-50 mb-6"
        >
          {status === 'loading' ? (
            <>
              <Loader2 className="mr-2 h-4 w-4 animate-spin" />
              Menghubungkan...
            </>
          ) : (
            'Test Server'
          )}
        </button>

        {/* Feedback Section */}
        <div className="h-16 flex items-start justify-center">
          {status === 'connected' && (
            <div className="flex items-center space-x-2 text-sm text-slate-900 bg-slate-50 px-4 py-3 rounded-md border border-slate-200 w-full animate-in fade-in duration-200">
              <CheckCircle2 className="h-4 w-4 text-slate-900" />
              <span>{message}</span>
            </div>
          )}

          {status === 'error' && (
            <div className="flex items-center space-x-2 text-sm text-red-600 bg-red-50 px-4 py-3 rounded-md border border-red-200 w-full animate-in fade-in duration-200">
              <XCircle className="h-4 w-4" />
              <span>{message}</span>
            </div>
          )}
        </div>
      </div>

      {/* Footer Info */}
      <div className="fixed bottom-6 text-xs text-slate-400 flex space-x-4">
        <span>UI: localhost:5173</span>
        <span>•</span>
        <span>API: {import.meta.env.VITE_API_URL}</span>
      </div>
    </div>
  );
}

export default App;
