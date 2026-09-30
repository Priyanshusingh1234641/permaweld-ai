// Same category palette as the original Streamlit dashboard (login_dashboard.py CAT_COLORS/CAT_ICONS).
export const CAT_COLORS: Record<string, { bg: string; border: string; dark: string }> = {
  OMEGA: { bg: '#E8F5E9', border: '#2E7D32', dark: '#1B5E20' },
  CTRL: { bg: '#E3F2FD', border: '#1565C0', dark: '#0D47A1' },
  MAGNA: { bg: '#FFF3E0', border: '#E65100', dark: '#BF360C' },
  TLV: { bg: '#F3E5F5', border: '#6A1B9A', dark: '#4A148C' },
  VELPLEX: { bg: '#FCE4EC', border: '#C62828', dark: '#880E4F' },
}

export const CAT_ICONS: Record<string, string> = {
  OMEGA: '🛢️',
  CTRL: '🎨',
  MAGNA: '⚙️',
  TLV: '🔧',
  VELPLEX: '🧪',
}

export const DEFAULT_CAT_COLOR = { bg: '#f8f8f8', border: '#888888', dark: '#333333' }
