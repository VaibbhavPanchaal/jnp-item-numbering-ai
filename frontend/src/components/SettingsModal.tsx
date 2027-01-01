import { useEffect, useState } from 'react';
import { CheckCircle2, Download, ExternalLink, RefreshCw, RotateCw, Settings as SettingsIcon, X } from 'lucide-react';
import { api } from '../api/client';
import type { UpdateStatus } from '../types';

interface Props {
  operatorName: string;
  onClose: () => void;
  onUpdateStatusChanged: (st: UpdateStatus) => void;
  onToast: (msg: string) => void;
}

export function SettingsModal({ operatorName, onClose, onUpdateStatusChanged, onToast }: Props) {
  const [st, setSt] = useState<UpdateStatus | null>(null);
  const [busy, setBusy] = useState(false);

  async function refresh() {
    const data = await api.updateStatus();
    setSt(data);
    onUpdateStatusChanged(data);
  }

  useEffect(() => {
    refresh().catch(() => undefined);
    const timer = window.setInterval(() => {
      api.updateStatus().then((d) => { setSt(d); onUpdateStatusChanged(d); }).catch(() => undefined);
    }, 2000);
    return () => window.clearInterval(timer);
  }, []);

  async function handleCheck() {
    setBusy(true);
    try {
      const data = await api.checkUpdate();
      setSt(data);
      onUpdateStatusChanged(data);
      if (!data.available_update) onToast(data.last_error ? `Check failed: ${data.last_error}` : `You are up to date (v${data.current_version})`);
    } catch (e) {
      onToast(e instanceof Error ? e.message : 'Update check failed');
    } finally {
      setBusy(false);
    }
  }

  async function handleToggleAuto(checked: boolean) {
    try {
      await api.updateSettings({ auto_check_updates: checked });
      await refresh();
      onToast(checked ? 'Auto-update checks enabled' : 'Auto-update checks disabled');
    } catch (e) {
      onToast(e instanceof Error ? e.message : 'Failed to save setting');
    }
  }

  const avail = st?.available_update;
  const mb = avail && avail.patch_size_bytes > 0 ? (avail.patch_size_bytes / (1024 * 1024)).toFixed(1) : null;

  return (
    <div className="drawer-backdrop modal-backdrop" onClick={onClose}>
      <div className="modal-panel stack" style={{ maxWidth: 540 }} role="dialog" aria-modal="true" aria-label="Settings and Updates" onClick={(e) => e.stopPropagation()}>
        <div className="between">
          <div className="row" style={{ gap: 8 }}>
            <SettingsIcon size={19} color="var(--accent)" />
            <h2 style={{ margin: 0, fontSize: 19 }}>Settings &amp; App Updates</h2>
          </div>
          <button className="btn btn-sm" onClick={onClose} aria-label="Close"><X size={15} /></button>
        </div>

        <div className="row text-xs">
          <span className="chip info mono">App v{st?.current_version || '…'}</span>
          <span className="chip mono">Models v{st?.models_version ?? '…'}</span>
          <span className="chip">Operator: {operatorName}</span>
          {!st?.is_frozen && <span className="chip warn">Dev build (no self-overwrite)</span>}
        </div>

        <div className="stack" style={{ gap: 10, paddingTop: 10, borderTop: '1px solid var(--border)' }}>
          <div className="between">
            <div>
              <div style={{ fontWeight: 600, fontSize: 14 }}>Delta App-Only Updates (~50 MB)</div>
              <div className="text-xs muted">Updates only the app &amp; UI — never re-downloads 3.2 GB AI models or touches your DB/photos.</div>
            </div>
            <button className="btn btn-sm" disabled={busy || st?.checking} onClick={handleCheck}>
              <RefreshCw size={13} /> {st?.checking ? 'Checking…' : 'Check for Updates'}
            </button>
          </div>

          <label className="row text-sm" style={{ cursor: 'pointer' }}>
            <input
              type="checkbox"
              checked={Boolean(st?.auto_check_updates ?? true)}
              onChange={(e) => handleToggleAuto(e.target.checked)}
            />
            Automatically check &amp; download app patches in the background
          </label>

          {st?.last_check_at && (
            <div className="text-xs muted">Last checked: {new Date(st.last_check_at).toLocaleString()}</div>
          )}
          {st?.last_error && <div className="chip err">Last check error: {st.last_error}</div>}

          {avail && (
            <div className="help-callout tip stack" style={{ gap: 8 }}>
              <div className="between">
                <b>Version v{avail.version} available{mb ? ` (${mb} MB patch)` : ''}</b>
                <span className="chip info">{avail.update_kind === 'full_installer_required' ? 'Full Installer' : 'App Patch'}</span>
              </div>
              {avail.release_notes && <div className="text-xs muted" style={{ whiteSpace: 'pre-wrap' }}>{avail.release_notes}</div>}

              {st?.download_state === 'downloading' && (
                <div className="stack" style={{ gap: 4 }}>
                  <div className="text-xs">Downloading patch… {st.progress_percent}%</div>
                  <div className="progress-track"><div className="progress-fill" style={{ width: `${st.progress_percent}%` }} /></div>
                </div>
              )}
              {st?.download_state === 'verifying' && <div className="text-xs">Verifying SHA-256 &amp; extracting safely…</div>}
              {st?.download_state === 'error' && <div className="chip err">{st.download_error}</div>}

              <div className="row">
                {avail.update_kind === 'full_installer_required' ? (
                  <a className="btn btn-primary btn-sm" href={avail.full_release_url} target="_blank" rel="noreferrer">
                    <ExternalLink size={13} /> Open Full Release Page
                  </a>
                ) : st?.download_state === 'staged' ? (
                  <button
                    className="btn btn-primary btn-sm"
                    disabled={!st.is_frozen || !st.app_dir_writable}
                    onClick={async () => {
                      try {
                        await api.applyUpdate();
                        onToast('Applying update — app will restart in ~5 seconds!');
                      } catch (e) {
                        onToast(e instanceof Error ? e.message : 'Apply failed');
                      }
                    }}
                  >
                    <RotateCw size={13} /> Restart &amp; Apply v{avail.version}
                  </button>
                ) : (
                  <button
                    className="btn btn-primary btn-sm"
                    disabled={st?.download_state === 'downloading' || st?.download_state === 'verifying'}
                    onClick={async () => {
                      try {
                        await api.downloadUpdate();
                        await refresh();
                      } catch (e) {
                        onToast(e instanceof Error ? e.message : 'Download failed');
                      }
                    }}
                  >
                    <Download size={13} /> Download Patch
                  </button>
                )}
                <button
                  className="btn btn-sm"
                  onClick={async () => {
                    await api.skipUpdate(avail.version);
                    await refresh();
                    onToast(`Skipped v${avail.version}`);
                  }}
                >
                  Skip This Version
                </button>
              </div>
              {st && !st.is_frozen && (
                <div className="text-xs muted">Dev mode detected: self-overwrite is active only in the installed Windows EXE.</div>
              )}
              {st && st.is_frozen && !st.app_dir_writable && (
                <div className="text-xs muted">Install folder is read-only (Admin install). Run the new installer as Administrator.</div>
              )}
            </div>
          )}

          {st && !avail && !st.last_error && (
            <div className="help-callout ok row text-sm" style={{ gap: 6 }}>
              <CheckCircle2 size={16} /> Running the latest version (v{st.current_version}).
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
