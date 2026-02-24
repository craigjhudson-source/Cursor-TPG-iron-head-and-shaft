import { useState } from 'react'

const emptyRow = () => ({
  tag: '',
  club_speed: '',
  ball_speed: '',
  smash: '',
  launch_angle: '',
  spin_rate: '',
  carry: '',
  descent_angle: '',
  dispersion_left_right: '',
})

function numOrNull(v) {
  if (v === '' || v == null) return null
  const n = Number(v)
  return Number.isFinite(n) ? n : null
}

export default function ManualEntry({ onSubmit, loading }) {
  const [rows, setRows] = useState([emptyRow(), emptyRow(), emptyRow()])

  function addRow() {
    setRows((r) => [...r, emptyRow()])
  }

  function removeRow(i) {
    setRows((r) => r.filter((_, idx) => idx !== i))
  }

  function updateRow(i, field, value) {
    setRows((r) => {
      const next = r.map((row, idx) => (idx === i ? { ...row, [field]: value } : row))
      return next
    })
  }

  function handleSubmit(e) {
    e.preventDefault()
    const shots = rows
      .filter((row) => row.tag.trim() !== '')
      .map((row) => ({
        tag: row.tag.trim(),
        club_speed: numOrNull(row.club_speed),
        ball_speed: numOrNull(row.ball_speed),
        smash: numOrNull(row.smash),
        launch_angle: numOrNull(row.launch_angle),
        spin_rate: numOrNull(row.spin_rate),
        carry: numOrNull(row.carry),
        descent_angle: numOrNull(row.descent_angle),
        dispersion_left_right: numOrNull(row.dispersion_left_right),
      }))
    if (shots.length === 0) return
    onSubmit(shots)
  }

  const canSubmit = rows.some((r) => r.tag.trim() !== '')

  return (
    <form onSubmit={handleSubmit} className="rounded-xl border border-slate-700 bg-slate-900/40 p-6">
      <div className="mb-4 flex items-center justify-between">
        <h3 className="text-sm font-medium text-slate-300">Enter data manually</h3>
        <button
          type="button"
          onClick={addRow}
          className="text-xs text-turf-400 hover:text-turf-300"
        >
          + Add row
        </button>
      </div>
      <p className="mb-4 text-xs text-slate-500">
        Use the same <strong>Tag</strong> for each club/shaft (e.g. Gamer, Shaft A). Add multiple shots per tag for better averages.
      </p>
      <div className="overflow-x-auto">
        <table className="w-full text-left text-sm">
          <thead>
            <tr className="border-b border-slate-700 text-slate-400">
              <th className="pb-2 pr-2 font-medium">Tag *</th>
              <th className="pb-2 pr-2 font-medium">Club (mph)</th>
              <th className="pb-2 pr-2 font-medium">Ball (mph)</th>
              <th className="pb-2 pr-2 font-medium">Smash</th>
              <th className="pb-2 pr-2 font-medium">Launch (°)</th>
              <th className="pb-2 pr-2 font-medium">Spin (rpm)</th>
              <th className="pb-2 pr-2 font-medium">Carry (yd)</th>
              <th className="pb-2 pr-2 font-medium w-8"></th>
            </tr>
          </thead>
          <tbody>
            {rows.map((row, i) => (
              <tr key={i} className="border-b border-slate-800/80">
                <td className="py-1.5 pr-2">
                  <input
                    type="text"
                    value={row.tag}
                    onChange={(e) => updateRow(i, 'tag', e.target.value)}
                    placeholder="e.g. Gamer"
                    className="w-24 rounded border border-slate-700 bg-slate-800/80 px-2 py-1 text-slate-200 placeholder-slate-500 focus:border-turf-600 focus:outline-none"
                  />
                </td>
                <td className="py-1.5 pr-2">
                  <input
                    type="text"
                    inputMode="decimal"
                    value={row.club_speed}
                    onChange={(e) => updateRow(i, 'club_speed', e.target.value)}
                    placeholder="85"
                    className="w-14 rounded border border-slate-700 bg-slate-800/80 px-2 py-1 text-slate-200 placeholder-slate-500 focus:border-turf-600 focus:outline-none"
                  />
                </td>
                <td className="py-1.5 pr-2">
                  <input
                    type="text"
                    inputMode="decimal"
                    value={row.ball_speed}
                    onChange={(e) => updateRow(i, 'ball_speed', e.target.value)}
                    placeholder="112"
                    className="w-14 rounded border border-slate-700 bg-slate-800/80 px-2 py-1 text-slate-200 placeholder-slate-500 focus:border-turf-600 focus:outline-none"
                  />
                </td>
                <td className="py-1.5 pr-2">
                  <input
                    type="text"
                    inputMode="decimal"
                    value={row.smash}
                    onChange={(e) => updateRow(i, 'smash', e.target.value)}
                    placeholder="1.32"
                    className="w-14 rounded border border-slate-700 bg-slate-800/80 px-2 py-1 text-slate-200 placeholder-slate-500 focus:border-turf-600 focus:outline-none"
                  />
                </td>
                <td className="py-1.5 pr-2">
                  <input
                    type="text"
                    inputMode="decimal"
                    value={row.launch_angle}
                    onChange={(e) => updateRow(i, 'launch_angle', e.target.value)}
                    placeholder="18"
                    className="w-12 rounded border border-slate-700 bg-slate-800/80 px-2 py-1 text-slate-200 placeholder-slate-500 focus:border-turf-600 focus:outline-none"
                  />
                </td>
                <td className="py-1.5 pr-2">
                  <input
                    type="text"
                    inputMode="decimal"
                    value={row.spin_rate}
                    onChange={(e) => updateRow(i, 'spin_rate', e.target.value)}
                    placeholder="5200"
                    className="w-14 rounded border border-slate-700 bg-slate-800/80 px-2 py-1 text-slate-200 placeholder-slate-500 focus:border-turf-600 focus:outline-none"
                  />
                </td>
                <td className="py-1.5 pr-2">
                  <input
                    type="text"
                    inputMode="decimal"
                    value={row.carry}
                    onChange={(e) => updateRow(i, 'carry', e.target.value)}
                    placeholder="160"
                    className="w-14 rounded border border-slate-700 bg-slate-800/80 px-2 py-1 text-slate-200 placeholder-slate-500 focus:border-turf-600 focus:outline-none"
                  />
                </td>
                <td className="py-1.5 pr-2">
                  <button
                    type="button"
                    onClick={() => removeRow(i)}
                    className="text-slate-500 hover:text-red-400"
                    title="Remove row"
                  >
                    ×
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <button
        type="submit"
        disabled={!canSubmit || loading}
        className="mt-4 rounded-lg bg-turf-600 px-4 py-2 text-sm font-medium text-white hover:bg-turf-500 disabled:opacity-50"
      >
        {loading ? 'Processing…' : 'Get recommendations'}
      </button>
    </form>
  )
}
