import { useEffect, useState } from 'react';
import { LayoutGrid, List, Plus, RotateCcw } from 'lucide-react';
import { api } from '../api/client';
import type { CatalogFilterPreset, Item, MasterCategory, TaxonomyFacets } from '../types';
import { CodeAnatomyBadge } from './CodeAnatomyBadge';

interface Props {
  masters: MasterCategory[];
  initialFilter?: CatalogFilterPreset;
  onAddNewItem: () => void;
  onSelectItem: (id: string) => void;
  onCopy: (code: string) => void;
}

export function CatalogGrid({ masters, initialFilter, onAddNewItem, onSelectItem, onCopy }: Props) {
  const [view, setView] = useState<'table' | 'grid'>('table');
  const [q, setQ] = useState('');
  const [parentGroup, setParentGroup] = useState(initialFilter?.parentGroup || '');
  const [itemGroup, setItemGroup] = useState(initialFilter?.itemGroup || '');
  const [itemType, setItemType] = useState('');
  const [mt, setMt] = useState(initialFilter?.master || '');
  const [gr, setGr] = useState(initialFilter?.group || '');
  const [taxMode, setTaxMode] = useState<'include_suggested' | 'official'>(initialFilter?.taxonomyMode || 'include_suggested');
  const [status, setStatus] = useState(initialFilter?.partNoStatus || '');
  const [recStatus, setRecStatus] = useState('ACTIVE');
  const [hasPhoto, setHasPhoto] = useState(false);
  const [onlySwapped, setOnlySwapped] = useState(false);
  const [onlyDup, setOnlyDup] = useState(false);
  const [onlyExport, setOnlyExport] = useState(false);
  const [onlyPlaceholder, setOnlyPlaceholder] = useState(false);
  const [offset, setOffset] = useState(0);
  const [total, setTotal] = useState(0);
  const [suggestedExtra, setSuggestedExtra] = useState(0);
  const [items, setItems] = useState<Item[]>([]);
  const [facets, setFacets] = useState<TaxonomyFacets | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');

  useEffect(() => {
    if (initialFilter) {
      setMt(initialFilter.master || '');
      setGr(initialFilter.group || '');
      setParentGroup(initialFilter.parentGroup || '');
      setItemGroup(initialFilter.itemGroup || '');
      setStatus(initialFilter.partNoStatus || '');
      setTaxMode(initialFilter.taxonomyMode || 'include_suggested');
      setOffset(0);
    }
  }, [initialFilter]);

  useEffect(() => {
    api
      .taxonomyFacets({ record_status: recStatus, parent_group_erp: parentGroup || undefined })
      .then((f) => setFacets(f))
      .catch(() => undefined);
  }, [recStatus, parentGroup]);

  useEffect(() => {
    let active = true;
    setLoading(true);
    setError('');
    api
      .listItems({
        q: q.trim() || undefined,
        parent_group_erp: parentGroup || undefined,
        item_group_erp: itemGroup || undefined,
        item_type_erp: itemType || undefined,
        master_code: mt || undefined,
        group_code: gr || undefined,
        taxonomy_mode: taxMode,
        part_no_status: status || undefined,
        record_status: recStatus,
        has_photo: hasPhoto ? true : undefined,
        swapped: onlySwapped ? true : undefined,
        is_dup: onlyDup ? true : undefined,
        needs_erp_export: onlyExport ? true : undefined,
        is_placeholder: onlyPlaceholder ? true : undefined,
        limit: 50,
        offset,
      })
      .then((res) => {
        if (!active) return;
        setItems(res.items);
        setTotal(res.total);
        setSuggestedExtra(res.suggested_unnumbered_count || 0);
      })
      .catch((e) => {
        if (!active) return;
        setItems([]);
        setTotal(0);
        setError(e instanceof Error ? e.message : 'Failed to load catalog items.');
      })
      .finally(() => active && setLoading(false));
    return () => {
      active = false;
    };
  }, [q, parentGroup, itemGroup, itemType, mt, gr, taxMode, status, recStatus, hasPhoto, onlySwapped, onlyDup, onlyExport, onlyPlaceholder, offset]);

  function resetAll() {
    setQ('');
    setParentGroup('');
    setItemGroup('');
    setItemType('');
    setMt('');
    setGr('');
    setTaxMode('include_suggested');
    setStatus('');
    setRecStatus('ACTIVE');
    setHasPhoto(false);
    setOnlySwapped(false);
    setOnlyDup(false);
    setOnlyExport(false);
    setOnlyPlaceholder(false);
    setOffset(0);
  }

  const facetMasters = facets?.masters || [];
  const activeFacetMaster = facetMasters.find((m) => m.code === mt);
  const officialGroups = activeFacetMaster?.groups || (masters.find((m) => m.code === mt)?.groups || []).map((g) => ({
    ...g,
    official_count: g.item_count,
    suggested_count: 0,
    total_count: g.item_count,
  }));

  const activeFilterCount = [
    q.trim(), parentGroup, itemGroup, itemType, mt, gr, status,
    recStatus !== 'ACTIVE' ? recStatus : '',
    hasPhoto ? '1' : '', onlySwapped ? '1' : '', onlyDup ? '1' : '', onlyExport ? '1' : '', onlyPlaceholder ? '1' : '',
  ].filter(Boolean).length;

  return (
    <section className="glass-card stack">
      <div className="between">
        <div>
          <h2 style={{ margin: 0, fontSize: 18 }}>Master Catalog ({total.toLocaleString()})</h2>
          <div className="text-xs muted">
            Multi-word search & cascading filters across ERP Categories, ERP Sub-Categories, and Official Manual v1.0 codes
          </div>
        </div>
        <div className="row">
          <button className="btn btn-primary btn-sm" onClick={onAddNewItem}>
            <Plus size={13} /> Add New Item
          </button>
          {activeFilterCount > 0 && (
            <button className="btn btn-sm" onClick={resetAll}>
              <RotateCcw size={13} /> Reset Filters ({activeFilterCount})
            </button>
          )}
          <button className={`btn btn-sm ${view === 'grid' ? 'btn-primary' : ''}`} onClick={() => setView('grid')}>
            <LayoutGrid size={13} /> Bento
          </button>
          <button className={`btn btn-sm ${view === 'table' ? 'btn-primary' : ''}`} onClick={() => setView('table')}>
            <List size={13} /> Table
          </button>
        </div>
      </div>

      {/* Row 1: Search + ERP Category & Sub-Category Hierarchy */}
      <div className="row">
        <input
          className="input"
          style={{ flex: '2 1 230px' }}
          placeholder="Search any words in any order (e.g. '53 OPC', 'UPVC 1.5'), ERP ID, OEM, HSN, brand…"
          value={q}
          onChange={(e) => { setQ(e.target.value); setOffset(0); }}
        />
        <select
          className="select"
          style={{ flex: '1 1 175px' }}
          value={parentGroup}
          onChange={(e) => { setParentGroup(e.target.value); setItemGroup(''); setOffset(0); }}
          title="ERP Parent Category (parent_group_erp)"
        >
          <option value="">All ERP Categories</option>
          {(facets?.parent_groups || []).map((p) => (
            <option key={p.value} value={p.value}>{p.label} ({p.item_count})</option>
          ))}
        </select>
        <select
          className="select"
          style={{ flex: '1 1 190px' }}
          value={itemGroup}
          onChange={(e) => { setItemGroup(e.target.value); setOffset(0); }}
          title="ERP Sub-Category (item_group_erp) — always enabled"
        >
          <option value="">All ERP Sub-Categories</option>
          {(facets?.item_groups || []).map((g) => (
            <option key={g.name} value={g.name}>{g.name} ({g.item_count})</option>
          ))}
        </select>
        <select
          className="select"
          style={{ flex: '1 1 155px' }}
          value={itemType}
          onChange={(e) => { setItemType(e.target.value); setOffset(0); }}
          title="ERP Item Type"
        >
          <option value="">All ERP Types</option>
          {(facets?.item_types || []).map((t) => (
            <option key={t.value} value={t.value}>{t.label} ({t.item_count})</option>
          ))}
        </select>
      </div>

      {/* Row 2: Official Manual v1.0 Master & Sub-Category + Code State + Lifecycle */}
      <div className="row">
        <select
          className="select"
          style={{ flex: '1 1 165px' }}
          value={mt}
          onChange={(e) => { setMt(e.target.value); setGr(''); setOffset(0); }}
          title="Official Manual v1.0 Master (includes ERP-suggested unnumbered items by default)"
        >
          <option value="">All Official Masters</option>
          {(facetMasters.length > 0 ? facetMasters : masters.map((m) => ({ ...m, official_count: 0, suggested_count: 0, total_count: 0 }))).map((m) => (
            <option key={m.code} value={m.code}>
              {m.code} — {m.name} ({taxMode === 'official' ? m.official_count : m.total_count})
            </option>
          ))}
        </select>
        <select
          className="select"
          style={{ flex: '1 1 175px' }}
          value={gr}
          onChange={(e) => { setGr(e.target.value); setOffset(0); }}
          disabled={!mt}
          title="Official Sub-Category (Group Code) dependent on Master"
        >
          <option value="">{mt ? 'All Sub-Categories' : 'Pick Official Master first'}</option>
          {officialGroups.map((g) => (
            <option key={g.group_code} value={g.group_code}>
              {g.group_code} — {g.name} ({taxMode === 'official' ? g.official_count : g.total_count})
            </option>
          ))}
        </select>
        <select className="select" style={{ flex: '1 1 140px' }} value={status} onChange={(e) => { setStatus(e.target.value); setOffset(0); }}>
          <option value="">All Code States</option>
          <option value="OFFICIAL_11">OFFICIAL_11 (General)</option>
          <option value="OFFICIAL_EQ_12">OFFICIAL_EQ_12 (EQ Parts)</option>
          <option value="UNASSIGNED">UNASSIGNED</option>
          <option value="NONMANUAL_11">NONMANUAL_11</option>
          <option value="LEGACY_NONSTD">LEGACY_NONSTD</option>
          <option value="OEM_ONLY">OEM_ONLY</option>
          <option value="SYNC_CONFLICT">SYNC_CONFLICT</option>
        </select>
        <select className="select" style={{ flex: '0 1 115px' }} value={recStatus} onChange={(e) => { setRecStatus(e.target.value); setOffset(0); }}>
          <option value="ACTIVE">Active</option>
          <option value="ARCHIVED">Archived</option>
          <option value="MERGED">Merged</option>
          <option value="ALL">All</option>
        </select>
        <button
          className={`btn btn-sm ${taxMode === 'official' ? 'btn-primary' : ''}`}
          onClick={() => { setTaxMode(taxMode === 'official' ? 'include_suggested' : 'official'); setOffset(0); }}
          title="Toggle between Official+Suggested (default) and strict Official-only items"
        >
          {taxMode === 'official' ? 'Official Only' : 'Official + Suggested'}
        </button>
      </div>

      {/* Quick Flag Pills */}
      <div className="row text-xs" style={{ gap: 6 }}>
        <button className={`btn btn-sm ${hasPhoto ? 'btn-primary' : ''}`} onClick={() => { setHasPhoto((v) => !v); setOffset(0); }}>
          Has Photo ({facets?.flags.has_photo ?? 0})
        </button>
        <button className={`btn btn-sm ${onlySwapped ? 'btn-primary' : ''}`} onClick={() => { setOnlySwapped((v) => !v); setOffset(0); }}>
          Swapped ({facets?.flags.swapped ?? 0})
        </button>
        <button className={`btn btn-sm ${onlyDup ? 'btn-primary' : ''}`} onClick={() => { setOnlyDup((v) => !v); setOffset(0); }}>
          Duplicate ({facets?.flags.duplicates ?? 0})
        </button>
        <button className={`btn btn-sm ${onlyExport ? 'btn-primary' : ''}`} onClick={() => { setOnlyExport((v) => !v); setOffset(0); }}>
          Pending Export ({facets?.flags.needs_export ?? 0})
        </button>
        <button className={`btn btn-sm ${onlyPlaceholder ? 'btn-primary' : ''}`} onClick={() => {
          const next = !onlyPlaceholder;
          setOnlyPlaceholder(next);
          if (next) setRecStatus('ALL');
          setOffset(0);
        }}>
          Placeholder ({facets?.flags.placeholders ?? 0})
        </button>
      </div>

      {error && <div className="chip err">{error}</div>}

      {taxMode === 'official' && mt && suggestedExtra > 0 && (
        <div className="glass-card between text-xs" style={{ padding: '10px 14px', borderColor: 'var(--warning)', background: 'var(--warning-soft)' }}>
          <span>
            <b>{suggestedExtra.toLocaleString()}</b> unnumbered item(s) also map to <b>{mt}{gr ? `-${gr}` : ''}</b> via ERP Sub-Category.
          </span>
          <button className="btn btn-sm btn-primary" onClick={() => { setTaxMode('include_suggested'); setOffset(0); }}>
            Show Official + Suggested
          </button>
        </div>
      )}

      {loading ? (
        view === 'table' ? (
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>ERP ID</th>
                  <th>Item Name</th>
                  <th>ERP Category › Sub-Category</th>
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
                    <td><div className="skeleton" style={{ width: 120, height: 14 }} /></td>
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
          <div className="text-sm muted">Try adjusting your search words, ERP Sub-Category, Official Master, or Lifecycle filter.</div>
          <button className="btn btn-sm btn-primary" onClick={resetAll}>Reset filters</button>
        </div>
      ) : view === 'table' ? (
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>ERP ID</th>
                <th>Item Name</th>
                <th>ERP Category › Sub-Category</th>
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
                          {it.match_source === 'SUGGESTED' && it.suggested_master && (
                            <span className="chip info" title="Suggested from ERP Sub-Category / non-manual prefix">
                              SUG: {it.suggested_master}-{it.suggested_group}
                            </span>
                          )}
                        </div>
                      </div>
                    </div>
                  </td>
                  <td className="text-xs muted">
                    {it.parent_group_erp ? <span>{it.parent_group_erp} › </span> : null}
                    <b>{it.item_group_erp || '—'}</b>
                  </td>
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
              <div className="text-xs muted">
                {it.parent_group_erp ? `${it.parent_group_erp} › ` : ''}{it.item_group_erp || '—'}
              </div>
              <div className="row" style={{ gap: 4 }}>
                {it.part_no ? (
                  <CodeAnatomyBadge code={it.part_no} compact onCopy={onCopy} />
                ) : (
                  <span className="chip warn">{it.part_no_status}</span>
                )}
                {it.match_source === 'SUGGESTED' && it.suggested_master && (
                  <span className="chip info">SUG: {it.suggested_master}-{it.suggested_group}</span>
                )}
              </div>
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
