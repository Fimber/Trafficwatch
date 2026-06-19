import { useState } from 'react'
import {
  Search as SearchIcon, Sparkles, Loader2, Code2, ChevronDown,
  ChevronUp, TableProperties, AlertCircle, ToggleLeft,
} from 'lucide-react'

const EXAMPLES = [
  'List license numbers detected in the last 24 hours',
  'Show me all trucks that passed camera 2 after 6pm',
  'Vehicles from uploaded footage in the last 24 hours',
  'Trucks detected on uploads only since yesterday',
  'Any incidents on camera 1 today?',
  'How many motorcycles were detected this morning?',
  'List vehicles with license plates detected today',
  'Show stopped vehicle incidents from the last 24 hours',
]

const TYPE_COLORS = {
  car:        'text-green-400',
  motorcycle: 'text-amber-400',
  bus:        'text-blue-400',
  truck:      'text-purple-400',
}

function ResultTable({ results }) {
  if (!results.length) return (
    <div className="flex flex-col items-center py-10 text-gray-600">
      <TableProperties size={28} className="mb-2 opacity-40" />
      <p className="text-sm">No rows matched your query.</p>
    </div>
  )

  const keys = Object.keys(results[0])

  return (
    <div className="overflow-x-auto rounded-xl border border-surface-400/50">
      <table className="w-full text-xs">
        <thead>
          <tr className="bg-surface-300/60">
            {keys.map(k => (
              <th key={k}
                  className="px-4 py-3 text-left text-gray-400 font-semibold uppercase
                             tracking-wider whitespace-nowrap text-[10px]">
                {k.replace(/_/g, ' ')}
              </th>
            ))}
          </tr>
        </thead>
        <tbody className="divide-y divide-surface-400/30">
          {results.map((row, i) => (
            <tr key={i} className="hover:bg-surface-300/30 transition-colors">
              {keys.map(k => (
                <td key={k} className={`px-4 py-2.5 whitespace-nowrap
                  ${k === 'vehicle_type' ? TYPE_COLORS[row[k]] ?? 'text-gray-300' : 'text-gray-300'}`}>
                  {k === 'snapshot_path' && row[k] ? (
                    <a href={`/snapshots/${row[k].split(/[\\/]/).pop()}`}
                       target="_blank" rel="noreferrer"
                       className="underline text-brand-400 hover:text-brand-300 transition-colors">
                      view
                    </a>
                  ) : k === 'timestamp' && row[k] ? (
                    new Date(row[k] + 'Z').toLocaleString()
                  ) : (
                    row[k] == null ? <span className="text-gray-600">—</span> : String(row[k])
                  )}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

export default function Search() {
  const [query, setQuery]                       = useState('')
  const [loading, setLoading]                   = useState(false)
  const [result, setResult]                     = useState(null)
  const [showSql, setShowSql]                   = useState(false)
  const [uniquePlatesOnly, setUniquePlatesOnly] = useState(false)

  async function runSearch(q = query) {
    if (!q.trim()) return
    setLoading(true)
    setResult(null)
    setShowSql(false)
    try {
      const res = await fetch('/api/search', {
        method:  'POST',
        headers: { 'Content-Type': 'application/json' },
        body:    JSON.stringify({ query: q, unique_plates_only: uniquePlatesOnly }),
      })
      setResult(await res.json())
    } catch (err) {
      setResult({ error: err.message, results: [] })
    } finally {
      setLoading(false)
    }
  }

  function handleKey(e) {
    if (e.key === 'Enter') runSearch()
  }

  function runLicenseNumberSearch() {
    const q = 'Show plate_text, camera_id, timestamp where plate_text is not null in the last 24 hours'
    setQuery(q)
    runSearch(q)
  }

  return (
    <div className="space-y-6 max-w-4xl mx-auto">
      {/* Header */}
      <div>
        <div className="flex items-center gap-2 mb-1">
          <Sparkles size={16} className="text-brand-400" />
          <h2 className="text-sm font-semibold text-gray-400 uppercase tracking-wider">
            Natural Language Search
          </h2>
        </div>
        <p className="text-xs text-gray-600">
          Ask questions in plain English. Powered by Claude — only called when you search.
        </p>
      </div>

      {/* Search input */}
      <div className="card-glass p-1.5">
        <div className="flex gap-2">
          <div className="relative flex-1">
            <SearchIcon size={16} className="absolute left-3.5 top-1/2 -translate-y-1/2 text-gray-500" />
            <input
              className="w-full bg-surface-200/80 border border-surface-400/40 rounded-xl
                         pl-10 pr-4 py-3 text-sm text-gray-100 placeholder-gray-500
                         focus:outline-none focus:ring-2 focus:ring-brand-500/30 focus:border-brand-500/40
                         transition-all"
              placeholder="e.g. Show trucks on camera 1 after 5pm today"
              value={query}
              onChange={e => setQuery(e.target.value)}
              onKeyDown={handleKey}
            />
          </div>
          <button
            className="btn-primary flex items-center gap-2 whitespace-nowrap"
            onClick={() => runSearch()}
            disabled={loading || !query.trim()}
          >
            {loading ? (
              <><Loader2 size={16} className="animate-spin" /> Thinking...</>
            ) : (
              <><SearchIcon size={16} /> Search</>
            )}
          </button>
          <button
            className="btn-secondary whitespace-nowrap text-xs"
            onClick={runLicenseNumberSearch}
            disabled={loading}
            title="Quick plate lookup from recent detections"
          >
            Plates
          </button>
        </div>
      </div>

      {/* Options */}
      <label className="flex items-center gap-2 text-xs text-gray-400 cursor-pointer
                        hover:text-gray-300 transition-colors select-none">
        <input
          type="checkbox"
          checked={uniquePlatesOnly}
          onChange={e => setUniquePlatesOnly(e.target.checked)}
          className="rounded border-surface-500 bg-surface-300 text-brand-500
                     focus:ring-brand-500/30 focus:ring-offset-0"
        />
        <ToggleLeft size={14} />
        Unique plates only (dedupe repeated reads)
      </label>

      {/* Example queries */}
      <div className="flex flex-wrap gap-2">
        {EXAMPLES.map(ex => (
          <button
            key={ex}
            onClick={() => { setQuery(ex); runSearch(ex) }}
            className="text-xs px-3 py-1.5 rounded-full
                       bg-surface-300/60 hover:bg-surface-400/60
                       text-gray-400 hover:text-gray-200
                       border border-surface-400/40 hover:border-surface-500/60
                       transition-all duration-200"
          >
            {ex}
          </button>
        ))}
      </div>

      {/* Results */}
      {result && (
        <div className="card space-y-4 animate-slide-up">
          {/* Explanation */}
          {result.explanation && (
            <div className="flex gap-3 items-start p-3 rounded-xl bg-brand-500/5 border border-brand-500/10">
              <Sparkles size={16} className="text-brand-400 mt-0.5 flex-shrink-0" />
              <p className="text-sm text-gray-300 leading-relaxed">{result.explanation}</p>
            </div>
          )}

          {/* Error */}
          {result.error && (
            <div className="flex gap-3 items-start p-3 rounded-xl bg-red-500/5 border border-red-500/10">
              <AlertCircle size={16} className="text-red-400 mt-0.5 flex-shrink-0" />
              <p className="text-sm text-red-400">{result.error}</p>
            </div>
          )}

          {/* Count */}
          {result.results !== undefined && (
            <div className="flex items-center gap-2">
              <TableProperties size={14} className="text-gray-500" />
              <p className="text-xs text-gray-500">
                {result.count ?? result.results.length} row{result.results.length !== 1 ? 's' : ''} returned
              </p>
            </div>
          )}

          {/* SQL toggle */}
          {result.sql && (
            <div>
              <button
                onClick={() => setShowSql(v => !v)}
                className="flex items-center gap-1.5 text-xs text-gray-500 hover:text-gray-300
                           transition-colors"
              >
                <Code2 size={12} />
                {showSql ? 'Hide' : 'Show'} generated SQL
                {showSql ? <ChevronUp size={12} /> : <ChevronDown size={12} />}
              </button>
              {showSql && (
                <pre className="mt-2 text-xs bg-surface-100 border border-surface-400/40
                                rounded-xl p-4 overflow-x-auto text-green-400/80
                                whitespace-pre-wrap font-mono">
                  {result.sql}
                </pre>
              )}
            </div>
          )}

          {/* Table */}
          {result.results?.length > 0 && <ResultTable results={result.results} />}
        </div>
      )}
    </div>
  )
}
