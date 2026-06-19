import { useState, useEffect } from 'react'
import { Camera, Radio, Eye, Car, Bike, Bus, Truck, TrendingUp } from 'lucide-react'
import {
  BarChart, Bar, XAxis, YAxis, Tooltip, ResponsiveContainer,
  CartesianGrid, Legend,
} from 'recharts'

const TYPE_META = {
  car:        { color: '#22c55e', bg: 'bg-green-500/10', text: 'text-green-400', label: 'Car',        icon: Car },
  motorcycle: { color: '#f59e0b', bg: 'bg-amber-500/10', text: 'text-amber-400', label: 'Okada/Moto', icon: Bike },
  bus:        { color: '#3b82f6', bg: 'bg-blue-500/10',  text: 'text-blue-400',  label: 'Bus',        icon: Bus },
  truck:      { color: '#a855f7', bg: 'bg-purple-500/10',text: 'text-purple-400',label: 'Truck',      icon: Truck },
}

const TOTAL_META = { color: '#6b7280', bg: 'bg-gray-500/10', text: 'text-gray-300', label: 'Total' }

function CountBadge({ type, count }) {
  const meta = TYPE_META[type] ?? TOTAL_META
  const Icon = meta.icon
  return (
    <div className={`flex items-center gap-2 px-3 py-2 rounded-xl ${meta.bg} min-w-[70px]`}>
      {Icon && <Icon size={14} className={meta.text} strokeWidth={2} />}
      <div className="flex flex-col">
        <span className={`text-lg font-bold leading-tight ${meta.text}`}>{count}</span>
        <span className="text-[9px] text-gray-500 uppercase tracking-wider font-medium">
          {meta.label}
        </span>
      </div>
    </div>
  )
}

function CameraTile({ camId, data }) {
  const {
    image, counts = {},
    unique_counts = counts,
    in_frame_counts = {},
    timestamp, camera_name,
  } = data ?? {}
  const uniqueTotal  = Object.values(unique_counts).reduce((s, n) => s + n, 0)
  const inFrameTotal = Object.values(in_frame_counts).reduce((s, n) => s + n, 0)

  return (
    <div className="card-hover group">
      {/* Title row */}
      <div className="flex items-center justify-between mb-3">
        <div className="flex items-center gap-2">
          <div className="w-7 h-7 rounded-lg bg-surface-400/50 flex items-center justify-center">
            <Camera size={14} className="text-gray-400" />
          </div>
          <span className="font-semibold text-sm text-gray-200 truncate">
            {camera_name ?? camId}
          </span>
        </div>
        {image && (
          <span className="badge bg-brand-500/10 text-brand-400 border border-brand-500/20">
            <span className="w-1.5 h-1.5 rounded-full bg-brand-400 live-dot" />
            Live
          </span>
        )}
      </div>

      {/* Video frame */}
      <div className="relative w-full aspect-video bg-surface-100 rounded-xl overflow-hidden
                      ring-1 ring-white/[0.04]">
        {image ? (
          <img
            src={`data:image/jpeg;base64,${image}`}
            alt={`Camera ${camId}`}
            className="w-full h-full object-cover"
          />
        ) : (
          <div className="absolute inset-0 flex flex-col items-center justify-center text-gray-600 gap-3">
            <Radio size={32} className="animate-pulse-soft" />
            <span className="text-sm font-medium">Waiting for stream...</span>
          </div>
        )}
        {timestamp && (
          <span className="absolute bottom-2 right-2 text-[10px] text-gray-300
                          bg-black/70 backdrop-blur-sm px-2 py-0.5 rounded-md font-medium">
            {new Date(timestamp + 'Z').toLocaleTimeString()}
          </span>
        )}
      </div>

      {/* Count badges */}
      {(Object.keys(unique_counts).length > 0 || Object.keys(in_frame_counts).length > 0) ? (
        <div className="mt-4 space-y-3">
          <div className="flex items-center gap-2">
            <Eye size={12} className="text-gray-500" />
            <span className="text-[11px] text-gray-500 uppercase tracking-wider font-medium">
              In Frame
            </span>
          </div>
          <div className="flex flex-wrap gap-2">
            <CountBadge type="__total__" count={inFrameTotal} />
            {Object.entries(in_frame_counts).map(([t, n]) => (
              <CountBadge key={`live-${t}`} type={t} count={n} />
            ))}
          </div>

          <div className="w-full h-px bg-surface-400/40" />

          <div className="flex items-center gap-2">
            <TrendingUp size={12} className="text-gray-500" />
            <span className="text-[11px] text-gray-500 uppercase tracking-wider font-medium">
              Unique (session)
            </span>
          </div>
          <div className="flex flex-wrap gap-2">
            <CountBadge type="__total__" count={uniqueTotal} />
            {Object.entries(unique_counts).map(([t, n]) => (
              <CountBadge key={`unique-${t}`} type={t} count={n} />
            ))}
          </div>
        </div>
      ) : (
        <p className="text-xs text-gray-600 mt-3 text-center py-2">
          No vehicles counted yet.
        </p>
      )}
    </div>
  )
}

