import { useState, useEffect, useRef, useCallback } from 'react'
import {
  LayoutDashboard, Bell, Upload, Search as SearchIcon,
  Wifi, WifiOff, AlertTriangle,
} from 'lucide-react'
import Dashboard from './Dashboard.jsx'
import Alerts from './Alerts.jsx'
import SearchPage from './Search.jsx'
import UploadPage from './Upload.jsx'

const TABS = [
  { id: 'Dashboard', icon: LayoutDashboard, label: 'Dashboard' },
  { id: 'Alerts',    icon: Bell,            label: 'Alerts' },
  { id: 'Upload',    icon: Upload,          label: 'Upload' },
  { id: 'Search',    icon: SearchIcon,      label: 'Search' },
]

function useWebSocket(onMessage) {
  const wsRef = useRef(null)
  const [connected, setConnected] = useState(false)

  useEffect(() => {
    function connect() {
      const proto = window.location.protocol === 'https:' ? 'wss:' : 'ws:'
      const h = window.location.hostname
      const apiHost =
        h === 'localhost' || h === '[::1]' || h === '::1' ? '127.0.0.1' : h
      const ws = new WebSocket(`${proto}//${apiHost}:8000/api/ws`)
      wsRef.current = ws

      ws.onopen  = () => setConnected(true)
      ws.onclose = () => {
        setConnected(false)
        setTimeout(connect, 2000)
      }
      ws.onerror = () => ws.close()
      ws.onmessage = (e) => {
        try { onMessage(JSON.parse(e.data)) }
        catch (err) { console.warn('WS parse error', err) }
      }
    }
    connect()
    return () => wsRef.current?.close()
  }, [])

  return connected
}

export default function App() {
  const [tab, setTab]               = useState('Dashboard')
  const [frames, setFrames]         = useState({})
  const [incidents, setIncidents]   = useState([])

  const handleMessage = useCallback((msg) => {
    if (msg.type === 'frame') {
      setFrames(prev => ({
        ...prev,
        [msg.camera_id]: {
          image:           msg.image,
          counts:          msg.counts,
          unique_counts:   msg.unique_counts ?? msg.counts ?? {},
          in_frame_counts: msg.in_frame_counts ?? {},
          timestamp:       msg.timestamp,
          camera_name:     msg.camera_name,
        },
      }))
    } else if (msg.type === 'incident') {
      setIncidents(prev => [msg, ...prev].slice(0, 50))
    }
  }, [])

  const connected = useWebSocket(handleMessage)

  return (
    <div className="min-h-screen flex flex-col relative">
      {/* Ambient background glow */}
      <div className="fixed inset-0 pointer-events-none overflow-hidden">
        <div className="absolute -top-[40%] -left-[20%] w-[60%] h-[60%] rounded-full
                        bg-brand-500/[0.03] blur-[120px]" />
        <div className="absolute -bottom-[30%] -right-[20%] w-[50%] h-[50%] rounded-full
                        bg-brand-600/[0.02] blur-[100px]" />
      </div>

      {/* Header */}
      <header className="sticky top-0 z-30 border-b border-white/[0.06]
                         bg-surface-0/80 backdrop-blur-xl">
        <div className="flex items-center gap-4 px-6 h-16">
          {/* Logo */}
          <div className="flex items-center gap-2.5 mr-2">
            <div className="w-8 h-8 rounded-lg bg-brand-600/20 flex items-center justify-center">
              <span className="text-lg leading-none">🚦</span>
            </div>
            <span className="text-base font-bold tracking-tight text-gradient">
              TrafficWatch
            </span>
          </div>

          {/* Connection badge */}
          <div className={`badge ${connected
            ? 'bg-brand-500/10 text-brand-400 border border-brand-500/20'
            : 'bg-red-500/10 text-red-400 border border-red-500/20'}`}>
            {connected
              ? <><Wifi size={12} /><span className="w-1.5 h-1.5 rounded-full bg-brand-400 live-dot" /> Live</>
              : <><WifiOff size={12} /> Reconnecting</>}
          </div>

          {/* Incident badge */}
          {incidents.length > 0 && (
            <button
              onClick={() => setTab('Alerts')}
              className="badge bg-amber-500/10 text-amber-400 border border-amber-500/20
                         hover:bg-amber-500/20 transition-colors cursor-pointer"
            >
              <AlertTriangle size={12} />
              {incidents.length} incident{incidents.length !== 1 ? 's' : ''}
            </button>
          )}

          {/* Nav tabs */}
          <nav className="flex gap-1 ml-auto">
            {TABS.map(({ id, icon: Icon, label }) => (
              <button
                key={id}
                onClick={() => setTab(id)}
                className={`flex items-center gap-2 px-3.5 py-2 rounded-xl text-sm font-medium
                           transition-all duration-200
                  ${tab === id
                    ? 'bg-brand-600/15 text-brand-400 shadow-glow-sm'
                    : 'text-gray-500 hover:text-gray-300 hover:bg-surface-300/50'}`}
              >
                <Icon size={16} strokeWidth={tab === id ? 2.2 : 1.8} />
                <span className="hidden sm:inline">{label}</span>
              </button>
            ))}
          </nav>
        </div>
      </header>

      {/* Content */}
      <main className="flex-1 p-4 md:p-6 lg:p-8 relative z-10">
        <div className="animate-fade-in" key={tab}>
          {tab === 'Dashboard' && <Dashboard frames={frames} />}
          {tab === 'Alerts'    && <Alerts    incidents={incidents} />}
          {tab === 'Upload'    && <UploadPage />}
          {tab === 'Search'    && <SearchPage />}
        </div>
      </main>
    </div>
  )
}
