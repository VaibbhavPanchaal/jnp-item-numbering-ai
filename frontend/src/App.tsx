import { useEffect, useRef, useState } from 'react';
import {
  ClipboardCheck,
  Database,
  Download,
  FileSpreadsheet,
  HelpCircle,
  Layers,
  Moon,
  Power,
  RefreshCw,
  Search,
  Settings as SettingsIcon,
  Sun,
  Monitor,
  Wrench,
} from 'lucide-react';
import { api } from './api/client';
import type { AnalysisResult, CatalogFilterPreset, HealthData, MasterCategory, UpdateStatus } from './types';
import { SearchHero } from './components/SearchHero';
import { DecisionView } from './components/DecisionView';
import { CatalogGrid } from './components/CatalogGrid';
import { ItemDetailDrawer } from './components/ItemDetailDrawer';
import { BackfillQueue } from './components/BackfillQueue';
import { TaxonomyPanel } from './components/TaxonomyPanel';
import { SyncPanel } from './components/SyncPanel';
import { ImportExportPanel } from './components/ImportExportPanel';
import { HelpPanel } from './components/HelpPanel';
import { AddItemModal } from './components/AddItemModal';
import { SettingsModal } from './components/SettingsModal';

type NavTab = 'search' | 'catalog' | 'backfill' | 'taxonomy' | 'sync' | 'import' | 'help';

