import { useEffect, useState } from 'react';
import { AlarmClock, CheckCheck, ClipboardCheck, Copy, Download, Upload } from 'lucide-react';
import { api } from '../api/client';
import type { Item } from '../types';
import { CodeAnatomyBadge } from './CodeAnatomyBadge';

interface Props {
  onChanged: (msg: string) => void;
}

const CHECKLIST_STEPS: { key: string; label: string; fieldValue: (it: Item) => string }[] = [
  { key: 'name_copied', label: 'Item Name', fieldValue: (it) => it.standardized_name || it.name },
  { key: 'part_no_copied', label: 'Item Part No. (Official 11-Char)', fieldValue: (it) => it.part_no || '' },
  { key: 'short_copied', label: 'Short Name', fieldValue: (it) => it.short_name || '' },
  {
    key: 'category_set',
    label: 'Parent / Sub-Category / Item Type',
    fieldValue: (it) => [it.parent_group_erp, it.item_group_erp, it.item_type_erp].filter(Boolean).join(' / '),
  },
  {
    key: 'uom_set',
    label: 'Item Unit (Primary + Alt UOMs)',
    fieldValue: (it) => [it.primary_uom, ...(it.alt_uoms || [])].filter(Boolean).join(', '),
  },
  {
    key: 'hsn_tax_set',
    label: 'HSN / Tax Name / Purchase A/c',
    fieldValue: (it) => [it.hsn_code, it.tax_name, it.purchase_account].filter(Boolean).join(' | '),
  },
];

