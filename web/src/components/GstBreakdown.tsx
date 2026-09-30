// Live GST preview shown before saving — mirrors login_dashboard.py's
// Karnataka (CGST+SGST) vs outside-Karnataka (IGST) breakdown used across
// Sales Entry, Quotation, and Invoice forms.
export function GstBreakdown({ value, state, gstPct }: { value: number; state: string; gstPct: number }) {
  const isKarnataka = state.trim().toLowerCase() === 'karnataka'
  const halfPct = Math.round((gstPct / 2) * 10) / 10

  if (value <= 0) return null

  if (isKarnataka) {
    const cgst = (value * halfPct) / 100
    const sgst = (value * halfPct) / 100
    const gstTotal = cgst + sgst
    const grand = value + gstTotal
    return (
      <div className="mb-4">
        <p className="mb-2 rounded-lg bg-green-50 px-3 py-1.5 text-xs text-green-700">📍 Karnataka → CGST + SGST</p>
        <div className="grid grid-cols-5 gap-2 rounded-lg border border-neutral-200 bg-neutral-50 p-3 text-center text-xs">
          <div><div className="text-neutral-500">Value</div><div className="tabular-nums font-semibold">₹{value.toLocaleString('en-IN')}</div></div>
          <div><div className="text-neutral-500">CGST ({halfPct}%)</div><div className="tabular-nums font-semibold">₹{cgst.toLocaleString('en-IN')}</div></div>
          <div><div className="text-neutral-500">SGST ({halfPct}%)</div><div className="tabular-nums font-semibold">₹{sgst.toLocaleString('en-IN')}</div></div>
          <div><div className="text-neutral-500">GST Total</div><div className="tabular-nums font-semibold">₹{gstTotal.toLocaleString('en-IN')}</div></div>
          <div><div className="text-neutral-500">Grand Total</div><div className="tabular-nums font-semibold text-brand-primary">₹{grand.toLocaleString('en-IN')}</div></div>
        </div>
      </div>
    )
  }
  const igst = (value * gstPct) / 100
  const grand = value + igst
  return (
    <div className="mb-4">
      <p className="mb-2 rounded-lg bg-amber-50 px-3 py-1.5 text-xs text-amber-700">🌐 Outside Karnataka → IGST</p>
      <div className="grid grid-cols-4 gap-2 rounded-lg border border-neutral-200 bg-neutral-50 p-3 text-center text-xs">
        <div><div className="text-neutral-500">Value</div><div className="tabular-nums font-semibold">₹{value.toLocaleString('en-IN')}</div></div>
        <div><div className="text-neutral-500">IGST ({gstPct}%)</div><div className="tabular-nums font-semibold">₹{igst.toLocaleString('en-IN')}</div></div>
        <div><div className="text-neutral-500">GST Total</div><div className="tabular-nums font-semibold">₹{igst.toLocaleString('en-IN')}</div></div>
        <div><div className="text-neutral-500">Grand Total</div><div className="tabular-nums font-semibold text-brand-primary">₹{grand.toLocaleString('en-IN')}</div></div>
      </div>
    </div>
  )
}
