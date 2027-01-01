import { useEffect, useRef, useState } from 'react';
import { Camera, Filter, ImagePlus, Plus, RefreshCw, RotateCw, Search, Sparkles, X, Zap } from 'lucide-react';
import { api } from '../api/client';
import type { HealthData, MasterCategory, SearchResult, TaxonomyFacets } from '../types';
import { CodeAnatomyBadge } from './CodeAnatomyBadge';

interface ScopeFilter {
  master_code?: string;
  group_code?: string;
  parent_group_erp?: string;
  item_group_erp?: string;
}

interface Props {
  health: HealthData | null;
  masters: MasterCategory[];
  onRefreshHealth: () => void;
  onGoImport: () => void;
  onAddNewItem: () => void;
  onAnalyze: (query: string, files: File[], useAi: boolean, scope?: ScopeFilter) => void;
  analyzing: boolean;
  stage1Done: boolean;
  onCancel: () => void;
  onClear: () => void;
  onSelectItem: (id: string) => void;
  onCopy: (code: string) => void;
  onToast: (msg: string) => void;
}

function isSupportedImageFile(f: File): boolean {
  if (['image/jpeg', 'image/png', 'image/webp'].includes(f.type)) return true;
  if (!f.type || f.type === 'application/octet-stream') {
    return /\.(jpe?g|png|webp|jfif)$/i.test(f.name || '');
  }
  return false;
}

