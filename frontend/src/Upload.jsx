import { useState, useEffect, useCallback, useRef } from 'react'
import {
  Upload as UploadIcon, FileVideo, CheckCircle2, XCircle,
  Loader2, RefreshCw, Film, HardDrive,
} from 'lucide-react'

function statusMeta(s) {
  switch (s) {
    case 'done':       return { color: 'text-green-400', bg: 'bg-green-500/10', icon: CheckCircle2 }
    case 'error':      return { color: 'text-red-400',   bg: 'bg-red-500/10',   icon: XCircle }
    case 'processing': return { color: 'text-amber-400', bg: 'bg-amber-500/10', icon: Loader2 }
    default:           return { color: 'text-gray-400',  bg: 'bg-gray-500/10',  icon: Film }
  }
}

export default function Upload() {
  const [file, setFile]     = useState(null)
  const [busy, setBusy]     = useState(false)
  const [msg, setMsg]       = useState(null)
  const [jobs, setJobs]     = useState([])
  const [dragOver, setDragOver] = useState(false)
  const inputRef = useRef(null)

  const loadJobs = useCallback(() => {
    fetch('/api/uploads').then(r => r.json()).then(setJobs).catch(() => {})
  }, [])

  useEffect(() => { loadJobs() }, [loadJobs])
  useEffect(() => {
    const id = setInterval(loadJobs, 4000)
    return () => clearInterval(id)
  }, [loadJobs])

  async function onUpload(e) {
    e.preventDefault()
    if (!file) return
    setBusy(true)
    setMsg(null)
    const fd = new FormData()
    fd.append('file', file)
    try {
      const res = await fetch('/api/uploads', { method: 'POST', body: fd })
      const j = await res.json()
      if (!res.ok) {
        const errText =
          typeof j.detail === 'string' ? j.detail
          : Array.isArray(j.detail)    ? j.detail.map(d => d.msg).join('; ')
          :                              res.statusText
        throw new Error(errText)
      }
      setMsg({
        ok: true,
        text: `Queued as job ${j.job_id.slice(0, 8)}... — camera_id "${j.camera_id}". Check Search tab when done.`,
      })
      setFile(null)
      if (inputRef.current) inputRef.current.value = ''
      loadJobs()
    } catch (err) {
      setMsg({ ok: false, text: err.message })
    } finally {
      setBusy(false)
    }
  }

  function handleDrop(e) {
    e.preventDefault()
    setDragOver(false)
    const f = e.dataTransfer.files?.[0]
    if (f) setFile(f)
  }

  return (
    <div className="space-y-6 max-w-3xl mx-auto">
      <div>
        <div className="flex items-center gap-2 mb-1">
          <UploadIcon size={16} className="text-gray-500" />
          <h2 className="text-sm font-semibold text-gray-400 uppercase tracking-wider">
            Upload Traffic Footage
          </h2>
        </div>
        <p className="text-xs text-gray-600 leading-relaxed">
          MP4 / WebM / MOV / MKV files are scanned with the same detector as live cameras.
          Results appear in the <strong className="text-gray-400">Search</strong> tab under{' '}
          <code className="text-brand-400 bg-surface-300/60 px-1 py-0.5 rounded text-[10px]">
            camera_id LIKE 'upload-%'
          </code>.
        </p>
      </div>

      {/* Drop zone */}
      <form onSubmit={onUpload}>
        <div
          className={`card-glass border-2 border-dashed transition-all duration-200 cursor-pointer
            ${dragOver
              ? 'border-brand-500/50 bg-brand-500/5'
              : file
                ? 'border-brand-500/30 bg-brand-500/[0.02]'
                : 'border-surface-400/40 hover:border-surface-500/60'}`}
          onDragOver={e => { e.preventDefault(); setDragOver(true) }}
          onDragLeave={() => setDragOver(false)}
          onDrop={handleDrop}
          onClick={() => inputRef.current?.click()}
        >
          <input
            ref={inputRef}
            type="file"
            accept="video/mp4,video/webm,video/quicktime,.mkv"
            className="hidden"
            onChange={e => setFile(e.target.files?.[0] ?? null)}
          />

          <div className="flex flex-col items-center py-10 gap-3">
            {file ? (
              <>
                <FileVideo size={36} className="text-brand-400" />
                <div className="text-center">
                  <p className="text-sm font-medium text-gray-200">{file.name}</p>
                  <p className="text-xs text-gray-500 mt-0.5">
                    {(file.size / 1024 / 1024).toFixed(1)} MB
                  </p>
                </div>
              </>
            ) : (
              <>
                <div className="w-14 h-14 rounded-2xl bg-surface-300/60 flex items-center justify-center">
                  <UploadIcon size={24} className="text-gray-500" />
                </div>
                <div className="text-center">
                  <p className="text-sm text-gray-300 font-medium">
                    Drop a video file or click to browse
                  </p>
                  <p className="text-xs text-gray-600 mt-1">
                    MP4, WebM, MOV, or MKV
                  </p>
                </div>
              </>
            )}
          </div>
        </div>

        <button type="submit" className="btn-primary w-full mt-3" disabled={busy || !file}>
          {busy ? (
            <span className="flex items-center justify-center gap-2">
              <Loader2 size={16} className="animate-spin" /> Uploading...
            </span>
          ) : (
            <span className="flex items-center justify-center gap-2">
              <UploadIcon size={16} /> Upload & Process
            </span>
          )}
        </button>
      </form>

      {/* Status message */}
      {msg && (
        <div className={`text-sm px-4 py-3 rounded-xl border animate-slide-up
          ${msg.ok
            ? 'border-brand-500/20 bg-brand-500/5 text-gray-300'
            : 'border-red-500/20 bg-red-500/5 text-red-300'}`}>
          {msg.text}
        </div>
      )}

      {/* Recent jobs */}
      <section>
        <div className="flex items-center justify-between mb-3">
          <div className="flex items-center gap-2">
            <HardDrive size={14} className="text-gray-500" />
            <h3 className="text-sm font-semibold text-gray-400 uppercase tracking-wider">
              Recent Jobs
            </h3>
          </div>
          <button type="button" onClick={loadJobs}
                  className="flex items-center gap-1.5 text-xs text-gray-500 hover:text-gray-300
                             transition-colors">
            <RefreshCw size={12} /> Refresh
          </button>
        </div>

        <div className="card overflow-hidden !p-0">
          {jobs.length === 0 ? (
            <div className="flex flex-col items-center py-10 text-gray-600">
              <Film size={24} className="mb-2 opacity-40" />
              <p className="text-sm">No uploads yet.</p>
            </div>
          ) : (
            <div className="divide-y divide-surface-400/30">
              {jobs.map(j => {
                const meta = statusMeta(j.status)
                const StatusIcon = meta.icon
                return (
                  <div key={j.id} className="px-4 py-3.5 text-xs hover:bg-surface-300/20
                                             transition-colors">
                    <div className="flex items-center justify-between gap-3">
                      <div className="flex items-center gap-2 min-w-0">
                        <FileVideo size={14} className="text-gray-500 flex-shrink-0" />
                        <span className="text-gray-200 truncate font-medium"
                              title={j.original_filename}>
                          {j.original_filename}
                        </span>
                      </div>
                      <span className={`flex items-center gap-1.5 shrink-0 font-semibold
                                       ${meta.color}`}>
                        <StatusIcon size={13}
                                    className={j.status === 'processing' ? 'animate-spin' : ''} />
                        {j.status}
                      </span>
                    </div>
                    <div className="text-gray-600 font-mono mt-1 text-[10px]">
                      camera_id: {j.camera_id}
                    </div>
                    {j.error_message && (
                      <div className="text-red-400/80 mt-1 break-all">{j.error_message}</div>
                    )}
                  </div>
                )
              })}
            </div>
          )}
        </div>
      </section>
    </div>
  )
}
