import { Copy } from 'lucide-react';

interface Props {
  code: string;
  onCopy?: (code: string) => void;
  compact?: boolean;
}

export function CodeAnatomyBadge({ code, onCopy, compact = false }: Props) {
  const c = (code || '').toUpperCase();
  const isEq12 = /^EQ[A-Z]{2}-[A-Z0-9]{5}\d{2}$/.test(c);

  if (isEq12) {
    const mt = c.slice(0, 2);
    const sub = c.slice(2, 4);
    const nc = c.slice(5, 10);
    const rn = c.slice(10, 12);
    return (
      <span className="row" style={{ gap: 6 }}>
        <span className="code-anatomy" style={compact ? { fontSize: 12, padding: 2 } : undefined}>
          <span className="seg seg-mt" title="MASTER (1-2): EQ (Equipment Parts)">{mt}</span>
          <span className="seg seg-gr" title={`SUB-CODE (3-4): ${sub}${sub === 'TH' ? ' (TOOTH)' : ''}`}>{sub}</span>
          <span className="muted" style={{ padding: '0 2px', fontWeight: 700 }}>-</span>
          <span className="seg seg-sp" title={`PART NAME CODE (6-10): ${nc}`}>{nc}</span>
          <span className="seg seg-rn" title={`RUNNING NO. (11-12): ${rn}`}>{rn}</span>
        </span>
        {onCopy && (
          <button
            className="btn btn-sm"
            title="Copy 12-char EQ part number"
            onClick={(e) => {
              e.stopPropagation();
              navigator.clipboard?.writeText(c);
              onCopy(c);
            }}
          >
            <Copy size={12} />
          </button>
        )}
      </span>
    );
  }

  if (c.length !== 11) {
    return <span className="chip warn mono">{c || 'UNASSIGNED'}</span>;
  }
  const mt = c.slice(0, 2);
  const gr = c.slice(2, 4);
  const tp = c.slice(4, 6);
  const sp = c.slice(6, 9);
  const rn = c.slice(9, 11);

  return (
    <span className="row" style={{ gap: 6 }}>
      <span className="code-anatomy" style={compact ? { fontSize: 12, padding: 2 } : undefined}>
        <span className="seg seg-mt" title={`MASTER (1-2): ${mt}`}>{mt}</span>
        <span className="seg seg-gr" title={`GROUP (3-4, dependent on ${mt}): ${gr}`}>{gr}</span>
        <span className="seg seg-tp" title={`TYPE (5-6): ${tp}`}>{tp}</span>
        <span className="seg seg-sp" title={`SPEC (7-9): ${sp}`}>{sp}</span>
        <span className="seg seg-rn" title={`RUNNING NO. (10-11): ${rn}`}>{rn}</span>
      </span>
      {onCopy && (
        <button
          className="btn btn-sm"
          title="Copy 11-char part number"
          onClick={(e) => {
            e.stopPropagation();
            navigator.clipboard?.writeText(c);
            onCopy(c);
          }}
        >
          <Copy size={12} />
        </button>
      )}
    </span>
  );
}
