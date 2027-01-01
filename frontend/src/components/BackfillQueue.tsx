import { useEffect, useState } from 'react';
import { ArrowLeftRight, ScanSearch, Sparkles, Wand2 } from 'lucide-react';
import { api } from '../api/client';
import type { HealthData, Item, RuleSuggestion, TaxonomyFacets } from '../types';
import { CodeAnatomyBadge } from './CodeAnatomyBadge';

interface Props {
  stats: HealthData['stats'] | null;
  onSelectItem: (id: string) => void;
  onChanged: (msg: string) => void;
  onCopy: (code: string) => void;
}

type QueueTab = 'unassigned' | 'nonmanual' | 'legacy' | 'swapped' | 'dups' | 'conflicts';

export function BackfillQueue({ stats, onSelectItem, onChanged, onCopy }: Props) {
  const initialTab: QueueTab =
    (stats?.swapped || 0) > 0
      ? 'swapped'
      : (stats?.sync_conflicts || 0) > 0
      ? 'conflicts'
      : (stats?.dup_clusters || 0) > 0
      ? 'dups'
      : 'unassigned';

  const [tab, setTab] = useState<QueueTab>(initialTab);
  const [q, setQ] = useState('');
  const [itemGroup, setItemGroup] = useState('');
  const [facets, setFacets] = useState<TaxonomyFacets | null>(null);
  const [items, setItems] = useState<Item[]>([]);
  const [total, setTotal] = useState(0);
  const [suggestions, setSuggestions] = useState<Record<string, RuleSuggestion>>({});
  const [selected, setSelected] = useState<Set<string>>(new Set());
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState('');
  const [err, setErr] = useState('');

  useEffect(() => {
    api.taxonomyFacets({ record_status: 'ACTIVE' }).then(setFacets).catch(() => undefined);
  }, []);

  async function load() {
    setErr('');
    const res = await api.listItems({
      queue: tab,
      q: q.trim() || undefined,
      item_group_erp: itemGroup || undefined,
      limit: 50,
      offset: 0,
    });
    setItems(res.items);
    setTotal(res.total);
    setSelected(new Set());
  }

  useEffect(() => {
    load().catch((e) => setErr(e instanceof Error ? e.message : 'Failed to load queue'));
  }, [tab, q, itemGroup]);

  async function runRuleSuggestions() {
    setBusy(true); setMsg(''); setErr('');
    try {
      const displayedIds = items.map((i) => i.id);
      const res = await api.backfillSuggestRules(tab, 50, 0, displayedIds);
      const map: Record<string, RuleSuggestion> = {};
      res.suggestions.forEach((s) => { map[s.item_id] = s; });
      setSuggestions((prev) => ({ ...prev, ...map }));
      setMsg(`Generated ${res.count} rule-based suggestions.`);
    } catch (e) {
      setErr(e instanceof Error ? e.message : 'Failed');
    } finally {
      setBusy(false);
    }
  }

  async function runAiSuggestions() {
    const ids = selected.size > 0 ? Array.from(selected).slice(0, 25) : items.slice(0, 10).map((i) => i.id);
    if (ids.length === 0) return;
    setBusy(true); setMsg(''); setErr('');
    try {
      const res = await api.backfillSuggestAi(ids);
      const map: Record<string, RuleSuggestion> = {};
      res.suggestions.forEach((s) => { map[s.item_id] = s; });
      setSuggestions((prev) => ({ ...prev, ...map }));
      setMsg(`AI VLM suggested ${res.suggestions.length} item(s).`);
    } catch (e) {
      setErr(e instanceof Error ? e.message : 'AI VLM unavailable');
    } finally {
      setBusy(false);
    }
  }

  async function runSimilarityScan() {
    setBusy(true); setMsg(''); setErr('');
    try {
      const res = await api.scanSimilarDuplicates();
      await load();
      onChanged(`Similarity scan finished: ${res.clusters_created} new, ${res.clusters_updated} updated same-use cluster(s).`);
    } catch (e) {
      setErr(e instanceof Error ? e.message : 'Scan failed');
    } finally {
      setBusy(false);
    }
  }

  async function commitSelected() {
    const payload = items
      .filter((it) => selected.has(it.id) && suggestions[it.id]?.master_code && suggestions[it.id]?.group_code)
      .map((it) => {
        const s = suggestions[it.id];
        return {
          item_id: it.id,
          master_code: s.master_code!,
          group_code: s.group_code!,
          type_code: s.type_code || 'GN',
          spec_code: s.spec_code || '000',
        };
      });
    if (payload.length === 0) {
      setMsg('Select rows that have valid suggestions first.');
      return;
    }
    setBusy(true); setMsg(''); setErr('');
    try {
      const res = await api.backfillCommit(payload);
      await load();
      onChanged(`Committed ${res.committed.length} code(s)` + (res.errors.length ? ` (${res.errors.length} error)` : ''));
    } catch (e) {
      setErr(e instanceof Error ? e.message : 'Commit failed');
    } finally {
      setBusy(false);
    }
  }

  const tabs: { key: QueueTab; label: string; count: number }[] = [
    { key: 'swapped', label: 'Swapped', count: stats?.swapped || 0 },
    { key: 'conflicts', label: 'Sync Conflicts', count: stats?.sync_conflicts || 0 },
    { key: 'dups', label: 'Dup Clusters', count: stats?.dup_clusters || 0 },
    { key: 'nonmanual', label: 'Non-Manual 11', count: stats?.nonmanual_11 || 0 },
    { key: 'legacy', label: 'Legacy / OEM', count: (stats?.legacy_nonstd || 0) + (stats?.oem_only || 0) },
    { key: 'unassigned', label: 'Unassigned', count: stats?.unassigned || 0 },
  ];

  return (
    <section className="glass-card stack">
      <div className="between">
        <div>
          <h2 style={{ margin: 0, fontSize: 18 }}>Backfill & Data Cleanup Queue ({total.toLocaleString()})</h2>
          <div className="text-xs muted">Fast rule-based batch suggestions, same-use similarity scan, and optional AI VLM</div>
        </div>
        <div className="row">
          {tab === 'dups' && (
            <button className="btn btn-primary btn-sm" disabled={busy} onClick={runSimilarityScan}>
              <ScanSearch size={13} /> Scan Similar Items
            </button>
          )}
          {(tab === 'unassigned' || tab === 'nonmanual' || tab === 'legacy') && (
            <>
              <button className="btn btn-sm" disabled={busy} onClick={runRuleSuggestions}>
                <Wand2 size={13} /> Rule Suggestions
              </button>
              <button className="btn btn-sm" disabled={busy} onClick={runAiSuggestions}>
                <Sparkles size={13} /> Ask AI VLM
              </button>
              <button className="btn btn-primary btn-sm" disabled={busy || selected.size === 0} onClick={commitSelected}>
                Approve Selected ({selected.size})
              </button>
            </>
          )}
        </div>
      </div>

      <div className="row">
        {tabs.map((t) => (
          <button
            key={t.key}
            className={`btn btn-sm ${tab === t.key ? 'btn-primary' : ''}`}
            onClick={() => setTab(t.key)}
          >
            {t.label} <span className="chip" style={{ padding: '1px 6px' }}>{t.count}</span>
          </button>
        ))}
      </div>

      {/* Inline Search & ERP Sub-Category Filter */}
      <div className="row">
        <input
          className="input"
          style={{ flex: '2 1 220px' }}
          placeholder="Filter queue items by name, ERP ID, OEM, legacy code…"
          value={q}
          onChange={(e) => setQ(e.target.value)}
        />
        <select className="select" style={{ flex: '1 1 200px' }} value={itemGroup} onChange={(e) => setItemGroup(e.target.value)}>
          <option value="">All ERP Sub-Categories</option>
          {(facets?.item_groups || []).map((g) => (
            <option key={g.name} value={g.name}>{g.name} ({g.item_count})</option>
          ))}
        </select>
        {(q || itemGroup) && (
          <button className="btn btn-sm" onClick={() => { setQ(''); setItemGroup(''); }}>Clear</button>
        )}
      </div>

      {err && <div className="chip err">{err}</div>}
      {msg && <div className="chip info">{msg}</div>}

      <div className="table-wrap">
        <table>
          <thead>
            <tr>
              <th style={{ width: 32 }}>
                <input
                  type="checkbox"
                  checked={items.length > 0 && selected.size === items.length}
                  onChange={(e) => setSelected(e.target.checked ? new Set(items.map((i) => i.id)) : new Set())}
                />
              </th>
              <th>ERP ID</th>
              <th>Item Name & Sub-Category</th>
              <th>Current / Legacy / Short</th>
              <th>Suggested Code / Cluster</th>
              <th>Action</th>
            </tr>
          </thead>
          <tbody>
            {items.map((it) => {
              const sug = suggestions[it.id];
              return (
                <tr key={it.id}>
                  <td>
                    <input
                      type="checkbox"
                      checked={selected.has(it.id)}
                      onChange={(e) => {
                        const next = new Set(selected);
                        if (e.target.checked) next.add(it.id);
                        else next.delete(it.id);
                        setSelected(next);
                      }}
                    />
                  </td>
                  <td className="mono">{it.erp_id || '—'}</td>
                  <td>
                    <b>{it.standardized_name}</b>
                    <div className="text-xs muted">
                      {it.parent_group_erp ? `${it.parent_group_erp} › ` : ''}{it.item_group_erp || '—'}
                    </div>
                  </td>
                  <td className="mono text-xs">
                    {it.swapped_short_flag ? (
                      <div>
                        <span className="chip err">SHORT: {it.short_name}</span>
                        <div className="muted">PART: {it.legacy_part_no || it.oem_part_no || '—'}</div>
                      </div>
                    ) : it.conflict_code ? (
                      <span className="chip err">CONFLICT: {it.conflict_code}</span>
                    ) : (
                      it.legacy_part_no || it.oem_part_no || it.part_no || 'BLANK'
                    )}
                  </td>
                  <td>
                    {sug?.preview_code ? (
                      <div>
                        <CodeAnatomyBadge code={sug.preview_code} compact onCopy={onCopy} />
                        {sug.note && <div className="text-xs muted" style={{ marginTop: 2 }}>{sug.note}</div>}
                      </div>
                    ) : sug?.error ? (
                      <span className="chip err">{sug.error}</span>
                    ) : it.dup_cluster_id ? (
                      <div>
                        <span className={`chip ${it.dup_cluster_type === 'FUNCTIONAL' ? 'warn' : 'info'}`}>
                          {it.dup_cluster_type === 'FUNCTIONAL' ? 'SAME FUNCTION' : 'EXACT DUP'}
                        </span>
                        {it.dup_cluster_reason && <div className="text-xs muted" style={{ marginTop: 2 }}>{it.dup_cluster_reason}</div>}
                      </div>
                    ) : (
                      <span className="text-xs muted">—</span>
                    )}
                  </td>
                  <td>
                    <div className="row" style={{ gap: 6 }}>
                      {it.swapped_short_flag && (
                        <button
                          className="btn btn-primary btn-sm"
                          onClick={async () => {
                            await api.fixSwap(it.id);
                            await load();
                            onChanged('Swap fixed');
                          }}
                        >
                          <ArrowLeftRight size={12} /> Swap Fix
                        </button>
                      )}
                      {tab === 'dups' && it.dup_cluster_id && (
                        <button
                          className="btn btn-sm"
                          onClick={async () => {
                            await api.dismissCluster(it.dup_cluster_id!);
                            await load();
                            onChanged('Cluster dismissed (Not Same)');
                          }}
                        >
                          Not Same
                        </button>
                      )}
                      <button className="btn btn-sm" onClick={() => onSelectItem(it.id)}>Open</button>
                    </div>
                  </td>
                </tr>
              );
            })}
            {items.length === 0 && (
              <tr><td colSpan={6} className="muted">No items match this queue/filter.</td></tr>
            )}
          </tbody>
        </table>
      </div>
    </section>
  );
}
