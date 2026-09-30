// Mirrors login_dashboard.py's client_selectbox/client_selectbox_form: a
// searchable dropdown of known clients that still accepts a freely typed new
// name. A <datalist>-backed input gives the same "pick or type new" UX
// natively — no client is ever forced to exist in the list first.
export function ClientCombobox({
  id,
  value,
  onChange,
  clients,
  placeholder = 'Select or type client name…',
  className,
}: {
  id: string
  value: string
  onChange: (value: string) => void
  clients: string[]
  placeholder?: string
  className: string
}) {
  return (
    <>
      <input
        list={id}
        className={className}
        value={value}
        onChange={(e) => onChange(e.target.value)}
        placeholder={placeholder}
        autoComplete="off"
      />
      <datalist id={id}>
        {clients.map((c) => (
          <option key={c} value={c} />
        ))}
      </datalist>
    </>
  )
}
