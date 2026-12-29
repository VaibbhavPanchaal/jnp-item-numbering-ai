import { useEffect, useState } from 'react';
import { LayoutGrid, List } from 'lucide-react';
import { api } from '../api/client';
import type { Item, MasterCategory } from '../types';
import { CodeAnatomyBadge } from './CodeAnatomyBadge';

interface Props {
  masters: MasterCategory[];
  initialFilter?: { master?: string; group?: string; partNoStatus?: string };
  onSelectItem: (id: string) => void;
  onCopy: (code: string) => void;
}

export function CatalogGrid({ masters, initialFilter, onSelectItem, onCopy }: Props) {
  const [view, setView] = useState<'table' | 'grid'>('table');
  const [q, setQ] = useState('');
  const [mt, setMt] = useState(initialFilter?.master || '');
  const [gr, setGr] = useState(initialFilter?.group || '');
  const [status, setStatus] = useState(initialFilter?.partNoStatus || '');
  const [recStatus, setRecStatus] = useState('ACTIVE');
  const [offset, setOffset] = useState(0);
  const [total, setTotal] = useState(0);
  const [items, setItems] = useState<Item[]>([]);
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    if (initialFilter) {
      setMt(initialFilter.master || '');
      setGr(initialFilter.group || '');
      setStatus(initialFilter.partNoStatus || '');
      setOffset(0);
    }
  }, [initialFilter]);

  useEffect(() => {
    let active = true;
    setLoading(true);
    api
      .listItems({
        q: q.trim() || undefined,
        master_code: mt || undefined,
        group_code: gr || undefined,
        part_no_status: status || undefined,
        record_status: recStatus,
        limit: 50,
        offset,
      })
      .then((res) => {
        if (!active) return;
        setItems(res.items);
        setTotal(res.total);
      })
      .finally(() => active && setLoading(false));
    return () => {
      active = false;
    };
  }, [q, mt, gr, status, recStatus, offset]);

  const groups = masters.find((m) => m.code === mt)?.groups || [];

  return (
    <section className="glass-card stack">
      <div className="between">
        <div>
          <h2 style={{ margin: 0, fontSize: 18 }}>Master Catalog ({total.toLocaleString()})</h2>
          <div className="text-xs muted">Indexed lookup across ERP IDs, official codes, legacy codes, and OEM numbers</div>
        </div>
        <div className="row">
          <button className={`btn btn-sm ${view === 'grid' ? 'btn-primary' : ''}`} onClick={() => setView('grid')}>
            <LayoutGrid size={13} /> Bento
          </button>
          <button className={`btn btn-sm ${view === 'table' ? 'btn-primary' : ''}`} onClick={() => setView('table')}>
            <List size={13} /> Table
          </button>
        </div>
      </div>

      <div className="row">
        <input
          className="input"
          style={{ flex: '2 1 220px' }}
          placeholder="Filter name, part no., ERP ID, OEM…"
          value={q}
          onChange={(e) => { setQ(e.target.value); setOffset(0); }}
        />
        <select className="select" style={{ flex: '1 1 140px' }} value={mt} onChange={(e) => { setMt(e.target.value); setGr(''); setOffset(0); }}>
          <option value="">All Masters</option>
          {masters.map((m) => <option key={m.code} value={m.code}>{m.code} — {m.name}</option>)}
        </select>
        <select className="select" style={{ flex: '1 1 140px' }} value={gr} onChange={(e) => { setGr(e.target.value); setOffset(0); }} disabled={!mt}>
          <option value="">All Groups</option>
          {groups.map((g) => <option key={g.group_code} value={g.group_code}>{g.group_code} — {g.name}</option>)}
        </select>
        <select className="select" style={{ flex: '1 1 140px' }} value={status} onChange={(e) => { setStatus(e.target.value); setOffset(0); }}>
          <option value="">All Code States</option>
          <option value="OFFICIAL_11">OFFICIAL_11</option>
          <option value="UNASSIGNED">UNASSIGNED</option>
          <option value="NONMANUAL_11">NONMANUAL_11</option>
          <option value="LEGACY_NONSTD">LEGACY_NONSTD</option>
          <option value="OEM_ONLY">OEM_ONLY</option>
          <option value="SYNC_CONFLICT">SYNC_CONFLICT</option>
        </select>
        <select className="select" style={{ flex: '0 1 120px' }} value={recStatus} onChange={(e) => { setRecStatus(e.target.value); setOffset(0); }}>
          <option value="ACTIVE">Active</option>
          <option value="ARCHIVED">Archived</option>
          <option value="MERGED">Merged</option>
          <option value="ALL">All</option>
        </select>
      </div>

      {loading ? (
        view === 'table' ? (
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>ERP ID</th>
                  <th>Item Name</th>
                  <th>ERP Group</th>
                  <th>UOM</th>
                  <th>Official Part No.</th>
                  <th>Legacy / OEM</th>
                </tr>
              </thead>
              <tbody>
                {Array.from({ length: 8 }).map((_, idx) => (
                  <tr key={idx}>
                    <td><div className="skeleton" style={{ width: 42, height: 14 }} /></td>
                    <td><div className="skeleton" style={{ width: '75%', height: 14 }} /></td>
                    <td><div className="skeleton" style={{ width: 90, height: 14 }} /></td>
                    <td><div className="skeleton" style={{ width: 38, height: 14 }} /></td>
                    <td><div className="skeleton" style={{ width: 118, height: 22, borderRadius: 8 }} /></td>
                    <td><div className="skeleton" style={{ width: 84, height: 14 }} /></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <div className="bento-grid">
            {Array.from({ length: 8 }).map((_, idx) => (
              <div key={idx} className="glass-card stack" style={{ padding: 14, gap: 10 }}>
                <div className="skeleton" style={{ width: 58, height: 18, borderRadius: 999 }} />
                <div className="skeleton" style={{ width: '88%', height: 15 }} />
                <div className="skeleton" style={{ width: '55%', height: 12 }} />
                <div className="skeleton" style={{ width: 120, height: 24, borderRadius: 8 }} />
              </div>
            ))}
          </div>
        )
      ) : items.length === 0 ? (
        <div className="glass-card stack" style={{ padding: 28, alignItems: 'center', textAlign: 'center', background: 'var(--bg-subtle)' }}>
          <div style={{ fontWeight: 700, fontSize: 15 }}>No matching items found</div>
          <div className="text-sm muted">Try adjusting your search text, Master/Group filter, or Code State.</div>
          <button
            className="btn btn-sm btn-primary"
            onClick={() => { setQ(''); setMt(''); setGr(''); setStatus(''); setRecStatus('ACTIVE'); setOffset(0); }}
          >
            Reset filters
          </button>
        </div>
      ) : view === 'table' ? (
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>ERP ID</th>
                <th>Item Name</th>
                <th>ERP Group</th>
                <th>UOM</th>
                <th>Official Part No.</th>
                <th>Legacy / OEM</th>
              </tr>
            </thead>
            <tbody>
              {items.map((it) => (
                <tr key={it.id} style={{ cursor: 'pointer' }} onClick={() => onSelectItem(it.id)}>
                  <td className="mono">{it.erp_id || '—'}</td>
                  <td>
                    <div className="row" style={{ gap: 8 }}>
                      {it.primary_thumb_url && (
                        <img
                          src={it.primary_thumb_url}
                          alt=""
                          width={28}
                          height={28}
                          loading="lazy"
                          decoding="async"
                          style={{ width: 28, height: 28, objectFit: 'cover', borderRadius: 6 }}
                        />
                      )}
                      <div>
                        <div style={{ fontWeight: 600 }}>{it.standardized_name}</div>
                        <div className="row" style={{ gap: 4, marginTop: 2 }}>
                          {it.swapped_short_flag && <span className="chip err">SWAPPED</span>}
                          {it.dup_cluster_id && <span className="chip warn">DUP</span>}
                          {it.needs_erp_export && <span className="chip info">EXPORT</span>}
                          {it.is_placeholder && <span className="chip">PLACEHOLDER</span>}
                        </div>
                      </div>
                    </div>
                  </td>
                  <td className="text-xs muted">{it.item_group_erp || '—'}</td>
                  <td className="text-xs">{it.primary_uom || '—'}</td>
                  <td>
                    {it.part_no ? (
                      <CodeAnatomyBadge code={it.part_no} compact onCopy={onCopy} />
                    ) : (
                      <span className="chip warn">{it.part_no_status}</span>
                    )}
                  </td>
                  <td className="mono text-xs muted">{it.legacy_part_no || it.oem_part_no || '—'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <div className="bento-grid">
          {items.map((it) => (
            <div
              key={it.id}
              className="glass-card kpi-card stack"
              style={{ padding: 14, gap: 8 }}
              onClick={() => onSelectItem(it.id)}
            >
              <div className="between">
                <span className="chip mono">#{it.erp_id || 'NEW'}</span>
                <span className="text-xs muted">{it.primary_uom || ''}</span>
              </div>
              {it.primary_thumb_url && (
                <img
                  src={it.primary_thumb_url}
                  alt=""
                  height={110}
                  loading="lazy"
                  decoding="async"
                  style={{ width: '100%', height: 110, objectFit: 'cover', borderRadius: 10 }}
                />
              )}
              <div style={{ fontWeight: 600, fontSize: 13 }}>{it.standardized_name}</div>
              <div className="text-xs muted">{it.item_group_erp || '—'}</div>
              {it.part_no ? (
                <CodeAnatomyBadge code={it.part_no} compact onCopy={onCopy} />
              ) : (
                <span className="chip warn">{it.part_no_status}</span>
              )}
            </div>
          ))}
        </div>
      )}

      <div className="between">
        <span className="text-xs muted">
          Showing {total === 0 ? 0 : offset + 1}–{Math.min(offset + 50, total)} of {total}
        </span>
        <div className="row">
          <button className="btn btn-sm" disabled={offset === 0} onClick={() => setOffset(Math.max(0, offset - 50))}>
            Previous
          </button>
          <button className="btn btn-sm" disabled={offset + 50 >= total} onClick={() => setOffset(offset + 50)}>
            Next
          </button>
        </div>
      </div>
    </section>
  );
}
