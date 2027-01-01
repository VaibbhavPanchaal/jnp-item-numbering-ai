import { useEffect, useState } from 'react';
import { AlertTriangle, CheckCircle2, HelpCircle, PlusCircle, ShieldAlert, Tag } from 'lucide-react';
import { api } from '../api/client';
import type { AnalysisResult, CodePreview, MasterCategory, SimilarityMatch } from '../types';
import { CodeAnatomyBadge } from './CodeAnatomyBadge';

interface Props {
  result: AnalysisResult;
  originalQuery?: string;
  stage2Note: string | null;
  stage2Detail?: string | null;
  masters: MasterCategory[];
  queryFiles: File[];
  onCopy: (code: string) => void;
  onSelectItem: (id: string) => void;
  onCreatedOrAssigned: (msg: string) => void;
}

const BANNER_META = {
  FOUND: { cls: 'ok', icon: CheckCircle2, label: 'EXISTING ITEM FOUND (DO NOT DUPLICATE)' },
  FOUND_UNNUMBERED: { cls: 'warn', icon: AlertTriangle, label: 'EXISTING ERP ITEM — UNNUMBERED' },
  POSSIBLE_DUPLICATE: { cls: 'warn', icon: AlertTriangle, label: 'POSSIBLE DUPLICATE — COMPARE FIRST' },
  NEW_PROPOSAL: { cls: 'info', icon: PlusCircle, label: 'NEW OFFICIAL PART NUMBER PROPOSAL' },
  ESCALATE: { cls: 'purple', icon: HelpCircle, label: 'NEEDS MANUAL GROUP CONFIRMATION' },
} as const;

