import { useEffect, useState } from 'react';
import { Download, HardDrive, RefreshCw, RotateCcw, Upload } from 'lucide-react';
import { api } from '../api/client';
import type { BackupSnapshot } from '../types';

interface Props {
  onChanged: (msg: string) => void;
}

export function SyncPanel({ onChanged }: Props) {
  const [nasPath, setNasPath] = useState('');
  const [operator, setOperator] = useState('');
  const [status, setStatus] = useState<Awaited<ReturnType<typeof api.syncStatus>> | null>(null);
  const [backups, setBackups] = useState<BackupSnapshot[]>([]);
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState('');

  async function reload() {
    const [s, set] = await Promise.all([api.syncStatus(), api.settings()]);
    setStatus(s);
    setNasPath(s.nas_sync_path || '');
    setOperator(s.operator_name || '');
    setBackups(set.backups);
  }

  useEffect(() => {
    reload().catch((e) => setMsg(e.message));
  }, []);

  async function saveConfig() {
    setBusy(true); setMsg('');
    try {
      await api.updateSyncConfig({ nas_sync_path: nasPath, operator_name: operator });
      await reload();
      onChanged('Saved sync & operator settings');
    } catch (e) {
      setMsg(e instanceof Error ? e.message : 'Save failed');
    } finally {
      setBusy(false);
    }
  }

  async function runSync() {
    setBusy(true); setMsg('');
    try {
      const res = await api.runNasSync();
      await reload();
      onChanged(`Sync complete — Pushed ${res.pushed_items} items / Pulled ${res.pulled_items} items / Conflicts: ${res.conflicts}`);
    } catch (e) {
      setMsg(e instanceof Error ? e.message : 'NAS sync failed');
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="stack">
      <section className="glass-card stack">
        <div className="between">
          <div>
            <h2 style={{ margin: 0, fontSize: 18 }}>QNAP NAS Delta Sync</h2>
            <div className="text-xs muted">
              PC ID: <span className="mono">{status?.origin_pc_id || '—'}</span> · Syncs only updated records, WebP thumbnails & SigLIP vectors
            </div>
          </div>
          <span className={`chip ${status?.nas_reachable ? 'ok' : 'warn'}`}>
            {status?.nas_reachable ? 'NAS Reachable' : 'NAS Offline / Unset'}
          </span>
        </div>

        <div style={{ display: 'grid', gridTemplateColumns: '2fr 1fr', gap: 10 }}>
          <div>
            <label className="text-xs muted">NAS Sync Folder Path (e.g. \\YOUR-NAS\ItemSync\)</label>
            <input className="input mono" value={nasPath} onChange={(e) => setNasPath(e.target.value)} placeholder="\\YOUR-NAS\ItemSync\" />
          </div>
          <div>
            <label className="text-xs muted">Operator Name (Audit Stamp)</label>
            <input className="input" value={operator} onChange={(e) => setOperator(e.target.value)} />
          </div>
        </div>

        <div className="row">
          <button className="btn" disabled={busy} onClick={saveConfig}>Save Path & Operator</button>
          <button className="btn btn-primary" disabled={busy || !status?.nas_sync_path} onClick={runSync}>
            <RefreshCw size={14} /> Sync with NAS Now
          </button>
          <a className="btn" href="/api/sync/export-zip">
            <Download size={14} /> Export .jnp-sync.zip
          </a>
          <label className="btn" style={{ cursor: 'pointer' }}>
            <Upload size={14} /> Import .jnp-sync.zip
            <input
              type="file"
              hidden
              accept=".zip"
              onChange={async (e) => {
                const f = e.target.files?.[0];
                if (!f) return;
                setBusy(true);
                try {
                  const res = await api.importSyncZip(f);
                  await reload();
                  onChanged(`Imported ${res.pulled_items} item(s), ${res.conflicts} conflict(s)`);
                } catch (err) {
                  setMsg(err instanceof Error ? err.message : 'Zip import failed');
                } finally {
                  setBusy(false);
                  e.target.value = '';
                }
              }}
            />
          </label>
        </div>

        {msg && <div className="chip err">{msg}</div>}
        <div className="text-xs muted">
          Last pushed: {status?.last_pushed_at || 'Never'} · Last full sync: {status?.last_nas_sync_at || 'Never'} · Open conflicts: <b>{status?.conflicts_count || 0}</b>
        </div>
      </section>

      <section className="glass-card stack">
        <div className="between">
          <div>
            <h2 style={{ margin: 0, fontSize: 18 }}>Local Database Backups (Last 10)</h2>
            <div className="text-xs muted">Online WAL-safe SQLite snapshots taken automatically before every NAS sync & import</div>
          </div>
          <button
            className="btn btn-sm"
            disabled={busy}
            onClick={async () => {
              const res = await api.createBackup();
              setBackups(res.backups);
              onChanged(`Backup created: ${res.created}`);
            }}
          >
            <HardDrive size={13} /> Backup DB Now
          </button>
        </div>

        <div className="table-wrap">
          <table>
            <thead>
              <tr><th>Snapshot</th><th>Size</th><th>Created</th><th>Action</th></tr>
            </thead>
            <tbody>
              {backups.map((b) => (
                <tr key={b.filename}>
                  <td className="mono text-xs">{b.filename}</td>
                  <td className="text-xs">{(b.size_bytes / (1024 * 1024)).toFixed(2)} MB</td>
                  <td className="text-xs muted">{b.created_at}</td>
                  <td>
                    <button
                      className="btn btn-danger btn-sm"
                      onClick={async () => {
                        if (!window.confirm(`Restore DB from ${b.filename}? Current DB will be backed up first.`)) return;
                        const res = await api.restoreBackup(b.filename);
                        setBackups(res.backups);
                        onChanged(`Restored from ${res.restored_from}`);
                      }}
                    >
                      <RotateCcw size={12} /> Restore
                    </button>
                  </td>
                </tr>
              ))}
              {backups.length === 0 && (
                <tr><td colSpan={4} className="muted">No backups yet.</td></tr>
              )}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  );
}
