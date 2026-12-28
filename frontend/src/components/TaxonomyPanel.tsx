import { useEffect, useState } from 'react';
import { api } from '../api/client';
import type { MasterCategory } from '../types';
import { CodeAnatomyBadge } from './CodeAnatomyBadge';

interface Props {
  masters: MasterCategory[];
  onFilterCatalog: (mt: string, gr: string) => void;
  onCopy: (code: string) => void;
  onChanged: (msg: string) => void;
}

export function TaxonomyPanel({ masters, onFilterCatalog, onCopy, onChanged }: Props) {
  const [decodeInput, setDecodeInput] = useState('MTCMOP05301');
  const [decoded, setDecoded] = useState<Record<string, unknown> | null>(null);
  const [decodeErr, setDecodeErr] = useState('');
  const [escalations, setEscalations] = useState<
    { id: string; query_text: string | null; raw_name: string | null; suggested_master: string | null; suggested_group: string | null; reason: string; status: string; updated_at: string }[]
  >([]);
  const [extMap, setExtMap] = useState<{ legacy_prefix: string; suggested_master: string; suggested_group: string; note: string }[]>([]);

  async function loadExtras() {
    const [tax, esc] = await Promise.all([api.taxonomy(), api.listEscalations()]);
    setExtMap(tax.nonmanual_suggestions);
    setEscalations(esc);
  }

  useEffect(() => {
    loadExtras().catch(() => undefined);
  }, []);

  async function runDecode() {
    setDecodeErr('');
    try {
      const res = await api.decodeCode(decodeInput.trim());
      setDecoded(res);
    } catch (e) {
      setDecoded(null);
      setDecodeErr(e instanceof Error ? e.message : 'Invalid code');
    }
  }

  return (
    <div className="stack">
      <section className="glass-card stack">
        <h2 style={{ margin: 0, fontSize: 18 }}>Part Number Decoder (Manual §8)</h2>
        <div className="row">
          <input
            className="input mono"
            style={{ maxWidth: 260 }}
            value={decodeInput}
            onChange={(e) => setDecodeInput(e.target.value.toUpperCase())}
            placeholder="e.g. MTCMOP05301"
          />
          <button className="btn btn-primary" onClick={runDecode}>Decode</button>
          {decoded && <CodeAnatomyBadge code={String(decoded.code)} onCopy={onCopy} />}
        </div>
        {decodeErr && <div className="chip err">{decodeErr}</div>}
        {decoded && (
          <div className="row text-xs">
            <span className={`chip ${decoded.is_official_manual ? 'ok' : 'warn'}`}>
              {decoded.is_official_manual ? 'OFFICIAL MANUAL v1.0' : 'NON-MANUAL / LEGACY'}
            </span>
            <span className="chip">Master: {String(decoded.master_code)} ({String(decoded.master_name)})</span>
            <span className="chip">Group: {String(decoded.group_code)} ({String(decoded.group_name)})</span>
            <span className="chip">Type: {String(decoded.type_code)}</span>
            <span className="chip">Spec: {String(decoded.spec_code)}</span>
            <span className="chip">Run: {String(decoded.run_no)}</span>
            {Boolean(decoded.note) && <span className="chip warn">{String(decoded.note)}</span>}
          </div>
        )}
      </section>

      <section className="glass-card stack">
        <div className="between">
          <h2 style={{ margin: 0, fontSize: 18 }}>Official JNP Taxonomy (13 Masters × 50 Approved Groups)</h2>
          <span className="chip info">Strict Manual v1.0 — ad-hoc groups disabled</span>
        </div>
        <div className="bento-grid">
          {masters.map((m) => (
            <div key={m.code} className="glass-card stack" style={{ padding: 14, gap: 8 }}>
              <div className="between">
                <b style={{ fontSize: 14 }}>
                  <span className="mono" style={{ color: m.color_hex }}>{m.code}</span> · {m.name}
                </b>
                <span className="chip">{m.groups.length} grp</span>
              </div>
              {m.groups.length === 0 ? (
                <div className="text-xs muted">Undefined in current Manual v1.0 — items escalate or map to closest approved group.</div>
              ) : (
                <div className="row" style={{ gap: 5 }}>
                  {m.groups.map((g) => (
                    <button
                      key={g.group_code}
                      className="btn btn-sm"
                      style={{ fontSize: 11, padding: '3px 7px' }}
                      onClick={() => onFilterCatalog(m.code, g.group_code)}
                      title={`${m.name} -> ${g.name} (${g.item_count} items)`}
                    >
                      <span className="mono">{g.group_code}</span> {g.name} ({g.item_count})
                    </button>
                  ))}
                </div>
              )}
            </div>
          ))}
        </div>
      </section>

      <section className="glass-card stack">
        <h2 style={{ margin: 0, fontSize: 18 }}>Non-Manual Prefix Suggestions ({extMap.length})</h2>
        <div className="table-wrap">
          <table>
            <thead>
              <tr><th>Legacy Prefix</th><th>Suggested Manual v1.0</th><th>Reason / Mapping Note</th></tr>
            </thead>
            <tbody>
              {extMap.map((x) => (
                <tr key={x.legacy_prefix}>
                  <td className="mono"><b>{x.legacy_prefix}</b></td>
                  <td><span className="chip ok mono">{x.suggested_master}-{x.suggested_group}</span></td>
                  <td className="text-xs muted">{x.note}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      <section className="glass-card stack">
        <h2 style={{ margin: 0, fontSize: 18 }}>Open Escalation Queue ({escalations.length})</h2>
        {escalations.length === 0 ? (
          <div className="muted text-sm">No open escalations.</div>
        ) : (
          <div className="table-wrap">
            <table>
              <thead>
                <tr><th>Item / Query</th><th>Suggested</th><th>Reason</th><th>Action</th></tr>
              </thead>
              <tbody>
                {escalations.map((e) => (
                  <tr key={e.id}>
                    <td><b>{e.raw_name || e.query_text}</b></td>
                    <td className="mono">{e.suggested_master ? `${e.suggested_master}-${e.suggested_group || ''}` : '—'}</td>
                    <td className="text-xs muted">{e.reason}</td>
                    <td>
                      <button
                        className="btn btn-sm"
                        onClick={async () => {
                          await api.resolveEscalation(e.id, 'DISMISSED');
                          await loadExtras();
                          onChanged('Escalation dismissed');
                        }}
                      >
                        Dismiss
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </div>
  );
}