export function ImportExportPanel({ onChanged }: Props) {
  const [file, setFile] = useState<File | null>(null);
  const [preview, setPreview] = useState<Awaited<ReturnType<typeof api.previewImport>> | null>(null);
  const [overwriteCurated, setOverwriteCurated] = useState(false);
  const [pending, setPending] = useState<{ count: number; new_count: number; update_count: number; overdue_count: number; items: Item[] }>({
    count: 0, new_count: 0, update_count: 0, overdue_count: 0, items: [],
  });
  const [erpIdInputs, setErpIdInputs] = useState<Record<string, string>>({});
  const [expandedId, setExpandedId] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState('');
  const [err, setErr] = useState('');

  async function refreshPending() {
    const p = await api.pendingExportIds();
    setPending(p);
    setErpIdInputs((prev) => {
      const next = { ...prev };
      p.items.forEach((it) => { if (next[it.id] === undefined) next[it.id] = it.erp_id || ''; });
      return next;
    });
    if (!expandedId && p.items.length > 0) setExpandedId(p.items[0].id);
  }

  useEffect(() => {
    refreshPending().catch(() => undefined);
  }, []);

  async function copyVal(text: string, label: string) {
    if (!text) return;
    try {
      await navigator.clipboard.writeText(text);
      setMsg(`Copied ${label}`);
    } catch {
      setMsg(`Copy manually: ${text}`);
    }
  }

  async function toggleStep(it: Item, key: string, checked: boolean) {
    try {
      await api.updateErpChecklist(it.id, { checklist: { [key]: checked } });
      await refreshPending();
    } catch (e) {
      setErr(e instanceof Error ? e.message : 'Failed to save checklist step');
    }
  }

  async function snoozeOneDay(it: Item) {
    const later = new Date(Date.now() + 24 * 60 * 60 * 1000).toISOString();
    try {
      await api.updateErpChecklist(it.id, { remind_after: later });
      await refreshPending();
      onChanged(`Snoozed ERP reminder for "${it.standardized_name}" by 24h`);
    } catch (e) {
      setErr(e instanceof Error ? e.message : 'Snooze failed');
    }
  }

  async function markSingleAdded(it: Item) {
    setErr('');
    const val = (erpIdInputs[it.id] || '').trim();
    const isNew = it.erp_sync_status === 'PENDING_ADD' || !it.erp_id;
    if (isNew && !val) {
      setErr(`Enter the new Nway ERP ID for "${it.standardized_name}" before marking it added.`);
      return;
    }
    try {
      await api.markErpAdded(it.id, { erp_id: val || null });
      await refreshPending();
      onChanged(`Marked "${it.standardized_name}" as added to Nway ERP!`);
    } catch (e) {
      setErr(e instanceof Error ? e.message : 'Could not mark item as added');
    }
  }

  async function handleFile(f: File) {
    setFile(f);
    setMsg(''); setErr('');
    setBusy(true);
    try {
      const p = await api.previewImport(f);
      setPreview(p);
    } catch (e) {
      setPreview(null);
      setErr(e instanceof Error ? e.message : 'Preview failed');
    } finally {
      setBusy(false);
    }
  }

  async function handleCommit() {
    if (!file) return;
    setBusy(true); setMsg(''); setErr('');
    try {
      const res = await api.commitImport(file, overwriteCurated);
      setPreview(null);
      setFile(null);
      await refreshPending();
      onChanged(`Imported: ${res.inserted} new, ${res.updated} updated, ${res.preserved_curated} curated preserved`);
    } catch (e) {
      setErr(e instanceof Error ? e.message : 'Import failed');
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="stack">
      {/* Nway ERP Entry Checklist & Reminder Queue */}
      <section className="glass-card stack">
        <div className="between">
          <div>
            <div className="row" style={{ gap: 8 }}>
              <ClipboardCheck size={19} color="var(--accent)" />
              <h2 style={{ margin: 0, fontSize: 18 }}>Nway ERP Entry Checklist &amp; Reminders</h2>
            </div>
            <div className="text-xs muted" style={{ marginTop: 4 }}>
              Copy each field into Nway ERP, tick it off, enter the new Nway ERP ID (required for new items), then mark added to clear reminders.
            </div>
          </div>
          <div className="row">
            <span className={`chip ${pending.new_count > 0 ? 'warn' : 'ok'}`}>New: {pending.new_count}</span>
            <span className="chip info">Update: {pending.update_count}</span>
            {pending.overdue_count > 0 && <span className="chip err">Overdue (&gt;24h): {pending.overdue_count}</span>}
          </div>
        </div>

        {err && <div className="chip err">{err}</div>}
        {msg && <div className="chip info">{msg}</div>}

        {pending.items.length === 0 ? (
          <div className="help-callout ok text-sm">
            All caught up! Zero items waiting to be entered into Nway ERP.
          </div>
        ) : (
          <div className="stack" style={{ gap: 10 }}>
            {pending.items.map((it) => {
              const isNew = it.erp_sync_status === 'PENDING_ADD' || !it.erp_id;
              const expanded = expandedId === it.id;
              const doneCount = CHECKLIST_STEPS.filter((s) => Boolean(it.erp_checklist?.[s.key])).length;
              return (
                <div
                  key={it.id}
                  style={{
                    border: `1px solid ${it.is_overdue ? 'var(--danger)' : 'var(--border)'}`,
                    borderRadius: 12,
                    padding: 12,
                    background: 'var(--bg-solid)',
                  }}
                >
                  <div className="between" style={{ cursor: 'pointer' }} onClick={() => setExpandedId(expanded ? null : it.id)}>
                    <div className="row" style={{ gap: 8 }}>
                      <span className={`chip ${isNew ? 'warn' : 'info'}`}>{isNew ? 'NEW — ADD TO NWAY' : 'UPDATE IN NWAY'}</span>
                      {it.is_overdue && <span className="chip err">OVERDUE &gt;24H</span>}
                      {it.is_snoozed && <span className="chip">Snoozed</span>}
                      <b>{it.standardized_name}</b>
                      <span className="text-xs muted">{doneCount}/{CHECKLIST_STEPS.length} checked</span>
                    </div>
                    {it.part_no && <CodeAnatomyBadge code={it.part_no} compact onCopy={(c) => copyVal(c, 'Part No.')} />}
                  </div>

                  {expanded && (
                    <div className="stack" style={{ gap: 8, marginTop: 12, paddingTop: 10, borderTop: '1px solid var(--border)' }}>
                      {CHECKLIST_STEPS.map((step) => {
                        const val = step.fieldValue(it);
                        return (
                          <div key={step.key} className="between text-xs" style={{ gap: 8 }}>
                            <label className="row" style={{ gap: 8, cursor: 'pointer', flex: 1 }}>
                              <input
                                type="checkbox"
                                checked={Boolean(it.erp_checklist?.[step.key])}
                                onChange={(e) => toggleStep(it, step.key, e.target.checked)}
                              />
                              <span style={{ minWidth: 195, fontWeight: 600 }}>{step.label}</span>
                              <span className="mono muted">{val || '(blank)'}</span>
                            </label>
                            {val && (
                              <button className="btn btn-sm" style={{ padding: '2px 8px' }} onClick={() => copyVal(val, step.label)}>
                                <Copy size={11} /> Copy
                              </button>
                            )}
                          </div>
                        );
                      })}
                      <div className="between" style={{ marginTop: 6, paddingTop: 8, borderTop: '1px solid var(--border)' }}>
                        <div className="row" style={{ gap: 8 }}>
                          <input
                            className="input mono"
                            style={{ width: 200, padding: '6px 10px', fontSize: 13 }}
                            placeholder={isNew ? 'New Nway ERP ID (required)*' : 'Nway ERP ID'}
                            value={erpIdInputs[it.id] || ''}
                            onChange={(e) => setErpIdInputs((prev) => ({ ...prev, [it.id]: e.target.value }))}
                          />
                          <button className="btn btn-sm" onClick={() => snoozeOneDay(it)}>
                            <AlarmClock size={12} /> Snooze 1 Day
                          </button>
                        </div>
                        <button className="btn btn-success btn-sm" onClick={() => markSingleAdded(it)}>
                          <CheckCheck size={13} /> Mark Added to Nway ERP
                        </button>
                      </div>
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        )}
      </section>

      {/* Bulk Export */}
      <section className="glass-card stack">
        <div className="between">
          <div>
            <h2 style={{ margin: 0, fontSize: 18 }}>Bulk Export Updates to Nway ERP</h2>
            <div className="text-xs muted">Pending changed/new items since last upload: <b>{pending.count}</b></div>
          </div>
          <span className={`chip ${pending.count > 0 ? 'info' : 'ok'}`}>{pending.count} pending</span>
        </div>

        <div className="row">
          <a className="btn btn-primary" href="/api/export/nway-xlsx?changed_only=true">
            <Download size={14} /> Download 14-Col .xlsx (Changed Rows Only)
          </a>
          <a className="btn" href="/api/export/nway-xlsx?changed_only=false">
            <Download size={14} /> Full 14-Col .xlsx
          </a>
          <a className="btn" href="/api/export/audit-csv">
            <Download size={14} /> Full Audit .csv
          </a>
          <button
            className="btn btn-success"
            disabled={busy || pending.count === 0}
            onClick={async () => {
              if (!window.confirm(`Mark all ${pending.count} changed items as uploaded to Nway ERP?`)) return;
              await api.markUploaded([]);
              await refreshPending();
              onChanged('Marked pending batch as uploaded to Nway');
            }}
          >
            <CheckCheck size={14} /> Mark All Uploaded
          </button>
        </div>
      </section>

      {/* ERP Import */}
      <section className="glass-card stack">
        <div>
          <h2 style={{ margin: 0, fontSize: 18 }}>Import Nway ERP Master (.xls HTML table, .xlsx, .csv)</h2>
          <div className="text-xs muted">Smart Merge matches by deterministic ERP ID and preserves your curated codes, names, photos &amp; aliases by default.</div>
        </div>

        <label className="btn" style={{ width: 'fit-content', cursor: 'pointer' }}>
          <Upload size={14} /> Choose Nway ERP Export File
          <input
            type="file"
            hidden
            accept=".xls,.xlsx,.csv"
            onChange={(e) => {
              const f = e.target.files?.[0];
              if (f) handleFile(f);
              e.target.value = '';
            }}
          />
        </label>

        {preview && (
          <div className="stack" style={{ padding: 14, borderRadius: 12, background: 'var(--bg-subtle)', border: '1px solid var(--border)' }}>
            <div className="row">
              <span className="chip ok">Total: {preview.total_rows}</span>
              <span className="chip info">New: {preview.new_rows}</span>
              <span className="chip">Updates: {preview.existing_update_rows}</span>
              <span className="chip warn">Dup Clusters: {preview.suspected_dup_clusters}</span>
            </div>
            <div className="row text-xs">
              {Object.entries(preview.counts).map(([k, v]) => (
                <span key={k} className="chip">{k}: <b>{v}</b></span>
              ))}
            </div>
            <label className="row text-xs" style={{ cursor: 'pointer' }}>
              <input type="checkbox" checked={overwriteCurated} onChange={(e) => setOverwriteCurated(e.target.checked)} />
              Overwrite existing curated item names/notes (default OFF — safe Smart Merge)
            </label>
            <div className="row">
              <button className="btn btn-primary" disabled={busy} onClick={handleCommit}>
                Commit Import ({preview.total_rows} rows)
              </button>
              <button className="btn" onClick={() => { setPreview(null); setFile(null); }}>Cancel</button>
            </div>
          </div>
        )}
      </section>
    </div>
  );
}
