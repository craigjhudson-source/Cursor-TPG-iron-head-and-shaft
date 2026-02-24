import { useRef } from 'react'

export default function UploadZone({
  onFileSelect,
  loading,
  accept,
  pendingFile,
  onGetRecommendations,
  onInspect,
  inspectLoading,
  inspectResult,
  baselineColumnIndices = [],
  onBaselineColumnIndicesChange,
}) {
  const inputRef = useRef(null)

  function handleToggleBaselineColumn(index, checked) {
    if (!onBaselineColumnIndicesChange) return
    if (checked) {
      onBaselineColumnIndicesChange([...baselineColumnIndices, index])
    } else {
      onBaselineColumnIndicesChange(baselineColumnIndices.filter((i) => i !== index))
    }
  }

  const columnNameByIndex = (idx) => {
    const c = (inspectResult?.columns || []).find((col) => col.index === idx)
    return c ? (typeof c.name === 'string' ? c.name : String(c.name)) : `Col ${idx}`
  }

  function handleChange(e) {
    const file = e.target.files?.[0]
    if (file) onFileSelect(file)
    e.target.value = ''
  }

  function handleDrop(e) {
    e.preventDefault()
    const file = e.dataTransfer.files?.[0]
    if (file) onFileSelect(file)
  }

  function handleDragOver(e) {
    e.preventDefault()
    e.dataTransfer.dropEffect = 'copy'
  }

  return (
    <div
      className="rounded-lg border-2 border-dashed border-slate-700 bg-slate-900/40 p-4 transition-colors hover:border-turf-600/50 hover:bg-slate-900/60"
      onDrop={handleDrop}
      onDragOver={handleDragOver}
    >
      <div className="flex flex-wrap items-center justify-center gap-2 text-center">
        <input
          ref={inputRef}
          type="file"
          accept={accept}
          onChange={handleChange}
          className="hidden"
        />
        <p className="text-xs text-slate-400">
          Drop <strong className="text-slate-300">TrackMan</strong> or <strong className="text-slate-300">Foresight</strong> file here, or
        </p>
        <button
          type="button"
          onClick={() => inputRef.current?.click()}
          disabled={loading}
          className="rounded bg-turf-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-turf-500 disabled:opacity-50"
        >
          {loading ? 'Processing…' : 'Choose file'}
        </button>
        {pendingFile && (
          <>
            <span className="text-slate-600">|</span>
            <span className="text-xs font-medium text-slate-300">{pendingFile.name}</span>
            <button
              type="button"
              onClick={() => onGetRecommendations?.(pendingFile)}
              disabled={loading}
              className="rounded bg-turf-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-turf-500 disabled:opacity-50"
            >
              {loading ? 'Processing…' : 'Get recommendations'}
            </button>
            <button
              type="button"
              onClick={() => onInspect?.(pendingFile)}
              disabled={inspectLoading}
              className="rounded border border-slate-600 bg-slate-800 px-3 py-1.5 text-xs font-medium text-slate-300 hover:bg-slate-700 disabled:opacity-50"
            >
              {inspectLoading ? 'Inspecting…' : 'Inspect file columns'}
            </button>
          </>
        )}
      </div>
      {pendingFile && inspectResult && (
        <div className="mt-3 rounded border border-slate-700 bg-slate-950/60 p-3 font-mono text-xs">
          {inspectResult.error ? (
            <p className="text-red-400">{inspectResult.error}</p>
          ) : (
            <>
              <p className="mb-2 text-slate-400">
                Columns ({inspectResult.columns?.length ?? 0}) · Rows: {inspectResult.row_count ?? 0}
              </p>
              <div className="max-h-48 overflow-y-auto text-slate-300">
                {(inspectResult.columns || []).map(({ index, name }) => (
                  <div key={index}>{index}: {JSON.stringify(name)}</div>
                ))}
              </div>
              {inspectResult.first_row && Object.keys(inspectResult.first_row).length > 0 && (
                <>
                  <p className="mt-3 mb-1 text-slate-400">First row (sample):</p>
                  <p className="mb-1 text-slate-500 text-[11px]">Check columns to include in baseline table (order = selection order).</p>
                  <div className="max-h-48 overflow-y-auto text-slate-300 space-y-0.5">
                    {(inspectResult.columns || []).map(({ index, name }) => {
                      const colName = typeof name === 'string' ? name : String(name)
                      const sampleVal = inspectResult.first_row[colName]
                      const isChecked = baselineColumnIndices.includes(index)
                      const orderPos = baselineColumnIndices.indexOf(index) + 1
                      return (
                        <label key={index} className="flex cursor-pointer items-center gap-2 rounded px-1 py-0.5 hover:bg-slate-800/60">
                          <input
                            type="checkbox"
                            checked={isChecked}
                            onChange={(e) => handleToggleBaselineColumn(index, e.target.checked)}
                            className="rounded border-slate-600 bg-slate-800 text-turf-500 focus:ring-turf-500"
                          />
                          <span className="w-6 text-slate-500">{index}</span>
                          <span className="min-w-0 truncate text-slate-300" title={colName}>{colName}</span>
                          <span className="text-slate-500">→</span>
                          <span className="text-slate-400">{sampleVal == null ? '—' : String(sampleVal)}</span>
                          {isChecked && orderPos > 0 && (
                            <span className="rounded bg-turf-700/50 px-1.5 py-0.5 text-[10px] font-medium text-turf-200">
                              #{orderPos}
                            </span>
                          )}
                        </label>
                      )
                    })}
                  </div>
                  {baselineColumnIndices.length > 0 && (
                    <div className="mt-2 rounded border border-turf-800/50 bg-turf-950/30 px-2 py-1.5 text-slate-300">
                      <span className="text-slate-400">Baseline columns (order): </span>
                      {baselineColumnIndices.map((idx, pos) => (
                        <span key={idx}>
                          {pos > 0 && ' · '}
                          <span className="font-medium text-turf-300">{pos + 1}) {columnNameByIndex(idx)} ({idx})</span>
                        </span>
                      ))}
                    </div>
                  )}
                </>
              )}
            </>
          )}
        </div>
      )}
    </div>
  )
}