export function SearchHero({
  health,
  masters,
  onRefreshHealth,
  onGoImport,
  onAddNewItem,
  onAnalyze,
  analyzing,
  stage1Done,
  onCancel,
  onClear,
  onSelectItem,
  onCopy,
  onToast,
}: Props) {
  const [query, setQuery] = useState('');
  const [files, setFiles] = useState<File[]>([]);
  const [previews, setPreviews] = useState<string[]>([]);
  const [useAi, setUseAi] = useState(true);
  const [quickHits, setQuickHits] = useState<SearchResult[]>([]);
  const [activeHitIdx, setActiveHitIdx] = useState(-1);
  const [quickErr, setQuickErr] = useState('');
  const [showQuick, setShowQuick] = useState(false);
  const [cameraOpen, setCameraOpen] = useState(false);
  const [cameraError, setCameraError] = useState('');
  const [showScope, setShowScope] = useState(false);
  const [facets, setFacets] = useState<TaxonomyFacets | null>(null);
  const [scopePg, setScopePg] = useState('');
  const [scopeIg, setScopeIg] = useState('');
  const [scopeMt, setScopeMt] = useState('');
  const [scopeGr, setScopeGr] = useState('');
  const [rebuilding, setRebuilding] = useState(false);
  const [restartingVlm, setRestartingVlm] = useState(false);

  const fileRef = useRef<HTMLInputElement>(null);
  const videoRef = useRef<HTMLVideoElement>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const quickTimerRef = useRef<number | null>(null);
  const inputFocusedRef = useRef(false);

  useEffect(() => {
    const urls = files.map((f) => URL.createObjectURL(f));
    setPreviews(urls);
    return () => urls.forEach((u) => URL.revokeObjectURL(u));
  }, [files]);

  useEffect(() => {
    if (!showScope) return;
    api
      .taxonomyFacets({ record_status: 'ACTIVE', parent_group_erp: scopePg || undefined })
      .then((f) => setFacets(f))
      .catch(() => undefined);
  }, [showScope, scopePg]);

  function currentScope(): ScopeFilter | undefined {
    const s: ScopeFilter = {};
    if (scopePg) s.parent_group_erp = scopePg;
    if (scopeIg) s.item_group_erp = scopeIg;
    if (scopeMt) s.master_code = scopeMt;
    if (scopeGr) s.group_code = scopeGr;
    return Object.keys(s).length > 0 ? s : undefined;
  }

  // Debounced live search preview
  useEffect(() => {
    if (quickTimerRef.current) window.clearTimeout(quickTimerRef.current);
    if (query.trim().length < 2 || analyzing) {
      setQuickHits([]);
      setQuickErr('');
      if (analyzing) setShowQuick(false);
      return;
    }
    quickTimerRef.current = window.setTimeout(async () => {
      if (!inputFocusedRef.current) return;
      try {
        const res = await api.searchText(query.trim(), 7, currentScope());
        setQuickHits(res.results);
        setActiveHitIdx(-1);
        setQuickErr('');
        if (inputFocusedRef.current) setShowQuick(true);
      } catch (e) {
        setQuickHits([]);
        setActiveHitIdx(-1);
        setQuickErr(e instanceof Error ? e.message : 'Search failed');
      }
    }, 200);
    return () => {
      if (quickTimerRef.current) window.clearTimeout(quickTimerRef.current);
    };
  }, [query, analyzing, scopePg, scopeIg, scopeMt, scopeGr]);

  useEffect(() => () => stopCamera(), []);

  function addFiles(list: FileList | File[]) {
    const all = Array.from(list);
    const valid = all.filter(isSupportedImageFile);
    if (valid.length === 0 && all.length > 0) {
      onToast('Unsupported file type. Attach JPG, PNG, or WebP images.');
      return;
    }
    setFiles((prev) => [...prev, ...valid].slice(0, 5));
  }

  function handlePaste(e: React.ClipboardEvent) {
    const items = e.clipboardData?.items;
    if (!items) return;
    const pasted: File[] = [];
    for (const it of Array.from(items)) {
      if (it.type.startsWith('image/')) {
        const f = it.getAsFile();
        if (f) {
          // Ensure clipboard blobs always have a clean filename
          const named = f.name ? f : new File([f], `paste-${Date.now()}.png`, { type: f.type || 'image/png' });
          pasted.push(named);
        }
      }
    }
    if (pasted.length > 0) {
      addFiles(pasted);
      onToast(`Attached ${pasted.length} pasted photo(s)`);
    }
  }

  async function openCamera() {
    setCameraError('');
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ video: { facingMode: 'environment' } });
      streamRef.current = stream;
      setCameraOpen(true);
      setTimeout(() => {
        if (videoRef.current) videoRef.current.srcObject = stream;
      }, 50);
    } catch {
      setCameraError('No webcam detected or camera permission denied.');
    }
  }

  function stopCamera() {
    streamRef.current?.getTracks().forEach((t) => t.stop());
    streamRef.current = null;
    setCameraOpen(false);
  }

  function snapPhoto() {
    const vid = videoRef.current;
    if (!vid) return;
    const canvas = document.createElement('canvas');
    canvas.width = vid.videoWidth || 640;
    canvas.height = vid.videoHeight || 480;
    const ctx = canvas.getContext('2d');
    if (!ctx) return;
    ctx.drawImage(vid, 0, 0, canvas.width, canvas.height);
    canvas.toBlob(
      (blob) => {
        if (blob) {
          addFiles([new File([blob], `snap-${Date.now()}.jpg`, { type: 'image/jpeg' })]);
        }
        stopCamera();
      },
      'image/jpeg',
      0.88
    );
  }

  function submit() {
    if (!query.trim() && files.length === 0) return;
    if (quickTimerRef.current) window.clearTimeout(quickTimerRef.current);
    inputFocusedRef.current = false;
    setShowQuick(false);
    setQuickHits([]);
    onAnalyze(query.trim(), files, useAi, currentScope());
  }

  async function handleRebuildIndex() {
    setRebuilding(true);
    try {
      const res = await api.rebuildIndex();
      onToast(`Index rebuilt: ${res.fts_indexed} text rows, ${res.text_indexed} AI text vecs, ${res.image_indexed} image vecs`);
      onRefreshHealth();
    } catch (e) {
      onToast(e instanceof Error ? e.message : 'Rebuild failed');
    } finally {
      setRebuilding(false);
    }
  }

  async function handleRestartVlm() {
    setRestartingVlm(true);
    try {
      const res = await api.restartVlm();
      onToast(res.restarted ? 'Restarting VLM… wait 15–30s' : 'VLM assets not found or disabled');
      onRefreshHealth();
    } catch (e) {
      onToast(e instanceof Error ? e.message : 'Restart failed');
    } finally {
      setRestartingVlm(false);
    }
  }

  const activeScopeCount = [scopePg, scopeIg, scopeMt, scopeGr].filter(Boolean).length;
  const scopeGroups = masters.find((m) => m.code === scopeMt)?.groups || [];
  const activeItemsCount = health?.stats?.active ?? 0;
  const onnx = health?.onnx;
  const vlmState = health?.vlm?.state || 'OFFLINE';

  return (
    <section
      className="glass-card stack search-hero-card"
      onPaste={handlePaste}
      onDragOver={(e) => e.preventDefault()}
      onDrop={(e) => {
        e.preventDefault();
        if (e.dataTransfer?.files?.length) addFiles(e.dataTransfer.files);
      }}
    >
      <div className="between">
        <div>
          <h1 style={{ margin: 0, fontSize: 22, letterSpacing: '-0.02em' }}>
            Find or Number an Item
          </h1>
          <div className="text-sm muted" style={{ marginTop: 4 }}>
            Search by name, code, ERP/OEM ID, HSN, category, site alias (<b>SILING</b>, <b>GHAMELA</b>), or same-use items (<b>DUCT TAPE ↔ PLASTIC TAPE</b>, <b>TELTONIKA ↔ GPS DEVICE</b>) — or drop/paste/snap up to 5 photos.
          </div>
        </div>
        <div className="row">
          <button className="btn btn-primary btn-sm" onClick={onAddNewItem} title="Add a new item with full Nway ERP fields">
            <Plus size={13} /> Add New Item
          </button>
          <button
            className={`btn btn-sm ${showScope || activeScopeCount > 0 ? 'btn-primary' : ''}`}
            onClick={() => setShowScope((v) => !v)}
            title="Filter search by Category / Sub-Category"
          >
            <Filter size={13} /> Scope{activeScopeCount > 0 ? ` (${activeScopeCount})` : ''}
          </button>
          <button
            className={`btn btn-sm ${useAi ? 'btn-primary' : ''}`}
            onClick={() => setUseAi(true)}
            title="Instant search + Qwen3-VL-4B OCR/functional enrichment"
          >
            <Sparkles size={13} /> AI + Search
          </button>
          <button
            className={`btn btn-sm ${!useAi ? 'btn-primary' : ''}`}
            onClick={() => setUseAi(false)}
            title="Sub-second search only (skips VLM)"
          >
            <Zap size={13} /> Fast Only
          </button>
        </div>
      </div>

      {/* Live AI & Catalog Readiness Strip */}
      <div className="row text-xs" style={{ gap: 6, flexWrap: 'wrap' }}>
        {activeItemsCount > 0 ? (
          <span className="chip ok">Catalog: {activeItemsCount.toLocaleString()} items</span>
        ) : (
          <button className="chip err" style={{ cursor: 'pointer', border: 'none' }} onClick={onGoImport}>
            Catalog: 0 items — Click to Import ERP
          </button>
        )}
        <span
          className={`chip ${onnx?.text_ready ? 'ok' : ''}`}
          title={onnx?.text_error || `${onnx?.text_vec_count ?? 0} semantic text vectors indexed`}
        >
          Text AI: {onnx?.text_ready ? `ON (${onnx?.text_vec_count ?? 0})` : 'OFF'}
        </span>
        <span
          className={`chip ${onnx?.vision_ready && (onnx?.image_vec_count ?? 0) > 0 ? 'ok' : onnx?.vision_ready ? 'warn' : ''}`}
          title={onnx?.vision_error || `${onnx?.image_vec_count ?? 0} of ${onnx?.images_count ?? 0} photos indexed`}
        >
          Photo AI: {onnx?.vision_ready ? `${onnx?.image_vec_count ?? 0} photos` : 'OFF'}
        </span>
        <span className={`chip ${vlmState === 'READY' ? 'ok' : vlmState === 'WARMING' ? 'warn' : ''}`} title={health?.vlm?.detail || ''}>
          VLM: {vlmState}
        </span>
        {vlmState === 'OFFLINE' && health?.llama_assets_present && (
          <button className="btn btn-sm" style={{ padding: '2px 8px', fontSize: 11 }} disabled={restartingVlm} onClick={handleRestartVlm}>
            <RotateCw size={11} /> Retry VLM
          </button>
        )}
        <button className="btn btn-sm" style={{ padding: '2px 8px', fontSize: 11 }} disabled={rebuilding} onClick={handleRebuildIndex}>
          <RefreshCw size={11} /> {rebuilding ? 'Indexing…' : 'Rebuild AI Index'}
        </button>
      </div>

      {/* Optional Sub-Category Scope Row */}
      {showScope && (
        <div className="search-scope-panel">
          <select className="select" style={{ flex: '1 1 160px' }} value={scopePg} onChange={(e) => { setScopePg(e.target.value); setScopeIg(''); }}>
            <option value="">All ERP Parent Categories</option>
            {(facets?.parent_groups || []).map((p) => (
              <option key={p.value} value={p.value}>{p.label} ({p.item_count})</option>
            ))}
          </select>
          <select className="select" style={{ flex: '1 1 180px' }} value={scopeIg} onChange={(e) => setScopeIg(e.target.value)}>
            <option value="">All ERP Sub-Categories</option>
            {(facets?.item_groups || []).map((g) => (
              <option key={g.name} value={g.name}>{g.name} ({g.item_count})</option>
            ))}
          </select>
          <select className="select" style={{ flex: '1 1 140px' }} value={scopeMt} onChange={(e) => { setScopeMt(e.target.value); setScopeGr(''); }}>
            <option value="">All Official Masters</option>
            {masters.map((m) => <option key={m.code} value={m.code}>{m.code} — {m.name}</option>)}
          </select>
          <select className="select" style={{ flex: '1 1 140px' }} value={scopeGr} onChange={(e) => setScopeGr(e.target.value)} disabled={!scopeMt}>
            <option value="">All Official Groups</option>
            {scopeGroups.map((g) => <option key={g.group_code} value={g.group_code}>{g.group_code} — {g.name}</option>)}
          </select>
          {activeScopeCount > 0 && (
            <button className="btn btn-sm" onClick={() => { setScopePg(''); setScopeIg(''); setScopeMt(''); setScopeGr(''); }}>
              Clear Scope
            </button>
          )}
        </div>
      )}

      <div style={{ position: 'relative' }}>
        <div className="row" style={{ flexWrap: 'nowrap' }}>
          <div style={{ position: 'relative', flex: 1 }}>
            <Search
              size={16}
              style={{ position: 'absolute', left: 12, top: '50%', transform: 'translateY(-50%)', color: 'var(--text-muted)' }}
            />
            <input
              className="input"
              style={{ paddingLeft: 38, fontSize: 15, height: 46 }}
              placeholder="Item name, part no., ERP ID, OEM, category… (or Ctrl+V paste photo)"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === 'ArrowDown' && showQuick && quickHits.length > 0) {
                  e.preventDefault();
                  setActiveHitIdx((i) => (i + 1) % quickHits.length);
                } else if (e.key === 'ArrowUp' && showQuick && quickHits.length > 0) {
                  e.preventDefault();
                  setActiveHitIdx((i) => (i <= 0 ? quickHits.length - 1 : i - 1));
                } else if (e.key === 'Enter') {
                  if (showQuick && activeHitIdx >= 0 && quickHits[activeHitIdx]) {
                    e.preventDefault();
                    setShowQuick(false);
                    onSelectItem(quickHits[activeHitIdx].item.id);
                  } else {
                    submit();
                  }
                } else if (e.key === 'Escape') {
                  setShowQuick(false);
                  setActiveHitIdx(-1);
                }
              }}
              onFocus={() => {
                inputFocusedRef.current = true;
                if (quickHits.length > 0 && !analyzing) setShowQuick(true);
              }}
              onBlur={() => {
                inputFocusedRef.current = false;
                window.setTimeout(() => setShowQuick(false), 180);
              }}
            />
          </div>
          <input
            ref={fileRef}
            type="file"
            accept="image/jpeg,image/png,image/webp"
            multiple
            hidden
            onChange={(e) => {
              if (e.target.files) addFiles(e.target.files);
              e.target.value = '';
            }}
          />
          <button className="btn" style={{ height: 46 }} onClick={() => fileRef.current?.click()} title="Upload photos">
            <ImagePlus size={16} /> Photo
          </button>
          <button className="btn" style={{ height: 46 }} onClick={openCamera} title="Capture from webcam">
            <Camera size={16} />
          </button>
          {analyzing ? (
            <button className="btn btn-danger" style={{ height: 46 }} onClick={onCancel}>
              Cancel
            </button>
          ) : (
            <button
              className="btn btn-primary"
              style={{ height: 46, padding: '0 20px' }}
              disabled={!query.trim() && files.length === 0}
              onClick={submit}
            >
              Analyze
            </button>
          )}
          {(query || files.length > 0) && (
            <button
              className="btn"
              style={{ height: 46 }}
              onClick={() => {
                setQuery('');
                setFiles([]);
                setQuickHits([]);
                setQuickErr('');
                setShowQuick(false);
                onClear();
              }}
            >
              Clear
            </button>
          )}
        </div>

        {quickErr && <div className="chip err" style={{ marginTop: 6 }}>Search error: {quickErr}</div>}

        {showQuick && quickHits.length > 0 && (
          <div className="search-dropdown" role="listbox" aria-label="Instant search matches">
            <div className="search-dropdown-header">
              <span className="text-xs muted" style={{ fontWeight: 600 }}>
                Instant matches ({quickHits.length})
              </span>
              <button
                className="btn btn-sm"
                style={{ padding: '2px 7px' }}
                aria-label="Close suggestions"
                onMouseDown={(e) => { e.preventDefault(); setShowQuick(false); }}
              >
                <X size={12} />
              </button>
            </div>
            <div className="search-dropdown-list">
              {quickHits.map((h, idx) => (
                <div
                  key={h.item.id}
                  role="option"
                  aria-selected={idx === activeHitIdx}
                  onMouseEnter={() => setActiveHitIdx(idx)}
                  onMouseDown={(e) => {
                    e.preventDefault();
                    setShowQuick(false);
                    setActiveHitIdx(-1);
                    onSelectItem(h.item.id);
                  }}
                  className={`search-result-row ${idx === activeHitIdx ? 'active' : ''}`}
                >
                  <div className="row" style={{ gap: 10, minWidth: 0, flex: 1, flexWrap: 'nowrap' }}>
                    {h.item.primary_thumb_url && (
                      <img
                        src={h.item.primary_thumb_url}
                        alt=""
                        width={34}
                        height={34}
                        loading="lazy"
                        decoding="async"
                        style={{ width: 34, height: 34, objectFit: 'cover', borderRadius: 8, flexShrink: 0, border: '1px solid var(--border)' }}
                      />
                    )}
                    <div className="search-result-meta">
                      <div className="search-result-title">{h.item.standardized_name}</div>
                      <div className="search-result-sub">
                        ERP #{h.item.erp_id || '—'} · {h.item.parent_group_erp ? `${h.item.parent_group_erp} › ` : ''}{h.item.item_group_erp || '—'}
                      </div>
                    </div>
                  </div>
                  <div className="search-result-right">
                    <span className={`chip ${h.match_reason === 'FUNCTIONAL' ? 'warn' : h.score >= 0.85 ? 'ok' : ''}`} style={{ fontVariantNumeric: 'tabular-nums' }}>
                      {h.match_reason === 'FUNCTIONAL' ? `SAME USE ${Math.round(h.score * 100)}%` : `${Math.round(h.score * 100)}%`}
                    </span>
                    {h.item.part_no ? (
                      <CodeAnatomyBadge code={h.item.part_no} compact onCopy={onCopy} />
                    ) : (
                      <span className="chip warn">{h.item.part_no_status}</span>
                    )}
                  </div>
                </div>
              ))}
            </div>
            <div className="search-dropdown-footer">
              <span>↑↓ Navigate · Enter to open highlighted or Analyze all</span>
              <span>Esc to close</span>
            </div>
          </div>
        )}
      </div>

      {previews.length > 0 && (
        <div className="row">
          {previews.map((url, idx) => (
            <div key={url} style={{ position: 'relative' }}>
              <img
                src={url}
                alt={`query-${idx}`}
                style={{ width: 64, height: 64, objectFit: 'cover', borderRadius: 10, border: '1px solid var(--border)' }}
              />
              <button
                onClick={() => setFiles((prev) => prev.filter((_, i) => i !== idx))}
                style={{
                  position: 'absolute',
                  top: -6,
                  right: -6,
                  width: 20,
                  height: 20,
                  borderRadius: '50%',
                  border: 'none',
                  background: 'var(--danger)',
                  color: '#fff',
                  cursor: 'pointer',
                  display: 'grid',
                  placeItems: 'center',
                }}
              >
                <X size={11} />
              </button>
            </div>
          ))}
          <span className="text-xs muted">{files.length}/5 photo(s) attached</span>
        </div>
      )}

      {cameraError && <div className="chip warn">{cameraError}</div>}

      {cameraOpen && (
        <div className="stack" style={{ maxWidth: 420 }}>
          <video ref={videoRef} autoPlay playsInline style={{ width: '100%', borderRadius: 12, background: '#000' }} />
          <div className="row">
            <button className="btn btn-primary btn-sm" onClick={snapPhoto}>Capture Photo</button>
            <button className="btn btn-sm" onClick={stopCamera}>Close Camera</button>
          </div>
        </div>
      )}

      {analyzing && (
        <div className="text-xs muted">
          {stage1Done
            ? 'Stage 1 complete. Running Stage 2 (Qwen3-VL-4B OCR & functional purpose analysis on CPU)… you can cancel anytime.'
            : 'Running Stage 1 (Exact + FTS5 + Functional Concepts + RapidFuzz + ONNX vectors)…'}
        </div>
      )}
    </section>
  );
}
