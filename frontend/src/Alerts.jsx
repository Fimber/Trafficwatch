import { useState, useEffect } from 'react'
import { CheckCircle2, OctagonX, AlertTriangle, TrafficCone, Clock, Image } from 'lucide-react'

const INCIDENT_META = {
  stopped_vehicle: {
    label: 'Stopped Vehicle',
    icon: TrafficCone,
    color: 'text-amber-400',
    bg: 'bg-amber-500/10',
    border: 'border-amber-500/20',
  },
  wrong_way: {
    label: 'Wrong-Way Driving',
    icon: OctagonX,
    color: 'text-red-400',
    bg: 'bg-red-500/10',
    border: 'border-red-500/20',
  },
  red_light: {
    label: 'Red Light Violation',
    icon: AlertTriangle,
    color: 'text-orange-400',
    bg: 'bg-orange-500/10',
    border: 'border-orange-500/20',
  },
}

function incidentMeta(type) {
  return INCIDENT_META[type] ?? {
    label: type,
    icon: AlertTriangle,
    color: 'text-gray-400',
    bg: 'bg-gray-500/10',
    border: 'border-gray-500/20',
  }
}

function timeAgo(isoUtc) {
  const diff = Date.now() - new Date(isoUtc + 'Z').getTime()
  const s = Math.floor(diff / 1000)
  if (s < 60)  return `${s}s ago`
  const m = Math.floor(s / 60)
  if (m < 60)  return `${m}m ago`
  const h = Math.floor(m / 60)
  return `${h}h ${m % 60}m ago`
}

function AlertCard({ alert, onResolve }) {
  const meta = incidentMeta(alert.incident_type)
  const Icon = meta.icon
  const [resolved, setResolved] = useState(alert.resolved === 1)

  async function handleResolve() {
    if (alert.id) {
      await fetch(`/api/incidents/${alert.id}/resolve`, { method: 'PATCH' })
    }
    setResolved(true)
    onResolve?.(alert.id)
  }

  return (
    <div className={`card-hover flex gap-4 transition-all duration-300
                     ${resolved ? 'opacity-40 scale-[0.98]' : ''}`}>
      {/* Icon */}
      <div className={`flex-shrink-0 w-11 h-11 rounded-xl ${meta.bg} border ${meta.border}
                       flex items-center justify-center`}>
        <Icon size={20} className={meta.color} />
      </div>

      {/* Content */}
      <div className="flex-1 min-w-0">
        <div className="flex items-center gap-2 flex-wrap">
          <span className={`badge ${meta.bg} ${meta.color} border ${meta.border}`}>
            {meta.label}
          </span>
          <span className="text-xs text-gray-500 font-medium">
            {alert.camera_name ?? alert.camera_id}
          </span>
          <span className="flex items-center gap-1 text-xs text-gray-600 ml-auto">
            <Clock size={10} />
            {timeAgo(alert.timestamp)}
          </span>
        </div>
        <p className="text-sm text-gray-300 mt-1.5 leading-relaxed truncate">
          {alert.description}
        </p>

        {alert.snapshot_path && (
          <a
            href={`/snapshots/${alert.snapshot_path.split(/[\\/]/).pop()}`}
            target="_blank"
            rel="noreferrer"
            className="mt-2.5 inline-flex items-center gap-1.5 text-xs text-brand-400
                       hover:text-brand-300 transition-colors"
          >
            <Image size={12} />
            View snapshot
          </a>
        )}
      </div>

      {/* Resolve button */}
      {!resolved ? (
        <button
          onClick={handleResolve}
          className="flex-shrink-0 self-start btn-ghost text-xs
                     border border-surface-400/50 hover:border-brand-500/30
                     hover:text-brand-400"
        >
          Resolve
        </button>
      ) : (
        <span className="flex-shrink-0 self-start flex items-center gap-1 text-xs text-brand-500">
          <CheckCircle2 size={14} /> Resolved
        </span>
      )}
    </div>
  )
}

export default function Alerts({ incidents: liveIncidents = [] }) {
  const [dbIncidents, setDbIncidents] = useState([])
  const [resolvedIds, setResolvedIds] = useState(new Set())

  useEffect(() => {
    fetch('/api/incidents?limit=40')
      .then(r => r.json())
      .then(setDbIncidents)
      .catch(() => {})
  }, [])

  const all = [
    ...liveIncidents.map(i => ({ ...i, _live: true })),
    ...dbIncidents,
  ].reduce((acc, item) => {
    const key = item.id ?? `${item.camera_id}:${item.timestamp}:${item.incident_type}`
    if (!acc.map.has(key)) {
      acc.map.set(key, item)
      acc.list.push(item)
    }
    return acc
  }, { map: new Map(), list: [] }).list

  const visible = all.filter(a => !resolvedIds.has(a.id))

  return (
    <div className="space-y-5 max-w-3xl mx-auto">
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-2">
          <AlertTriangle size={16} className="text-gray-500" />
          <h2 className="text-sm font-semibold text-gray-400 uppercase tracking-wider">
            Incident Feed
          </h2>
        </div>
        <span className="badge bg-surface-300 text-gray-500">
          {visible.length} open
        </span>
      </div>

      {visible.length === 0 ? (
        <div className="card text-center py-20">
          <CheckCircle2 size={40} className="mx-auto text-brand-500/40 mb-4" />
          <p className="text-gray-400 font-medium">All clear</p>
          <p className="text-xs text-gray-600 mt-1">No active incidents right now.</p>
        </div>
      ) : (
        <div className="space-y-3 stagger-children">
          {visible.map((a, i) => (
            <AlertCard
              key={a.id ?? i}
              alert={a}
              onResolve={(id) => id && setResolvedIds(s => new Set([...s, id]))}
            />
          ))}
        </div>
      )}
    </div>
  )
}
