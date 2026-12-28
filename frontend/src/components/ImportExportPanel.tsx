import { useEffect, useState } from 'react';
import { CheckCheck, Download, Upload } from 'lucide-react';
import { api } from '../api/client';

interface Props {
  onChanged: (msg: string) => void;
}

export function ImportExportPanel({ onChanged }: Props) {
  const [file, setFile] = useState<File | null>(null);
  const [preview, setPreview] = useState<Awaited<ReturnType<typeof api.previewImport>> | null>(null);
  const [overwriteCurated, setOverwriteCurated] = useState(false);
  const [pendingCount, setPendingCount] = useState(0);
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState('');

  async function refreshPending() {
    const p = await api.pendingExportIds();
    setPendingCount(p.count);
  }

  useEffect(() => {
    refreshPending().catch(() => undefined);
  }, []);

  async function handleFile(f: File) {
    setFile(f);
    setMsg('');
    setBusy(true);
    try {
      const p = await api.previewImport(f);
      setPreview(p);
    } catch (e) {
      setPreview(null);
      setMsg(e instanceof Error ? e.message : 'Preview failed');
    } finally {
      setBusy(false);
    }
  }

  async function handleCommit() {
    if (!file) return;
    setBusy(true); setMsg('');
    try {
      const res = await api.commitImport(file, overwriteCurated);
      setPreview(null);
      setFile(null);
      await refreshPending();
      onChanged(`Imported: ${res.inserted} new, ${res.updated} updated, ${res.preserved_curated} curated preserved`);
    } catch (e) {
      setMsg(e instanceof Error ? e.message : 'Import failed');
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="stack">
      <section className="glass-card stack">
        <div className="between">
          <div>
            <h2 style={{ margin: 0, fontSize: 18 }}>Export Updates to Nway ERP</h2>
            <div className="text-xs muted">Pending changed/new items since last upload: <b>{pendingCount}</b></div>
          </div>
          <span className={`chip ${pendingCount > 0 ? 'info' : 'ok'}`}>{pendingCount} pending</span>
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
            disabled={busy || pendingCount === 0}
            onClick={async () => {
              if (!window.confirm(`Mark all ${pendingCount} changed items as uploaded to Nway ERP?`)) return;
              await api.markUploaded([]);
              await refreshPending();
              onChanged('Marked pending batch as uploaded to Nway');
            }}
          >
            <CheckCheck size={14} /> Mark Uploaded to Nway
          </button>
        </div>
      </section>

      <section className="glass-card stack">
        <div>
          <h2 style={{ margin: 0, fontSize: 18 }}>Import Nway ERP Master (.xls HTML table, .xlsx, .csv)</h2>
          <div className="text-xs muted">Smart Merge matches by deterministic ERP ID and preserves your curated codes, names, photos & aliases by default.</div>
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

        {msg && <div className="chip err">{msg}</div>}

        {preview && (
          <div className="glass-card stack" style={{ background: 'var(--bg-subtle)' }}>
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