export function DecisionView({
  result,
  originalQuery,
  stage2Note,
  stage2Detail,
  masters,
  queryFiles,
  onCopy,
  onSelectItem,
  onCreatedOrAssigned,
}: Props) {
  const meta = BANNER_META[result.outcome];
  const Icon = meta.icon;

  const [name, setName] = useState(result.standardized_name || '');
  const [mt, setMt] = useState(result.code_preview?.master_code || result.suggested_master || 'MT');
  const [gr, setGr] = useState(result.code_preview?.group_code || result.suggested_group || 'CM');
  const [tp, setTp] = useState(result.code_preview?.type_code || 'GN');
  const [spec, setSpec] = useState(result.code_preview?.spec_code || '000');
  const [typeOptions, setTypeOptions] = useState<{ type_code: string; type_name: string }[]>([]);
  const [preview, setPreview] = useState<CodePreview | null>(result.code_preview);
  const [previewErr, setPreviewErr] = useState('');
  const [brandOverride, setBrandOverride] = useState(false);
  const [overrideReason, setOverrideReason] = useState('');
  const [simMatches, setSimMatches] = useState<SimilarityMatch[]>([]);
  const [simOverride, setSimOverride] = useState(false);
  const [simOverrideReason, setSimOverrideReason] = useState('');
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState('');

  useEffect(() => {
    setName(result.standardized_name || '');
    setMt(result.code_preview?.master_code || result.suggested_master || 'MT');
    setGr(result.code_preview?.group_code || result.suggested_group || 'CM');
    setTp(result.code_preview?.type_code || 'GN');
    setSpec(result.code_preview?.spec_code || '000');
    setPreview(result.code_preview);
    setSimOverride(false);
    setSimOverrideReason('');
    setBrandOverride(false);
    setOverrideReason('');
  }, [result]);

  const activeMaster = masters.find((m) => m.code === mt);
  const validGroups = activeMaster?.groups || [];

  // Fetch approved Type Codes for selected Master + Sub-Category
  useEffect(() => {
    if (!mt || !gr) return;
    api.listTypes(mt, gr).then((list) => setTypeOptions(list)).catch(() => setTypeOptions([]));
  }, [mt, gr]);

  useEffect(() => {
    if (!mt || !gr || !tp) return;
    if (validGroups.length > 0 && !validGroups.some((g) => g.group_code === gr)) {
      setGr(validGroups[0].group_code);
      return;
    }
    const timer = window.setTimeout(async () => {
      try {
        const p = await api.previewCode(mt, gr, tp, spec || '000');
        setPreview(p);
        setPreviewErr('');
      } catch (err) {
        setPreview(null);
        setPreviewErr(err instanceof Error ? err.message : 'Invalid code');
      }
    }, 180);
    return () => window.clearTimeout(timer);
  }, [mt, gr, tp, spec, validGroups.length]);

  // Live Auto Functional Similarity check as user types/edits item name
  useEffect(() => {
    const q = name.trim();
    if (q.length < 3) {
      setSimMatches([]);
      return;
    }
    const timer = window.setTimeout(() => {
      api
        .checkSimilarity({ query_text: q, master_code: mt, limit: 5 })
        .then((res) => setSimMatches(res.matches))
        .catch(() => setSimMatches([]));
    }, 280);
    return () => window.clearTimeout(timer);
  }, [name, mt]);

  async function attachQueryFiles(itemId: string) {
    for (const f of queryFiles.slice(0, 5)) {
      try {
        await api.uploadImage(itemId, f);
      } catch {
        /* ignore dup/limit error silently */
      }
    }
  }

  async function handleAssignExisting(itemId: string) {
    setBusy(true);
    setMsg('');
    try {
      const updated = await api.assignCode(itemId, {
        master_code: mt,
        group_code: gr,
        type_code: tp,
        spec_code: spec || '000',
      });
      await attachQueryFiles(itemId);
      onCreatedOrAssigned(`Assigned ${updated.part_no} to ERP #${updated.erp_id || 'item'}`);
    } catch (e) {
      setMsg(e instanceof Error ? e.message : 'Failed to assign code');
    } finally {
      setBusy(false);
    }
  }

  async function handleReuseWithAlias(targetItemId: string, targetName: string) {
    const aliasText = (originalQuery || name || '').trim();
    if (!aliasText) return;
    setBusy(true);
    setMsg('');
    try {
      const res = await api.addAlias(targetItemId, aliasText, 'LEARNED');
      onCreatedOrAssigned(
        res.already_existed
          ? `Reusing ${targetName} (alias "${res.added_alias}" already saved)`
          : `Saved alias "${res.added_alias}" on ${targetName} — future searches will match automatically!`
      );
    } catch (e) {
      setMsg(e instanceof Error ? e.message : 'Could not save alias');
    } finally {
      setBusy(false);
    }
  }

  const hasSimilarityAlert = Boolean(result.similarity_warning || simMatches.length > 0);

  async function handleCreateNew() {
    if (result.brand_warning && brandOverride && !overrideReason.trim()) {
      setMsg('Enter a short reason for Rule 06 brand override.');
      return;
    }
    if (hasSimilarityAlert && (!simOverride || !simOverrideReason.trim())) {
      setMsg('Similar item(s) found by function/use. Reuse an existing item or tick "Keep Both" and enter a short reason.');
      return;
    }
    setBusy(true);
    setMsg('');
    try {
      const extAliases = Array.isArray(result.extracted?.search_aliases)
        ? (result.extracted?.search_aliases as unknown[]).map((x) => String(x || '').trim()).filter(Boolean)
        : [];
      const purpose = String(result.extracted?.functional_purpose || '').trim();
      const created = await api.createItem({
        name: name.trim(),
        master_code: mt,
        group_code: gr,
        type_code: tp,
        spec_code: spec || '000',
        brand: String(result.extracted?.brand || '') || undefined,
        oem_part_no: String(result.extracted?.oem_part_no || '') || undefined,
        ai_caption: String(result.extracted?.visual_caption || '') || undefined,
        attributes: purpose ? { functional_purpose: purpose } : {},
        aliases: extAliases,
        brand_override: brandOverride,
        override_reason: brandOverride ? overrideReason.trim() : undefined,
        similarity_override: hasSimilarityAlert && simOverride,
        similarity_override_reason: hasSimilarityAlert && simOverride ? simOverrideReason.trim() : undefined,
      });
      await attachQueryFiles(created.id);
      onCreatedOrAssigned(`Created ${created.part_no} — ${created.standardized_name}`);
    } catch (e) {
      setMsg(e instanceof Error ? e.message : 'Failed to create item');
    } finally {
      setBusy(false);
    }
  }

  async function handleEscalate() {
    setBusy(true);
    try {
      await api.createEscalation({
        query_text: name,
        raw_name: name,
        suggested_master: mt,
        suggested_group: gr,
        reason: result.escalation_hint || result.reason,
      });
      onCreatedOrAssigned('Sent to Escalation Queue (Taxonomy tab)');
    } catch (e) {
      setMsg(e instanceof Error ? e.message : 'Failed to escalate');
    } finally {
      setBusy(false);
    }
  }

  const topCandidate = result.candidates[0];
  const aliasLabel = (originalQuery || name || '').trim().toUpperCase().slice(0, 32);

  return (
    <section className="glass-card stack">
      <div className="between">
        <div className="row">
          <span className={`chip ${meta.cls}`}>
            <Icon size={13} /> {meta.label}
          </span>
          <span className="chip">Stage {result.stage} · {result.latency_ms} ms</span>
          {stage2Note && <span className="chip info">{stage2Note}</span>}
        </div>
        {result.outcome === 'FOUND' && topCandidate?.item.part_no ? (
          <CodeAnatomyBadge code={topCandidate.item.part_no} onCopy={onCopy} />
        ) : (
          preview && <CodeAnatomyBadge code={preview.code} onCopy={onCopy} />
        )}
      </div>

      <div className="text-sm">{result.reason}</div>

      {/* Show real Stage 2 diagnostic detail when AI/VLM was skipped or errored */}
      {stage2Detail && (
        <div className="glass-card text-xs" style={{ padding: 10, background: 'var(--bg-subtle)', borderColor: 'var(--border)' }}>
          <b>AI / Photo Search Info:</b> {stage2Detail}
        </div>
      )}

      {/* Auto Functional Item Similarity Warning (Different Name, Same Use) */}
      {hasSimilarityAlert && (
        <div
          className="glass-card stack"
          style={{ padding: 12, gap: 8, borderColor: 'var(--warning)', background: 'var(--warning-soft)' }}
        >
          <div className="row" style={{ gap: 8 }}>
            <AlertTriangle size={16} color="var(--warning)" />
            <b className="text-sm">Same Function / Category of Use Detected</b>
          </div>
          {result.similarity_note && <div className="text-xs">{result.similarity_note}</div>}
          {simMatches.length > 0 && (
            <div className="stack" style={{ gap: 6 }}>
              {simMatches.slice(0, 4).map((m) => (
                <div key={m.item_id} className="between" style={{ padding: '6px 10px', borderRadius: 8, background: 'var(--bg-solid)' }}>
                  <div>
                    <div className="row" style={{ gap: 6 }}>
                      <b className="text-xs">{m.standardized_name}</b>
                      <span className="chip warn">{m.match_type === 'FUNCTIONAL' ? 'SAME USE' : 'SEMANTIC'} {Math.round(m.score * 100)}%</span>
                      {m.part_no && <span className="chip mono">{m.part_no}</span>}
                    </div>
                    <div className="text-xs muted">
                      ERP #{m.erp_id || '—'} · {m.parent_group_erp ? `${m.parent_group_erp} › ` : ''}{m.item_group_erp || '—'} · {m.reason}
                    </div>
                    {m.caution_note && <div className="text-xs muted">{m.caution_note}</div>}
                  </div>
                  <div className="row" style={{ gap: 6 }}>
                    <button
                      className="btn btn-sm btn-primary"
                      disabled={busy}
                      onClick={() => handleReuseWithAlias(m.item_id, m.standardized_name)}
                      title={`Keep existing item and save "${aliasLabel}" as a searchable alias`}
                    >
                      <Tag size={12} /> Reuse & Save Alias
                    </button>
                    <button className="btn btn-sm" onClick={() => onSelectItem(m.item_id)}>Open</button>
                  </div>
                </div>
              ))}
            </div>
          )}
          <label className="row text-xs" style={{ cursor: 'pointer' }}>
            <input type="checkbox" checked={simOverride} onChange={(e) => setSimOverride(e.target.checked)} />
            Keep Both (different technical spec or working use)
          </label>
          {simOverride && (
            <input
              className="input"
              placeholder="Required reason (e.g., high-voltage rated vs general packing tape)…"
              value={simOverrideReason}
              onChange={(e) => setSimOverrideReason(e.target.value)}
            />
          )}
        </div>
      )}

      {result.brand_warning && (
        <div
          className="glass-card"
          style={{ padding: 12, borderColor: 'var(--warning)', background: 'var(--warning-soft)' }}
        >
          <div className="row" style={{ gap: 8 }}>
            <ShieldAlert size={16} color="var(--warning)" />
            <b className="text-sm">Rule 06 Warning — Brand / Supplier Difference</b>
          </div>
          <div className="text-xs" style={{ marginTop: 4 }}>
            An item with the same technical spec already exists. Reuse it unless you explicitly need a brand-specific part number.
          </div>
          <label className="row text-xs" style={{ marginTop: 8, cursor: 'pointer' }}>
            <input type="checkbox" checked={brandOverride} onChange={(e) => setBrandOverride(e.target.checked)} />
            Manual override: split by brand
          </label>
          {brandOverride && (
            <input
              className="input"
              style={{ marginTop: 8 }}
              placeholder="Required override reason (e.g., OEM warranty mandates brand X)…"
              value={overrideReason}
              onChange={(e) => setOverrideReason(e.target.value)}
            />
          )}
        </div>
      )}

      {result.extracted && (
        <div className="glass-card" style={{ padding: 12, background: 'var(--bg-subtle)' }}>
          <div className="text-xs muted" style={{ fontWeight: 600, marginBottom: 4 }}>
            Stage 2 AI VLM Extracted Attributes
          </div>
          <div className="row text-xs">
            {Object.entries(result.extracted)
              .filter(([, v]) => v && (Array.isArray(v) ? v.length > 0 : String(v).trim() !== ''))
              .map(([k, v]) => (
                <span key={k} className="chip">
                  <b>{k}:</b> {Array.isArray(v) ? v.join(', ') : String(v)}
                </span>
              ))}
          </div>
        </div>
      )}

      {/* Segment Builder (read-only live preview) */}
      <div style={{ display: 'grid', gridTemplateColumns: '2fr 1fr 1fr 1fr 1fr', gap: 10 }}>
        <div>
          <label className="text-xs muted">Standardized Name (UPPERCASE)</label>
          <input className="input" value={name} onChange={(e) => setName(e.target.value.toUpperCase())} />
        </div>
        <div>
          <label className="text-xs muted">Official Master (1-2)</label>
          <select className="select" value={mt} onChange={(e) => setMt(e.target.value)}>
            {masters
              .filter((m) => m.has_subcategories)
              .map((m) => (
                <option key={m.code} value={m.code}>
                  {m.code} — {m.name}
                </option>
              ))}
          </select>
        </div>
        <div>
          <label className="text-xs muted">Sub-Category / Group (3-4)</label>
          <select className="select" value={gr} onChange={(e) => setGr(e.target.value)}>
            {validGroups.map((g) => (
              <option key={g.group_code} value={g.group_code}>
                {g.group_code} — {g.name}
              </option>
            ))}
          </select>
        </div>
        <div>
          <label className="text-xs muted">Type (5-6)</label>
          <input
            className="input mono"
            list="jnp-type-options"
            maxLength={2}
            value={tp}
            onChange={(e) => setTp(e.target.value.toUpperCase().replace(/[^A-Z0-9]/g, ''))}
          />
          <datalist id="jnp-type-options">
            {typeOptions.map((t) => (
              <option key={t.type_code} value={t.type_code}>{t.type_code} — {t.type_name}</option>
            ))}
          </datalist>
        </div>
        <div>
          <label className="text-xs muted">Spec (7-9)</label>
          <input
            className="input mono"
            maxLength={3}
            value={spec}
            onChange={(e) => setSpec(e.target.value.toUpperCase().replace(/[^A-Z0-9]/g, ''))}
          />
        </div>
      </div>

      {previewErr && <div className="chip err">{previewErr}</div>}
      {preview?.is_new_type && (
        <div className="chip info">New TYPE code "{preview.type_code}" under {mt}-{gr} will be added to registry on save.</div>
      )}
      {msg && <div className="chip err">{msg}</div>}

      <div className="row">
        {result.outcome === 'FOUND_UNNUMBERED' && topCandidate && (
          <button
            className="btn btn-success"
            disabled={busy || !preview}
            onClick={() => handleAssignExisting(topCandidate.item.id)}
          >
            Assign {preview?.code} to ERP #{topCandidate.item.erp_id || 'Item'}
          </button>
        )}
        {(result.outcome === 'NEW_PROPOSAL' ||
          result.outcome === 'ESCALATE' ||
          result.outcome === 'POSSIBLE_DUPLICATE' ||
          (result.outcome === 'FOUND' && brandOverride)) && (
          <button className="btn btn-primary" disabled={busy || !preview || !name.trim()} onClick={handleCreateNew}>
            {brandOverride ? 'Override Brand & Create' : `Create Official Item (${preview?.code || '…'})`}
          </button>
        )}
        {topCandidate && (
          <button className="btn" onClick={() => onSelectItem(topCandidate.item.id)}>
            Open Top Match
          </button>
        )}
        <button className="btn" disabled={busy} onClick={handleEscalate}>
          Send to Escalation Queue
        </button>
      </div>

      {result.candidates.length > 0 && (
        <div className="stack" style={{ gap: 8, marginTop: 6 }}>
          <div className="text-xs muted" style={{ fontWeight: 600 }}>
            Closest Catalog Matches ({result.candidates.length})
          </div>
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Match</th>
                  <th>ERP ID</th>
                  <th>Item Name</th>
                  <th>Category › Sub-Category</th>
                  <th>Code / Status</th>
                  <th></th>
                </tr>
              </thead>
              <tbody>
                {result.candidates.map((c) => (
                  <tr key={c.item.id}>
                    <td>
                      <span className={`chip ${c.match_reason === 'FUNCTIONAL' ? 'warn' : c.score >= 0.85 ? 'ok' : c.score >= 0.55 ? 'warn' : ''}`}>
                        {Math.round(c.score * 100)}% {c.match_reason === 'FUNCTIONAL' ? 'SAME USE' : c.match_reason}
                      </span>
                    </td>
                    <td className="mono">{c.item.erp_id || '—'}</td>
                    <td>
                      <b>{c.item.standardized_name}</b>
                      {c.brand_only_diff && <span className="chip warn" style={{ marginLeft: 6 }}>Brand diff</span>}
                      {c.functional_match && (
                        <div className="text-xs muted">{c.functional_match.label}</div>
                      )}
                    </td>
                    <td className="text-xs muted">
                      {c.item.parent_group_erp ? `${c.item.parent_group_erp} › ` : ''}
                      {c.item.item_group_erp || '—'}
                    </td>
                    <td>
                      {c.item.part_no ? (
                        <CodeAnatomyBadge code={c.item.part_no} compact onCopy={onCopy} />
                      ) : (
                        <span className="chip warn mono">{c.item.legacy_part_no || c.item.oem_part_no || c.item.part_no_status}</span>
                      )}
                    </td>
                    <td>
                      <div className="row" style={{ gap: 4 }}>
                        <button
                          className="btn btn-sm"
                          disabled={busy}
                          onClick={() => handleReuseWithAlias(c.item.id, c.item.standardized_name)}
                          title={`Add "${aliasLabel}" as alias`}
                        >
                          <Tag size={11} /> Alias
                        </button>
                        <button className="btn btn-sm" onClick={() => onSelectItem(c.item.id)}>Open</button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </section>
  );
}
