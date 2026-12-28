import { useEffect, useRef, useState } from 'react';
import {
  Database,
  FileSpreadsheet,
  HelpCircle,
  Layers,
  Moon,
  Power,
  RefreshCw,
  Search,
  Sun,
  Monitor,
  Wrench,
} from 'lucide-react';
import { api } from './api/client';
import type { AnalysisResult, HealthData, MasterCategory } from './types';
import { SearchHero } from './components/SearchHero';
import { DecisionView } from './components/DecisionView';
import { CatalogGrid } from './components/CatalogGrid';
import { ItemDetailDrawer } from './components/ItemDetailDrawer';
import { BackfillQueue } from './components/BackfillQueue';
import { TaxonomyPanel } from './components/TaxonomyPanel';
import { SyncPanel } from './components/SyncPanel';
import { ImportExportPanel } from './components/ImportExportPanel';
import { HelpPanel } from './components/HelpPanel';

type NavTab = 'search' | 'catalog' | 'backfill' | 'taxonomy' | 'sync' | 'import' | 'help';

export default function App() {
  const [tab, setTab] = useState<NavTab>('search');
  const [health, setHealth] = useState<HealthData | null>(null);
  const [masters, setMasters] = useState<MasterCategory[]>([]);
  const [theme, setTheme] = useState<'system' | 'light' | 'dark'>('system');
  const [toast, setToast] = useState('');
  const [selectedItemId, setSelectedItemId] = useState<string | null>(null);
  const [catalogFilter, setCatalogFilter] = useState<{ master?: string; group?: string; partNoStatus?: string } | undefined>();

  // Analysis state
  const [analyzing, setAnalyzing] = useState(false);
  const [stage1Done, setStage1Done] = useState(false);
  const [analysis, setAnalysis] = useState<AnalysisResult | null>(null);
  const [stage2Note, setStage2Note] = useState<string | null>(null);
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
    const hb = window.setInterval(() => api.heartbeat(), 3000);
    const hp = window.setInterval(() => refreshHealth(), 15000);
    return () => {
      window.clearInterval(hb);
      window.clearInterval(hp);
    };
  }, []);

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

  async function handleAnalyze(query: string, files: File[], useAi: boolean) {
    abortRef.current?.abort();
    const ctrl = new AbortController();
    abortRef.current = ctrl;
    setAnalyzing(true);
    setStage1Done(false);
    setStage2Note(null);
    setQueryFiles(files);
    try {
      await api.analyzeStream(
        { q: query, useAi, files, signal: ctrl.signal },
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
            } else {
              setAnalysis(s2 as AnalysisResult);
              setStage2Note('AI VLM enriched');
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
            <button key={k} className={`nav-pill ${tab === k ? 'active' : ''}`} onClick={() => setTab(k)}>
              <Icon size={14} /> {label}
              {k === 'backfill' && (stats?.sync_conflicts || 0) > 0 && (
                <span className="chip err" style={{ padding: '0 6px' }}>{stats?.sync_conflicts}</span>
              )}
            </button>
          ))}
        </nav>

        <div className="top-actions">
          <span className={`chip ${vlmState === 'READY' ? 'ok' : vlmState === 'WARMING' ? 'warn' : ''}`} title={health?.vlm?.detail || ''}>
            VLM: {vlmState}
          </span>
          <button className="btn btn-sm" onClick={cycleTheme} title={`Theme: ${theme}`}>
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
        {tab === 'search' && (
          <>
            <SearchHero
              onAnalyze={handleAnalyze}
              analyzing={analyzing}
              stage1Done={stage1Done}
              onCancel={() => { abortRef.current?.abort(); setAnalyzing(false); }}
              onClear={() => { setAnalysis(null); setStage2Note(null); setQueryFiles([]); }}
              onSelectItem={(id) => setSelectedItemId(id)}
              onCopy={(c) => showToast(`Copied ${c}`)}
            />

            {analysis && (
              <DecisionView
                result={analysis}
                stage2Note={stage2Note}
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
                <div className="kpi-label">Official 11-Char</div>
                <div className="kpi-value" style={{ color: 'var(--success)' }}>{(stats?.official_11 ?? 0).toLocaleString()}</div>
                <div className="kpi-sub">Manual v1.0 compliant</div>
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
            onFilterCatalog={(mt, gr) => {
              setCatalogFilter({ master: mt, group: gr });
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
          onUpdated={(m) => { showToast(m); refreshHealth(); }}
          onCopy={(c) => showToast(`Copied ${c}`)}
        />
      )}

      {toast && <div className="toast">{toast}</div>}
    </div>
  );
}