export default function App() {
  const [tab, setTab] = useState<NavTab>('search');
  const [health, setHealth] = useState<HealthData | null>(null);
  const [masters, setMasters] = useState<MasterCategory[]>([]);
  const [theme, setTheme] = useState<'system' | 'light' | 'dark'>('system');
  const [toast, setToast] = useState('');
  const [selectedItemId, setSelectedItemId] = useState<string | null>(null);
  const [catalogFilter, setCatalogFilter] = useState<CatalogFilterPreset | undefined>();
  const [showAddModal, setShowAddModal] = useState(false);
  const [showSettingsModal, setShowSettingsModal] = useState(false);
  const [updateStatus, setUpdateStatus] = useState<UpdateStatus | null>(null);
  const [erpBannerDismissed, setErpBannerDismissed] = useState(false);

  // Analysis state
  const [analyzing, setAnalyzing] = useState(false);
  const [stage1Done, setStage1Done] = useState(false);
  const [analysis, setAnalysis] = useState<AnalysisResult | null>(null);
  const [stage2Note, setStage2Note] = useState<string | null>(null);
  const [stage2Detail, setStage2Detail] = useState<string | null>(null);
  const [lastQuery, setLastQuery] = useState('');
  const [queryFiles, setQueryFiles] = useState<File[]>([]);
  const abortRef = useRef<AbortController | null>(null);

  function showToast(msg: string) {
    setToast(msg);
    window.setTimeout(() => setToast(''), 3200);
  }

  async function refreshHealth() {
    try {
      const h = await api.health();
      setHealth(h);
      if (h.device?.theme) {
        setTheme(h.device.theme);
        document.documentElement.dataset.theme = h.device.theme;
      }
    } catch {
      /* backend starting */
    }
  }

  useEffect(() => {
    document.documentElement.dataset.theme = theme;
  }, [theme]);

  useEffect(() => {
    refreshHealth();
    api.taxonomy().then((t) => setMasters(t.masters)).catch(() => undefined);
    api.updateStatus().then((u) => {
      setUpdateStatus(u);
      if (u.last_apply_result?.status === 'updated') {
        showToast(`Updated to v${u.last_apply_result.version} — your items & photos were preserved!`);
      } else if (u.last_apply_result?.status === 'rolled_back') {
        showToast(`Update rolled back safely: ${u.last_apply_result.error || 'unknown error'}`);
      }
    }).catch(() => undefined);
    const hb = window.setInterval(() => api.heartbeat(), 3000);
    const hp = window.setInterval(() => refreshHealth(), 15000);
    const up = window.setInterval(() => {
      api.updateStatus().then(setUpdateStatus).catch(() => undefined);
    }, 30000);
    return () => {
      window.clearInterval(hb);
      window.clearInterval(hp);
      window.clearInterval(up);
    };
  }, []);

  function goTab(next: NavTab) {
    setTab(next);
    window.scrollTo({ top: 0 });
  }

  async function cycleTheme() {
    const order: ('system' | 'light' | 'dark')[] = ['system', 'light', 'dark'];
    const next = order[(order.indexOf(theme) + 1) % order.length];
    setTheme(next);
    document.documentElement.dataset.theme = next;
    try {
      await api.updateSettings({ theme: next });
    } catch {
      /* ignore */
    }
  }

  async function handleAnalyze(
    query: string,
    files: File[],
    useAi: boolean,
    scope?: { master_code?: string; group_code?: string; parent_group_erp?: string; item_group_erp?: string }
  ) {
    abortRef.current?.abort();
    const ctrl = new AbortController();
    abortRef.current = ctrl;
    setAnalyzing(true);
    setStage1Done(false);
    setStage2Note(null);
    setStage2Detail(null);
    setLastQuery(query);
    setQueryFiles(files);
    try {
      await api.analyzeStream(
        { q: query, useAi, files, scope, signal: ctrl.signal },
        {
          onStage1: (s1) => {
            setAnalysis(s1);
            setStage1Done(true);
          },
          onStage2: (s2) => {
            if ('skipped' in s2 && s2.skipped) {
              setStage2Note(
                s2.reason === 'FAST_ONLY'
                  ? 'Fast mode (Stage 1 only)'
                  : s2.reason === 'EXACT_MATCH'
                  ? 'Exact match — VLM skipped'
                  : `AI skipped (${s2.reason})`
              );
              setStage2Detail(s2.detail || null);
            } else {
              setAnalysis(s2 as AnalysisResult);
              setStage2Note('AI VLM enriched');
              setStage2Detail(null);
            }
          },
        }
      );
    } catch (e) {
      if (!(e instanceof DOMException && e.name === 'AbortError')) {
        showToast(e instanceof Error ? e.message : 'Analysis failed');
      }
    } finally {
      setAnalyzing(false);
    }
  }

  const stats = health?.stats;
  const vlmState = health?.vlm?.state || 'OFFLINE';

  return (
    <div className="app-shell">
      <header className="topbar">
        <div className="brand">
          <div className="brand-mark">JNP</div>
          <div>
            <div>Item Numbering AI</div>
            <div className="text-xs muted" style={{ fontWeight: 400 }}>
              Manual v1.0 · {health?.device?.operator_name || 'Store Operator'}
            </div>
          </div>
        </div>

        <nav className="nav-pills">
          {[
            { k: 'search' as const, label: 'Search', icon: Search },
            { k: 'catalog' as const, label: 'Catalog', icon: Database },
            { k: 'backfill' as const, label: `Backfill`, icon: Wrench },
            { k: 'taxonomy' as const, label: 'Taxonomy', icon: Layers },
            { k: 'sync' as const, label: 'Sync', icon: RefreshCw },
            { k: 'import' as const, label: 'Import/Export', icon: FileSpreadsheet },
            { k: 'help' as const, label: 'Help', icon: HelpCircle },
          ].map(({ k, label, icon: Icon }) => (
            <button key={k} className={`nav-pill ${tab === k ? 'active' : ''}`} onClick={() => goTab(k)}>
              <Icon size={14} /> {label}
              {k === 'backfill' && (stats?.sync_conflicts || 0) > 0 && (
                <span className="chip err" style={{ padding: '0 6px' }}>{stats?.sync_conflicts}</span>
              )}
              {k === 'import' && (stats?.needs_erp_export || 0) > 0 && (
                <span className={`chip ${(stats?.erp_pending_overdue || 0) > 0 ? 'err' : 'warn'}`} style={{ padding: '0 6px' }}>
                  {stats?.needs_erp_export}
                </span>
              )}
            </button>
          ))}
        </nav>

        <div className="top-actions">
          {(stats?.needs_erp_export || 0) > 0 && (
            <button
              className={`chip ${(stats?.erp_pending_overdue || 0) > 0 ? 'err' : 'warn'}`}
              style={{ cursor: 'pointer', border: 'none' }}
              onClick={() => goTab('import')}
              title="Items waiting to be entered into Nway ERP — click to open Checklist"
            >
              <ClipboardCheck size={12} /> ERP Pending: {stats?.needs_erp_export}
            </button>
          )}
          {updateStatus?.show_notification && updateStatus.available_update && (
            <button
              className="chip info"
              style={{ cursor: 'pointer', border: 'none' }}
              onClick={() => setShowSettingsModal(true)}
            >
              <Download size={12} />{' '}
              {updateStatus.download_state === 'staged'
                ? `Restart to Update v${updateStatus.available_update.version}`
                : `Update v${updateStatus.available_update.version}`}
            </button>
          )}
          <span className={`chip ${vlmState === 'READY' ? 'ok' : vlmState === 'WARMING' ? 'warn' : ''}`} title={health?.vlm?.detail || ''}>
            VLM: {vlmState}
          </span>
          <button className="btn btn-sm" onClick={() => setShowSettingsModal(true)} title="Settings & App Updates" aria-label="Settings and App Updates">
            <SettingsIcon size={14} />
          </button>
          <button className="btn btn-sm" onClick={cycleTheme} title={`Theme: ${theme}`} aria-label="Toggle theme">
            {theme === 'light' ? <Sun size={14} /> : theme === 'dark' ? <Moon size={14} /> : <Monitor size={14} />}
          </button>
          <button
            className="btn btn-sm"
            title="Quit App cleanly"
            onClick={async () => {
              await api.shutdown().catch(() => undefined);
              showToast('Shutting down cleanly… safe to close window.');
            }}
          >
            <Power size={14} />
          </button>
        </div>
      </header>

      <main className="main-container stack">
        {health && (stats?.active ?? 0) === 0 && tab !== 'import' && tab !== 'help' && (
          <section className="glass-card between" style={{ borderColor: 'var(--warning)', background: 'var(--warning-soft)', padding: '12px 18px' }}>
            <div className="text-sm">
              <b>Catalog is empty (0 items loaded).</b> Fresh installs start blank for privacy — import your Nway ERP <code>.xls</code>, <code>.xlsx</code>, or <code>.csv</code> file to enable search, filters & similarity checks.
            </div>
            <button className="btn btn-primary btn-sm" onClick={() => setTab('import')}>
              Go to Import/Export
            </button>
          </section>
        )}

        {!erpBannerDismissed && (stats?.erp_pending_overdue || 0) > 0 && tab !== 'import' && (
          <section className="help-callout warning between">
            <div className="text-sm">
              <b>Nway ERP Reminder:</b> {stats?.erp_pending_overdue} item(s) have been waiting over 24 hours to be added/updated in Nway ERP.
            </div>
            <div className="row">
              <button className="btn btn-primary btn-sm" onClick={() => goTab('import')}>Open ERP Checklist</button>
              <button className="btn btn-sm" onClick={() => setErpBannerDismissed(true)}>Dismiss</button>
            </div>
          </section>
        )}

        {tab === 'search' && (
          <>
            <SearchHero
              health={health}
              masters={masters}
              onRefreshHealth={refreshHealth}
              onGoImport={() => goTab('import')}
              onAddNewItem={() => setShowAddModal(true)}
              onAnalyze={handleAnalyze}
              analyzing={analyzing}
              stage1Done={stage1Done}
              onCancel={() => { abortRef.current?.abort(); setAnalyzing(false); }}
              onClear={() => { setAnalysis(null); setStage2Note(null); setStage2Detail(null); setLastQuery(''); setQueryFiles([]); }}
              onSelectItem={(id) => setSelectedItemId(id)}
              onCopy={(c) => showToast(`Copied ${c}`)}
              onToast={showToast}
            />

            {analysis && (
              <DecisionView
                result={analysis}
                originalQuery={lastQuery}
                stage2Note={stage2Note}
                stage2Detail={stage2Detail}
                masters={masters}
                queryFiles={queryFiles}
                onCopy={(c) => showToast(`Copied ${c}`)}
                onSelectItem={(id) => setSelectedItemId(id)}
                onCreatedOrAssigned={(m) => {
                  showToast(m);
                  refreshHealth();
                  setAnalysis(null);
                }}
              />
            )}

            <div className="bento-grid">
              <button
                className="glass-card kpi-card"
                onClick={() => { setCatalogFilter({}); setTab('catalog'); }}
              >
                <div className="kpi-label">Active Items</div>
                <div className="kpi-value">{(stats?.active ?? 0).toLocaleString()}</div>
                <div className="kpi-sub">{stats?.placeholders ?? 0} placeholder(s) archived</div>
              </button>
              <button
                className="glass-card kpi-card"
                onClick={() => { setCatalogFilter({ partNoStatus: 'OFFICIAL_11' }); setTab('catalog'); }}
              >
                <div className="kpi-label">Official Coded</div>
                <div className="kpi-value" style={{ color: 'var(--success)' }}>
                  {((stats?.official_11 ?? 0) + (stats?.official_eq_12 ?? 0)).toLocaleString()}
                </div>
                <div className="kpi-sub">
                  {stats?.official_11 ?? 0} general (11) · {stats?.official_eq_12 ?? 0} EQ parts (12)
                </div>
              </button>
              <button
                className="glass-card kpi-card"
                onClick={() => setTab('backfill')}
              >
                <div className="kpi-label">Unassigned</div>
                <div className="kpi-value" style={{ color: 'var(--warning)' }}>{(stats?.unassigned ?? 0).toLocaleString()}</div>
                <div className="kpi-sub">Blank ERP part numbers</div>
              </button>
              <button
                className="glass-card kpi-card"
                onClick={() => setTab('backfill')}
              >
                <div className="kpi-label">Cleanup & Export</div>
                <div className="kpi-value" style={{ color: 'var(--accent)' }}>
                  {((stats?.nonmanual_11 ?? 0) + (stats?.swapped ?? 0) + (stats?.sync_conflicts ?? 0)).toLocaleString()}
                </div>
                <div className="kpi-sub">
                  {stats?.nonmanual_11 ?? 0} non-manual · {stats?.swapped ?? 0} swapped · {stats?.needs_erp_export ?? 0} pending export
                </div>
              </button>
            </div>
          </>
        )}

        {tab === 'catalog' && (
          <CatalogGrid
            masters={masters}
            initialFilter={catalogFilter}
            onAddNewItem={() => setShowAddModal(true)}
            onSelectItem={(id) => setSelectedItemId(id)}
            onCopy={(c) => showToast(`Copied ${c}`)}
          />
        )}

        {tab === 'backfill' && (
          <BackfillQueue
            stats={stats || null}
            onSelectItem={(id) => setSelectedItemId(id)}
            onCopy={(c) => showToast(`Copied ${c}`)}
            onChanged={(m) => { showToast(m); refreshHealth(); }}
          />
        )}

        {tab === 'taxonomy' && (
          <TaxonomyPanel
            masters={masters}
            onFilterCatalog={(preset) => {
              setCatalogFilter(preset);
              setTab('catalog');
            }}
            onCopy={(c) => showToast(`Copied ${c}`)}
            onChanged={(m) => { showToast(m); refreshHealth(); }}
          />
        )}

        {tab === 'sync' && <SyncPanel onChanged={(m) => { showToast(m); refreshHealth(); }} />}
        {tab === 'import' && <ImportExportPanel onChanged={(m) => { showToast(m); refreshHealth(); }} />}
        {tab === 'help' && <HelpPanel onNavigateTab={(t) => setTab(t)} />}
      </main>

      {selectedItemId && (
        <ItemDetailDrawer
          itemId={selectedItemId}
          masters={masters}
          onClose={() => setSelectedItemId(null)}
          onOpenChecklist={() => { setSelectedItemId(null); goTab('import'); }}
          onUpdated={(m) => { showToast(m); refreshHealth(); }}
          onCopy={(c) => showToast(`Copied ${c}`)}
        />
      )}

      {showAddModal && (
        <AddItemModal
          masters={masters}
          onClose={() => setShowAddModal(false)}
          onCreated={(it) => {
            showToast(`Created ${it.part_no} — added to Nway ERP Checklist`);
            refreshHealth();
          }}
          onOpenChecklist={() => goTab('import')}
          onSelectExisting={(id) => setSelectedItemId(id)}
          onCopy={(c) => showToast(`Copied ${c}`)}
          onToast={showToast}
        />
      )}

      {showSettingsModal && (
        <SettingsModal
          operatorName={health?.device?.operator_name || 'Store Operator'}
          onClose={() => setShowSettingsModal(false)}
          onUpdateStatusChanged={setUpdateStatus}
          onToast={showToast}
        />
      )}

      {toast && <div className="toast">{toast}</div>}
    </div>
  );
}
