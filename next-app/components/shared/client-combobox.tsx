import { Input } from "@/components/ui/input";

// Port of web/src/components/ClientCombobox.tsx — a plain <input> backed
// by a native <datalist> of known client names (from
// useDataEntryMeta().clients or /api/client/list), so a desk can either
// pick an existing client or type a new one. No fake autocomplete backend
// — the datalist is exactly the same real list the legacy component uses.
export function ClientCombobox({
  id,
  clients,
  value,
  onChange,
  className,
}: {
  id: string;
  clients: string[];
  value: string;
  onChange: (value: string) => void;
  className?: string;
}) {
  return (
    <>
      <Input list={id} className={className} value={value} onChange={(e) => onChange(e.target.value)} />
      <datalist id={id}>
        {clients.map((c) => (
          <option key={c} value={c} />
        ))}
      </datalist>
    </>
  );
}
