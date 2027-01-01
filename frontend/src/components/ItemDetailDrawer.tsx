import { useEffect, useState } from 'react';
import { ArrowLeftRight, ImagePlus, Star, Trash2, X } from 'lucide-react';
import { api } from '../api/client';
import type { Item, MasterCategory } from '../types';
import { CodeAnatomyBadge } from './CodeAnatomyBadge';

interface Props {
  itemId: string;
  masters: MasterCategory[];
  onClose: () => void;
  onOpenChecklist?: () => void;
  onUpdated: (msg: string) => void;
  onCopy: (code: string) => void;
}

export function ItemDetailDrawer({ itemId, masters, onClose, onOpenChecklist, onUpdated, onCopy }: Props) {
  const [item, setItem] = useState<Item | null>(null);
  const [name, setName] = useState('');
  const [shortName, setShortName] = useState('');
  const [hsn, setHsn] = useState('');
  const [uom, setUom] = useState('');
  const [brand, setBrand] = useState('');
  const [aliases, setAliases] = useState('');
  const [mt, setMt] = useState('MT');
  const [gr, setGr] = useState('CM');
  const [tp, setTp] = useState('GN');
  const [spec, setSpec] = useState('000');
  const [mergeTarget, setMergeTarget] = useState('');
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState('');

  async function reload() {
    const d = await api.getItem(itemId);
    setItem(d);
    setName(d.standardized_name || d.name);
    setShortName(d.short_name || '');
    setHsn(d.hsn_code || '');
    setUom(d.primary_uom || '');
    setBrand(d.brand || '');
    setAliases((d.aliases || []).join(', '));
    setMt(d.master_code || 'MT');
    setGr(d.group_code || 'CM');
    setTp(d.type_code || 'GN');
    setSpec(d.spec_code || '000');
  }

  useEffect(() => {
    reload().catch((e) => setErr(e.message));
  }, [itemId]);

  const groups = masters.find((m) => m.code === mt)?.groups || [];

  useEffect(() => {
    if (groups.length > 0 && !groups.some((g) => g.group_code === gr)) {
      setGr(groups[0].group_code);
    }
  }, [mt, groups, gr]);

  async function saveEdits() {
    setBusy(true); setErr('');
    try {
      await api.updateItem(itemId, {
        standardized_name: name,
        short_name: shortName || null,
        hsn_code: hsn || null,
        primary_uom: uom || null,
        brand: brand || null,
        aliases: aliases.split(',').map((s) => s.trim()).filter(Boolean),
      });
      await reload();
      onUpdated('Saved item changes');
    } catch (e) {
      setErr(e instanceof Error ? e.message : 'Save failed');
    } finally {
      setBusy(false);
    }
  }

  async function assignOrRecode() {
    setBusy(true); setErr('');
    try {
      const updated = await api.assignCode(itemId, {
        master_code: mt, group_code: gr, type_code: tp, spec_code: spec || '000',
        allow_recode: item?.part_no_status === 'OFFICIAL_11' || item?.part_no_status === 'OFFICIAL_EQ_12',
      });
      await reload();
      onUpdated(`Assigned ${updated.part_no}`);
    } catch (e) {
      setErr(e instanceof Error ? e.message : 'Code assign failed');
    } finally {
      setBusy(false);
    }
  }

  async function swapFix() {
    setBusy(true); setErr('');
    try {
      await api.fixSwap(itemId);
      await reload();
      onUpdated('Swapped Short Name <-> Part No.');
    } catch (e) {
      setErr(e instanceof Error ? e.message : 'Swap failed');
    } finally {
      setBusy(false);
    }
  }

  async function uploadPhoto(file: File) {
    setBusy(true); setErr('');
    try {
      await api.uploadImage(itemId, file);
      await reload();
      onUpdated('Photo added');
    } catch (e) {
      setErr(e instanceof Error ? e.message : 'Upload failed');
    } finally {
      setBusy(false);
    }
  }

  async function doMerge() {
    if (!mergeTarget.trim()) return;
    setBusy(true); setErr('');
    try {
      await api.mergeItems(itemId, mergeTarget.trim());
      onUpdated('Merged duplicate item');
      onClose();
    } catch (e) {
      setErr(e instanceof Error ? e.message : 'Merge failed');
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="drawer-backdrop" onClick={onClose}>
      <div className="drawer-panel stack" onClick={(e) => e.stopPropagation()}>
        <div className="between">
          <div>
            <div className="row" style={{ gap: 6 }}>
              <span className="chip mono">ERP #{item?.erp_id || 'NEW'}</span>
              {item?.item_group_erp && (
                <span className="chip info">
                  {item.parent_group_erp ? `${item.parent_group_erp} › ` : ''}{item.item_group_erp}
                </span>
              )}
            </div>
            <h2 style={{ margin: '6px 0 0', fontSize: 18 }}>{item?.standardized_name || 'Loading…'}</h2>
          </div>
          <button className="btn btn-sm" onClick={onClose}><X size={15} /></button>
        </div>

        {err && <div className="chip err">{err}</div>}
        {item && (
          <>
            <div className="row">
              {item.part_no ? (
                <CodeAnatomyBadge code={item.part_no} onCopy={onCopy} />
              ) : (
                <span className="chip warn">{item.part_no_status}</span>
              )}
              {item.legacy_part_no && <span className="chip mono">Legacy: {item.legacy_part_no}</span>}
              {item.oem_part_no && <span className="chip mono">OEM: {item.oem_part_no}</span>}
              {item.conflict_code && <span className="chip err mono">Conflict: {item.conflict_code}</span>}
              {item.needs_erp_export && (
                <button
                  className="chip warn"
                  style={{ cursor: 'pointer', border: 'none' }}
                  onClick={() => onOpenChecklist?.()}
                >
                  {item.erp_sync_status === 'PENDING_ADD' ? 'Pending Add to Nway ERP' : 'Pending Update in Nway ERP'} →
                </button>
              )}
              {!item.needs_erp_export && item.erp_sync_status === 'ADDED_TO_ERP' && (
                <span className="chip ok">Added to Nway ERP</span>
              )}
            </div>

            {item.swapped_short_flag && (
              <button className="btn btn-primary btn-sm" disabled={busy} onClick={swapFix}>
                <ArrowLeftRight size={14} /> 1-Click Fix Swapped Short Name ↔ Part No.
              </button>
            )}

            {/* Details */}
            <div className="glass-card stack" style={{ padding: 14 }}>
              <div className="text-xs muted" style={{ fontWeight: 600 }}>Item Details</div>
              <input className="input" value={name} onChange={(e) => setName(e.target.value)} placeholder="Standardized Name" />
              <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr 1fr', gap: 8 }}>
                <input className="input" value={shortName} onChange={(e) => setShortName(e.target.value)} placeholder="Short Name" />
                <input className="input" value={hsn} onChange={(e) => setHsn(e.target.value)} placeholder="HSN Code" />
                <input className="input" value={uom} onChange={(e) => setUom(e.target.value)} placeholder="Primary UOM" />
              </div>
              <div style={{ display: 'grid', gridTemplateColumns: '1fr 2fr', gap: 8 }}>
                <input className="input" value={brand} onChange={(e) => setBrand(e.target.value)} placeholder="Brand" />
                <input className="input" value={aliases} onChange={(e) => setAliases(e.target.value)} placeholder="Aliases (comma-separated)" />
              </div>
              <button className="btn btn-primary btn-sm" disabled={busy} onClick={saveEdits}>Save Changes</button>
            </div>

            {/* Assign / Re-code */}
            <div className="glass-card stack" style={{ padding: 14 }}>
              <div className="text-xs muted" style={{ fontWeight: 600 }}>
                {item.part_no_status === 'OFFICIAL_11' || item.part_no_status === 'OFFICIAL_EQ_12' ? 'Re-code Official Part No.' : 'Assign Official Part No.'}
              </div>
              <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr 1fr 1fr', gap: 8 }}>
                <select className="select" value={mt} onChange={(e) => setMt(e.target.value)} title="Official Master">
                  {masters.filter((m) => m.has_subcategories).map((m) => (
                    <option key={m.code} value={m.code}>{m.code} — {m.name}</option>
                  ))}
                </select>
                <select className="select" value={gr} onChange={(e) => setGr(e.target.value)} title="Official Sub-Category (Group)">
                  {groups.map((g) => (
                    <option key={g.group_code} value={g.group_code}>{g.group_code} — {g.name}</option>
                  ))}
                </select>
                <input className="input mono" maxLength={2} value={tp} onChange={(e) => setTp(e.target.value.toUpperCase())} placeholder="TP" />
                <input className="input mono" maxLength={3} value={spec} onChange={(e) => setSpec(e.target.value.toUpperCase())} placeholder="SPEC" />
              </div>
              <button className="btn btn-success btn-sm" disabled={busy} onClick={assignOrRecode}>
                {item.part_no_status === 'OFFICIAL_11' || item.part_no_status === 'OFFICIAL_EQ_12' ? 'Re-code (keeps old in Legacy)' : 'Assign Next Official Code'}
              </button>
            </div>

            {/* Photos (max 5) */}
            <div className="glass-card stack" style={{ padding: 14 }}>
              <div className="between">
                <span className="text-xs muted" style={{ fontWeight: 600 }}>Photos ({item.images.length}/5)</span>
                {item.images.length < 5 && (
                  <label className="btn btn-sm" style={{ cursor: 'pointer' }}>
                    <ImagePlus size={13} /> Add
                    <input
                      type="file"
                      hidden
                      accept="image/jpeg,image/png,image/webp"
                      onChange={(e) => {
                        const f = e.target.files?.[0];
                        if (f) uploadPhoto(f);
                        e.target.value = '';
                      }}
                    />
                  </label>
                )}
              </div>
              <div className="row">
                {item.images.map((img) => (
                  <div key={img.id} style={{ position: 'relative' }}>
                    <img
                      src={img.thumb_url || img.orig_url || ''}
                      alt=""
                      width={82}
                      height={82}
                      loading="lazy"
                      decoding="async"
                      style={{
                        width: 82, height: 82, objectFit: 'cover', borderRadius: 10,
                        border: img.is_primary ? '2px solid var(--accent)' : '1px solid var(--border)',
                      }}
                    />
                    <div className="row" style={{ gap: 4, marginTop: 4, justifyContent: 'center' }}>
                      {!img.is_primary && (
                        <button
                          className="btn btn-sm"
                          title="Set primary"
                          onClick={async () => { await api.setPrimaryImage(item.id, img.id); reload(); }}
                        >
                          <Star size={11} />
                        </button>
                      )}
                      <button
                        className="btn btn-danger btn-sm"
                        title="Delete"
                        onClick={async () => { await api.deleteImage(item.id, img.id); reload(); }}
                      >
                        <Trash2 size={11} />
                      </button>
                    </div>
                  </div>
                ))}
                {item.images.length === 0 && <span className="text-xs muted">No photos attached yet.</span>}
              </div>
            </div>

            {/* Merge */}
            <div className="glass-card stack" style={{ padding: 14 }}>
              <div className="text-xs muted" style={{ fontWeight: 600 }}>Merge Duplicate Into This Item</div>
              <div className="row">
                <input
                  className="input mono"
                  style={{ flex: 1 }}
                  placeholder="Paste duplicate item UUID to merge & archive…"
                  value={mergeTarget}
                  onChange={(e) => setMergeTarget(e.target.value)}
                />
                <button className="btn btn-danger btn-sm" disabled={busy || !mergeTarget.trim()} onClick={doMerge}>
                  Merge
                </button>
              </div>
            </div>

            {/* Audit History */}
            {item.code_history && item.code_history.length > 0 && (
              <div className="glass-card stack" style={{ padding: 14 }}>
                <div className="text-xs muted" style={{ fontWeight: 600 }}>Code Audit History</div>
                {item.code_history.map((h) => (
                  <div key={h.id} className="text-xs" style={{ borderBottom: '1px solid var(--border)', paddingBottom: 6 }}>
                    <b>{h.action}</b> · <span className="mono">{h.old_code || '—'} → {h.new_code || '—'}</span>
                    <div className="muted">{h.operator_name || '—'} ({h.pc_id || '—'}) · {h.changed_at}</div>
                  </div>
                ))}
              </div>
            )}
          </>
        )}
      </div>
    </div>
  );
}
