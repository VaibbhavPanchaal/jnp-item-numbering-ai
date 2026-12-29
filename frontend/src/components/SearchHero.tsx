import { useEffect, useRef, useState } from 'react';
import { Camera, ImagePlus, Search, Sparkles, X, Zap } from 'lucide-react';
import { api } from '../api/client';
import type { SearchResult } from '../types';
import { CodeAnatomyBadge } from './CodeAnatomyBadge';

interface Props {
  onAnalyze: (query: string, files: File[], useAi: boolean) => void;
  analyzing: boolean;
  stage1Done: boolean;
  onCancel: () => void;
  onClear: () => void;
  onSelectItem: (id: string) => void;
  onCopy: (code: string) => void;
}

export function SearchHero({
  onAnalyze,
  analyzing,
  stage1Done,
  onCancel,
  onClear,
  onSelectItem,
  onCopy,
}: Props) {
  const [query, setQuery] = useState('');
  const [files, setFiles] = useState<File[]>([]);
  const [previews, setPreviews] = useState<string[]>([]);
  const [useAi, setUseAi] = useState(true);
  const [quickHits, setQuickHits] = useState<SearchResult[]>([]);
  const [showQuick, setShowQuick] = useState(false);
  const [cameraOpen, setCameraOpen] = useState(false);
  const [cameraError, setCameraError] = useState('');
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

  // Debounced live search preview (never re-opens after Analyze is clicked)
  useEffect(() => {
    if (quickTimerRef.current) window.clearTimeout(quickTimerRef.current);
    if (query.trim().length < 2 || analyzing) {
      setQuickHits([]);
      if (analyzing) setShowQuick(false);
      return;
    }
    quickTimerRef.current = window.setTimeout(async () => {
      if (!inputFocusedRef.current) return;
      try {
        const res = await api.searchText(query.trim(), 6);
        setQuickHits(res.results);
        if (inputFocusedRef.current) setShowQuick(true);
      } catch {
        setQuickHits([]);
      }
    }, 220);
    return () => {
      if (quickTimerRef.current) window.clearTimeout(quickTimerRef.current);
    };
  }, [query, analyzing]);

  // Cleanup webcam on unmount
  useEffect(() => () => stopCamera(), []);

  function addFiles(list: FileList | File[]) {
    const valid = Array.from(list).filter((f) =>
      ['image/jpeg', 'image/png', 'image/webp'].includes(f.type)
    );
    setFiles((prev) => [...prev, ...valid].slice(0, 5));
  }

  function handlePaste(e: React.ClipboardEvent) {
    const items = e.clipboardData?.items;
    if (!items) return;
    const pasted: File[] = [];
    for (const it of Array.from(items)) {
      if (it.type.startsWith('image/')) {
        const f = it.getAsFile();
        if (f) pasted.push(f);
      }
    }
    if (pasted.length > 0) addFiles(pasted);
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
    onAnalyze(query.trim(), files, useAi);
  }

  return (
    <section
      className="glass-card stack"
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
            Search by name, 11-char code, ERP ID, OEM no., HSN, or site alias (e.g. <b>SILING</b>, <b>GHAMELA</b>, <b>OPC 53</b>) — or drop/paste/snap up to 5 photos.
          </div>
        </div>
        <div className="row">
          <button
            className={`btn btn-sm ${useAi ? 'btn-primary' : ''}`}
            onClick={() => setUseAi(true)}
            title="Instant search + Qwen3-VL-4B OCR/JSON enrichment"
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
              placeholder="Item name, part no., ERP ID, OEM no., HSN… (or Ctrl+V paste photo)"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === 'Enter') submit();
                if (e.key === 'Escape') setShowQuick(false);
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
                setShowQuick(false);
                onClear();
              }}
            >
              Clear
            </button>
          )}
        </div>

        {showQuick && quickHits.length > 0 && (
          <div
            className="glass-card"
            style={{
              position: 'absolute',
              top: 52,
              left: 0,
              right: 0,
              zIndex: 30,
              padding: 8,
              background: 'var(--bg-solid)',
            }}
          >
            <div className="between" style={{ padding: '4px 8px 6px' }}>
              <span className="text-xs muted">Instant matches ({quickHits.length})</span>
              <button className="btn btn-sm" onClick={() => setShowQuick(false)}>
                <X size={12} />
              </button>
            </div>
            {quickHits.map((h) => (
              <div
                key={h.item.id}
                onClick={() => {
                  setShowQuick(false);
                  onSelectItem(h.item.id);
                }}
                className="between"
                style={{ padding: '8px 10px', borderRadius: 8, cursor: 'pointer' }}
              >
                <div className="row" style={{ gap: 10 }}>
                  {h.item.primary_thumb_url && (
                    <img src={h.item.primary_thumb_url} alt="" width={32} height={32} loading="lazy" decoding="async" style={{ width: 32, height: 32, objectFit: 'cover', borderRadius: 6 }} />
                  )}
                  <div>
                    <div style={{ fontWeight: 600, fontSize: 13 }}>{h.item.standardized_name}</div>
                    <div className="text-xs muted">
                      ERP #{h.item.erp_id || '—'} · {h.item.item_group_erp || '—'} · {Math.round(h.score * 100)}%
                    </div>
                  </div>
                </div>
                {h.item.part_no ? (
                  <CodeAnatomyBadge code={h.item.part_no} compact onCopy={onCopy} />
                ) : (
                  <span className="chip warn">{h.item.part_no_status}</span>
                )}
              </div>
            ))}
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
            ? 'Stage 1 complete. Running Stage 2 (Qwen3-VL-4B OCR & attribute extraction on CPU)… you can cancel anytime.'
            : 'Running Stage 1 (Exact + FTS5 + RapidFuzz + ONNX vector search)…'}
        </div>
      )}
    </section>
  );
}