function CustomTooltip({ active, payload, label }) {
  if (!active || !payload?.length) return null
  return (
    <div className="bg-surface-200/95 backdrop-blur-md border border-surface-400/60
                    rounded-xl p-3 shadow-lg text-xs">
      <p className="text-gray-300 font-semibold mb-1.5">{label}</p>
      {payload.map(p => (
        <div key={p.name} className="flex items-center gap-2 py-0.5">
          <span className="w-2.5 h-2.5 rounded-sm" style={{ background: p.fill ?? p.color }} />
          <span className="text-gray-400">{p.name}</span>
          <span className="ml-auto font-semibold text-gray-200">{p.value}</span>
        </div>
      ))}
    </div>
  )
}

function TrendChart({ cameraId }) {
  const [data, setData] = useState([])

  useEffect(() => {
    if (!cameraId) return
    fetch(`/api/stats/${cameraId}?hours=12`)
      .then(r => r.json())
      .then(json => {
        const byHour = {}
        for (const row of json.hourly ?? []) {
          const h = row.hour.slice(11, 16)
          byHour[h] = byHour[h] ?? { hour: h }
          byHour[h][row.vehicle_type] = row.count
        }
        setData(Object.values(byHour))
      })
      .catch(() => {})
  }, [cameraId])

  if (!data.length) return (
    <div className="flex flex-col items-center justify-center py-10 text-gray-600">
      <TrendingUp size={28} className="mb-2 opacity-40" />
      <p className="text-sm">No historical data yet</p>
      <p className="text-xs mt-1 text-gray-700">Detections will populate this chart.</p>
    </div>
  )

  return (
    <ResponsiveContainer width="100%" height={220}>
      <BarChart data={data} margin={{ top: 8, right: 8, bottom: 0, left: -20 }}>
        <CartesianGrid strokeDasharray="3 3" stroke="#27272a" vertical={false} />
        <XAxis
          dataKey="hour"
          tick={{ fontSize: 11, fill: '#71717a', fontFamily: 'Inter' }}
          axisLine={{ stroke: '#27272a' }}
          tickLine={false}
        />
        <YAxis
          tick={{ fontSize: 11, fill: '#71717a', fontFamily: 'Inter' }}
          axisLine={false}
          tickLine={false}
        />
        <Tooltip content={<CustomTooltip />} cursor={{ fill: 'rgba(255,255,255,0.03)' }} />
        <Legend
          wrapperStyle={{ fontSize: 11, fontFamily: 'Inter' }}
          iconType="circle"
          iconSize={8}
        />
        {Object.entries(TYPE_META).map(([type, meta]) => (
          <Bar
            key={type}
            dataKey={type}
            stackId="a"
            fill={meta.color}
            name={meta.label}
            radius={type === 'truck' ? [3, 3, 0, 0] : [0, 0, 0, 0]}
          />
        ))}
      </BarChart>
    </ResponsiveContainer>
  )
}

function CameraSelector({ selected, onChange }) {
  const [cameras, setCameras] = useState([])
  useEffect(() => {
    fetch('/api/cameras').then(r => r.json()).then(setCameras).catch(() => {})
  }, [])

  return (
    <select value={selected} onChange={e => onChange(e.target.value)} className="input text-sm py-1.5">
      {cameras.map(c => (
        <option key={c.id} value={c.id}>{c.name}</option>
      ))}
    </select>
  )
}

export default function Dashboard({ frames }) {
  const camIds = Object.keys(frames)
  const [chartCam, setChartCam] = useState('')

  useEffect(() => {
    if (!chartCam && camIds.length) setChartCam(camIds[0])
  }, [camIds.join(',')])

  return (
    <div className="space-y-8">
      {/* Camera grid */}
      <section>
        <div className="flex items-center gap-2 mb-4">
          <Camera size={16} className="text-gray-500" />
          <h2 className="text-sm font-semibold text-gray-400 uppercase tracking-wider">
            Live Cameras
          </h2>
          <span className="badge bg-surface-300 text-gray-500 ml-1">
            {camIds.length}
          </span>
        </div>
        {camIds.length === 0 ? (
          <div className="card text-center py-16 animate-pulse-soft">
            <Radio size={40} className="mx-auto text-gray-700 mb-4" />
            <p className="text-gray-500 font-medium">Connecting to camera streams...</p>
            <p className="text-xs mt-2 text-gray-600">
              Make sure the backend is running on port 8000.
            </p>
          </div>
        ) : (
          <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-5 stagger-children">
            {camIds.map(id => (
              <CameraTile key={id} camId={id} data={frames[id]} />
            ))}
          </div>
        )}
      </section>

      {/* Hourly trends */}
      <section className="card">
        <div className="flex items-center justify-between mb-5">
          <div className="flex items-center gap-2">
            <TrendingUp size={16} className="text-gray-500" />
            <h2 className="text-sm font-semibold text-gray-400 uppercase tracking-wider">
              Hourly Trend
            </h2>
            <span className="text-xs text-gray-600 font-normal normal-case ml-1">
              Last 12 hours
            </span>
          </div>
          <CameraSelector selected={chartCam} onChange={setChartCam} />
        </div>
        {chartCam && <TrendChart cameraId={chartCam} />}
      </section>
    </div>
  )
}
