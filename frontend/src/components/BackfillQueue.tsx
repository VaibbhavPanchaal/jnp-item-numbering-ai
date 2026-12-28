import { useEffect, useState } from 'react';
import { ArrowLeftRight, Sparkles, Wand2 } from 'lucide-react';
import { api } from '../api/client';
import type { HealthData, Item, RuleSuggestion } from '../types';
import { CodeAnatomyBadge } from './CodeAnatomyBadge';

interface Props {
  stats: HealthData['stats'] | null;
  onSelectItem: (id: string) => void;
  onChanged: (msg: string) => void;
  onCopy: (code: string) => void;
}

type QueueTab = 'unassigned' | 'nonmanual' | 'legacy' | 'swapped' | 'dups' | 'conflicts';

export function BackfillQueue({ stats, onSelectItem, onChanged, onCopy }: Props) {
  const [tab, setTab] = useState<QueueTab>('swapped');
  const [items, setItems] = useState<Item[]>([]);
  const [suggestions, setSuggestions] = useState<Record<string, RuleSuggestion>>({});
  const [selected, setSelected] = useState<Set<string>>(new Set());
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState('');

  async function load() {
    const res = await api.listItems({ queue: tab, limit: 50, offset: 0 });
    setItems(res.items);
    setSelected(new Set());
  }

  useEffect(() => {
    load().catch((e) => setMsg(e.message));
  }, [tab]);

  async function runRuleSuggestions() {
    setBusy(true); setMsg('');
    try {
      const displayedIds = items.map((i) => i.id);
      const res = await api.backfillSuggestRules(tab, 50, 0, displayedIds);
      const map: Record<string, RuleSuggestion> = {};
      res.suggestions.forEach((s) => { map[s.item_id] = s; });
      setSuggestions((prev) => ({ ...prev, ...map }));
      setMsg(`Generated ${res.count} rule-based suggestions.`);
    } catch (e) {
      setMsg(e instanceof Error ? e.message : 'Failed');
    } finally {
      setBusy(false);
    }
  }

  async function runAiSuggestions() {
    const ids = selected.size > 0 ? Array.from(selected).slice(0, 25) : items.slice(0, 10).map((i) => i.id);
    if (ids.length === 0) return;
    setBusy(true); setMsg('');
    try {
      const res = await api.backfillSuggestAi(ids);
      const map: Record<string, RuleSuggestion> = {};
      res.suggestions.forEach((s) => { map[s.item_id] = s; });
      setSuggestions((prev) => ({ ...prev, ...map }));
      setMsg(`AI VLM suggested ${res.suggestions.length} item(s).`);
    } catch (e) {
      setMsg(e instanceof Error ? e.message : 'AI VLM unavailable');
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
    setBusy(true); setMsg('');
    try {
      const res = await api.backfillCommit(payload);
      await load();
      onChanged(`Committed ${res.committed.length} code(s)` + (res.errors.length ? ` (${res.errors.length} error)` : ''));
    } catch (e) {
      setMsg(e instanceof Error ? e.message : 'Commit failed');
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
          <h2 style={{ margin: 0, fontSize: 18 }}>Backfill & Data Cleanup Queue</h2>
          <div className="text-xs muted">Fast rule-based batch suggestions + optional AI VLM (10–25 rows at a time)</div>
        </div>
        {(tab === 'unassigned' || tab === 'nonmanual' || tab === 'legacy') && (
          <div className="row">
            <button className="btn btn-sm" disabled={busy} onClick={runRuleSuggestions}>
              <Wand2 size={13} /> Rule Suggestions
            </button>
            <button className="btn btn-sm" disabled={busy} onClick={runAiSuggestions}>
              <Sparkles size={13} /> Ask AI VLM
            </button>
            <button className="btn btn-primary btn-sm" disabled={busy || selected.size === 0} onClick={commitSelected}>
              Approve Selected ({selected.size})
            </button>
          </div>
        )}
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
              <th>Item Name</th>
              <th>Current / Legacy / Short</th>
              <th>Suggested Official Code</th>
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
                    <div className="text-xs muted">{it.item_group_erp || '—'}</div>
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
                      <button className="btn btn-sm" onClick={() => onSelectItem(it.id)}>Open</button>
                    </div>
                  </td>
                </tr>
              );
            })}
            {items.length === 0 && (
              <tr><td colSpan={6} className="muted">Queue is empty.</td></tr>
            )}
          </tbody>
        </table>
      </div>
    </section>
  );
}
