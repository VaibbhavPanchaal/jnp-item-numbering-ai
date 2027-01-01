import { useEffect, useRef, useState } from 'react';
import { AlertTriangle, CheckCircle2, ImagePlus, PlusCircle, Tag, X } from 'lucide-react';
import { api } from '../api/client';
import type { CodePreview, EqSubCategory, Item, MasterCategory, NumberingScheme, SearchResult, SimilarityMatch, TaxonomyFacets } from '../types';
import { CodeAnatomyBadge } from './CodeAnatomyBadge';

interface Props {
  masters: MasterCategory[];
  onClose: () => void;
  onCreated: (item: Item) => void;
  onOpenChecklist: () => void;
  onSelectExisting: (id: string) => void;
  onCopy: (code: string) => void;
  onToast: (msg: string) => void;
}

export function AddItemModal({
  masters,
  onClose,
  onCreated,
  onOpenChecklist,
  onSelectExisting,
  onCopy,
  onToast,
}: Props) {
  const [name, setName] = useState('');
  const [shortName, setShortName] = useState('');
  const [scheme, setScheme] = useState<NumberingScheme>('GENERAL_11');
  const [mt, setMt] = useState('MT');
  const [gr, setGr] = useState('CM');
  const [tp, setTp] = useState('GN');
  const [spec, setSpec] = useState('000');
  const [eqSub, setEqSub] = useState('FL');
  const [eqNameCode, setEqNameCode] = useState('');
  const [eqSubs, setEqSubs] = useState<EqSubCategory[]>([]);
  const [preview, setPreview] = useState<CodePreview | null>(null);
  const [previewErr, setPreviewErr] = useState('');
  const [typeOptions, setTypeOptions] = useState<{ type_code: string; type_name: string }[]>([]);
  const [facets, setFacets] = useState<TaxonomyFacets | null>(null);

  // Full Nway ERP Fields
  const [parentGroup, setParentGroup] = useState('');
  const [itemGroup, setItemGroup] = useState('');
  const [itemTypeErp, setItemTypeErp] = useState('Component');
  const [primaryUom, setPrimaryUom] = useState('NOS');
  const [altUoms, setAltUoms] = useState('');
  const [hsnCode, setHsnCode] = useState('');
  const [taxName, setTaxName] = useState('');
  const [purchaseAccount, setPurchaseAccount] = useState('');
  const [brand, setBrand] = useState('');
  const [oemPartNo, setOemPartNo] = useState('');
  const [aliases, setAliases] = useState('');
  const [files, setFiles] = useState<File[]>([]);
  const [previews, setPreviews] = useState<string[]>([]);
  const fileRef = useRef<HTMLInputElement>(null);

  // Live duplicate & similarity guard
  const [exactHits, setExactHits] = useState<SearchResult[]>([]);
  const [simHits, setSimHits] = useState<SimilarityMatch[]>([]);
  const [simOverride, setSimOverride] = useState(false);
  const [simOverrideReason, setSimOverrideReason] = useState('');
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState('');
  const [createdItem, setCreatedItem] = useState<Item | null>(null);

  useEffect(() => {
    api.taxonomyFacets({ record_status: 'ACTIVE' }).then(setFacets).catch(() => undefined);
    api.eqReference().then((r) => setEqSubs(r.sub_categories)).catch(() => undefined);
  }, []);

  useEffect(() => {
    const urls = files.map((f) => URL.createObjectURL(f));
    setPreviews(urls);
    return () => urls.forEach((u) => URL.revokeObjectURL(u));
  }, [files]);

  const activeMaster = masters.find((m) => m.code === mt);
  const validGroups = activeMaster?.groups || [];

  useEffect(() => {
    if (validGroups.length > 0 && !validGroups.some((g) => g.group_code === gr)) {
      setGr(validGroups[0].group_code);
    }
  }, [mt, validGroups, gr]);

  useEffect(() => {
    if (!mt || !gr) return;
    api.listTypes(mt, gr).then(setTypeOptions).catch(() => setTypeOptions([]));
  }, [mt, gr]);

  useEffect(() => {
    const t = window.setTimeout(() => {
      if (scheme === 'EQ_12') {
        if (!eqSub || !eqNameCode.trim()) {
          setPreview(null);
          setPreviewErr('');
          return;
        }
        api
          .eqPreviewCode(eqSub, eqNameCode.trim())
          .then((p) => { setPreview(p); setPreviewErr(''); })
          .catch((e) => { setPreview(null); setPreviewErr(e instanceof Error ? e.message : 'Invalid EQ code'); });
      } else {
        if (!mt || !gr || !tp) return;
        api
          .previewCode(mt, gr, tp, spec || '000')
          .then((p) => { setPreview(p); setPreviewErr(''); })
          .catch((e) => { setPreview(null); setPreviewErr(e instanceof Error ? e.message : 'Invalid code'); });
      }
    }, 180);
    return () => window.clearTimeout(t);
  }, [scheme, mt, gr, tp, spec, eqSub, eqNameCode]);

  // Live duplicate + functional similarity check as user types item name
  useEffect(() => {
    const q = name.trim();
    if (q.length < 3) {
      setExactHits([]);
      setSimHits([]);
      return;
    }
    const t = window.setTimeout(() => {
      api.searchText(q, 4).then((r) => setExactHits(r.results.filter((x) => x.score >= 0.85))).catch(() => setExactHits([]));
      api.checkSimilarity({ query_text: q, item_group_erp: itemGroup || undefined, master_code: mt, limit: 4 })
        .then((r) => setSimHits(r.matches))
        .catch(() => setSimHits([]));
    }, 280);
    return () => window.clearTimeout(t);
  }, [name, itemGroup, mt]);

  function addFiles(list: FileList | File[]) {
    const ok = Array.from(list).filter((f) => f.type.startsWith('image/') || /\.(jpe?g|png|webp|jfif)$/i.test(f.name));
    setFiles((prev) => [...prev, ...ok].slice(0, 5));
  }

  const hasGuardWarning = exactHits.length > 0 || simHits.length > 0;

  async function handleSubmit() {
    setErr('');
    if (!name.trim()) {
      setErr('Enter an item name.');
      return;
    }
    if (!preview) {
      setErr(scheme === 'EQ_12' ? 'Select an EQ Sub-Category and enter a 5-char Part Name Code.' : 'Wait for a valid 11-character code preview.');
      return;
    }
    if (hasGuardWarning && (!simOverride || !simOverrideReason.trim())) {
      setErr('Matching/similar item(s) exist. Reuse one (or Save Alias) — or tick "Keep Both" with a short reason.');
      return;
    }
    setBusy(true);
    try {
      const item = await api.createItem({
        name: name.trim(),
        short_name: shortName.trim() || undefined,
        numbering_scheme: scheme,
        master_code: scheme === 'EQ_12' ? 'EQ' : mt,
        group_code: scheme === 'EQ_12' ? eqSub : gr,
        type_code: scheme === 'EQ_12' ? (eqNameCode.trim().slice(0, 2) || 'EQ') : tp,
        spec_code: scheme === 'EQ_12' ? eqNameCode.trim() : (spec || '000'),
        eq_name_code: scheme === 'EQ_12' ? eqNameCode.trim() : undefined,
        parent_group_erp: parentGroup.trim() || undefined,
        item_group_erp: itemGroup.trim() || undefined,
        item_type_erp: itemTypeErp.trim() || undefined,
        primary_uom: primaryUom.trim() || undefined,
        alt_uoms: altUoms.split(',').map((s) => s.trim()).filter(Boolean),
        hsn_code: hsnCode.trim() || undefined,
        tax_name: taxName.trim() || undefined,
        purchase_account: purchaseAccount.trim() || undefined,
        brand: brand.trim() || undefined,
        oem_part_no: oemPartNo.trim() || undefined,
        aliases: aliases.split(',').map((s) => s.trim()).filter(Boolean),
        similarity_override: hasGuardWarning && simOverride,
        similarity_override_reason: hasGuardWarning && simOverride ? simOverrideReason.trim() : undefined,
      });
      for (const f of files.slice(0, 5)) {
        try { await api.uploadImage(item.id, f); } catch { /* ignore */ }
      }
      setCreatedItem(item);
      onCreated(item);
    } catch (e) {
      setErr(e instanceof Error ? e.message : 'Could not create item.');
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="drawer-backdrop modal-backdrop" onClick={onClose}>
      <div className="modal-panel modal-panel-flex" role="dialog" aria-modal="true" aria-label="Add New Item" onClick={(e) => e.stopPropagation()}>
        <div className="modal-header">
          <div className="row" style={{ gap: 8 }}>
            <PlusCircle size={20} color="var(--accent)" />
            <h2 style={{ margin: 0, fontSize: 20 }}>Add New Item</h2>
          </div>
          <button className="btn btn-sm" onClick={onClose} aria-label="Close"><X size={15} /></button>
        </div>

        {createdItem ? (
          <>
            <div className="modal-body stack" style={{ gap: 14 }}>
              <div className="help-callout ok stack" style={{ gap: 8 }}>
                <div className="row" style={{ gap: 8, fontWeight: 700 }}>
                  <CheckCircle2 size={18} /> Item Created & Added to Nway ERP Checklist
                </div>
                <div className="text-sm">{createdItem.standardized_name}</div>
                {createdItem.part_no && <CodeAnatomyBadge code={createdItem.part_no} onCopy={onCopy} />}
                <div className="text-xs muted">
                  A reminder badge (<b>ERP Pending</b>) is now active in the top bar until you enter this item in Nway ERP and save its ERP ID.
                </div>
              </div>
            </div>
            <div className="modal-footer">
              <button className="btn btn-primary" onClick={() => { onClose(); onOpenChecklist(); }}>
                Open Nway ERP Checklist →
              </button>
              <div className="row">
                <button
                  className="btn"
                  onClick={() => {
                    setCreatedItem(null);
                    setName(''); setShortName(''); setHsnCode(''); setOemPartNo(''); setBrand(''); setAliases(''); setFiles([]);
                    setSimOverride(false); setSimOverrideReason('');
                  }}
                >
                  Add Another Item
                </button>
                <button className="btn" onClick={onClose}>Done</button>
              </div>
            </div>
          </>
        ) : (
          <>
            <div className="modal-body stack" style={{ gap: 14 }}>
            {/* Section 1: Name & Live Duplicate / Same-Use Guard */}
            <div className="stack" style={{ gap: 8 }}>
              <label className="text-xs muted" style={{ fontWeight: 600 }}>Item Name (UPPERCASE) *</label>
              <input
                className="input"
                autoFocus
                placeholder="e.g., UPVC ELBOW 2 INCH 90 DEG, TELTONIKA FMC920"
                value={name}
                onChange={(e) => setName(e.target.value.toUpperCase())}
              />
              {hasGuardWarning && (
                <div className="help-callout warning stack" style={{ gap: 8 }}>
                  <div className="row" style={{ gap: 6, fontWeight: 700, fontSize: 13 }}>
                    <AlertTriangle size={15} /> Similar / Matching Item(s) Already Exist
                  </div>
                  {exactHits.slice(0, 2).map((h) => (
                    <div key={h.item.id} className="between text-xs" style={{ padding: '6px 8px', borderRadius: 8, background: 'var(--bg-solid)' }}>
                      <div>
                        <b>{h.item.standardized_name}</b> <span className="chip ok">{Math.round(h.score * 100)}%</span>
                        <div className="muted">ERP #{h.item.erp_id || '—'} · {h.item.part_no || h.item.part_no_status}</div>
                      </div>
                      <button className="btn btn-sm" onClick={() => { onClose(); onSelectExisting(h.item.id); }}>Open Existing</button>
                    </div>
                  ))}
                  {simHits.slice(0, 3).map((m) => (
                    <div key={m.item_id} className="between text-xs" style={{ padding: '6px 8px', borderRadius: 8, background: 'var(--bg-solid)' }}>
                      <div>
                        <b>{m.standardized_name}</b> <span className="chip warn">SAME USE</span>
                        <div className="muted">{m.reason}</div>
                      </div>
                      <div className="row" style={{ gap: 4 }}>
                        <button
                          className="btn btn-sm btn-primary"
                          onClick={async () => {
                            await api.addAlias(m.item_id, name.trim(), 'LEARNED');
                            onToast(`Saved "${name.trim()}" as alias on ${m.standardized_name}`);
                            onClose();
                          }}
                        >
                          <Tag size={11} /> Save Alias
                        </button>
                        <button className="btn btn-sm" onClick={() => { onClose(); onSelectExisting(m.item_id); }}>Open</button>
                      </div>
                    </div>
                  ))}
                  <label className="row text-xs" style={{ cursor: 'pointer' }}>
                    <input type="checkbox" checked={simOverride} onChange={(e) => setSimOverride(e.target.checked)} />
                    Keep Both (genuinely different item / spec)
                  </label>
                  {simOverride && (
                    <input
                      className="input"
                      placeholder="Required reason explaining why this is not a duplicate…"
                      value={simOverrideReason}
                      onChange={(e) => setSimOverrideReason(e.target.value)}
                    />
                  )}
                </div>
              )}
            </div>

            {/* Section 2: Part Number Scheme & Code Builder */}
            <div className="stack" style={{ gap: 8, paddingTop: 6, borderTop: '1px solid var(--border)' }}>
              <div className="between">
                <div className="row" style={{ gap: 6 }}>
                  <button
                    type="button"
                    className={`btn btn-sm ${scheme === 'GENERAL_11' ? 'btn-primary' : ''}`}
                    onClick={() => { setScheme('GENERAL_11'); setPreview(null); setPreviewErr(''); }}
                  >
                    General (11-char)
                  </button>
                  <button
                    type="button"
                    className={`btn btn-sm ${scheme === 'EQ_12' ? 'btn-primary' : ''}`}
                    onClick={() => { setScheme('EQ_12'); setPreview(null); setPreviewErr(''); }}
                  >
                    Equipment Part (EQ-12)
                  </button>
                </div>
                {preview && <CodeAnatomyBadge code={preview.code} compact onCopy={onCopy} />}
              </div>

              {scheme === 'EQ_12' ? (
                <div className="stack" style={{ gap: 6 }}>
                  <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 8 }}>
                    <div>
                      <label className="text-xs muted">EQ Sub-Category (pos 3–4)</label>
                      <select className="select" value={eqSub} onChange={(e) => setEqSub(e.target.value)}>
                        {eqSubs.map((s) => (
                          <option key={s.sub_code} value={s.sub_code}>{s.sub_code} — {s.name}</option>
                        ))}
                      </select>
                    </div>
                    <div>
                      <label className="text-xs muted">Part Name Code (5 chars, zero-padded)</label>
                      <input
                        className="input mono"
                        maxLength={5}
                        placeholder="e.g. JFK50, THEOF, OIL40, JTH→J00TH"
                        value={eqNameCode}
                        onChange={(e) => setEqNameCode(e.target.value.toUpperCase().replace(/[^A-Z0-9]/g, ''))}
                      />
                    </div>
                  </div>
                  <div className="text-xs muted">
                    Brand prefixes: <b>TH</b> Tata Hitachi · <b>J</b> JCB · <b>K</b> Komatsu · <b>T</b> Tata. Short Name stays <b>blank</b> unless you enter one below.
                    {preview?.note && <> · <b>{preview.note}</b></>}
                  </div>
                </div>
              ) : (
                <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr 0.7fr 0.7fr', gap: 8 }}>
                  <div>
                    <label className="text-xs muted">Master (1–2)</label>
                    <select className="select" value={mt} onChange={(e) => setMt(e.target.value)}>
                      {masters.filter((m) => m.has_subcategories).map((m) => (
                        <option key={m.code} value={m.code}>{m.code} — {m.name}</option>
                      ))}
                    </select>
                  </div>
                  <div>
                    <label className="text-xs muted">Sub-Category (3–4)</label>
                    <select className="select" value={gr} onChange={(e) => setGr(e.target.value)}>
                      {validGroups.map((g) => (
                        <option key={g.group_code} value={g.group_code}>{g.group_code} — {g.name}</option>
                      ))}
                    </select>
                  </div>
                  <div>
                    <label className="text-xs muted">Type (5–6)</label>
                    <input className="input mono" list="modal-type-opts" maxLength={2} value={tp} onChange={(e) => setTp(e.target.value.toUpperCase().replace(/[^A-Z0-9]/g, ''))} />
                    <datalist id="modal-type-opts">
                      {typeOptions.map((t) => <option key={t.type_code} value={t.type_code}>{t.type_code} — {t.type_name}</option>)}
                    </datalist>
                  </div>
                  <div>
                    <label className="text-xs muted">Spec (7–9)</label>
                    <input className="input mono" maxLength={3} value={spec} onChange={(e) => setSpec(e.target.value.toUpperCase().replace(/[^A-Z0-9]/g, ''))} />
                  </div>
                </div>
              )}
              {previewErr && <div className="chip err">{previewErr}</div>}
            </div>

            {/* Section 3: Complete Nway ERP Fields */}
            <div className="stack" style={{ gap: 8, paddingTop: 6, borderTop: '1px solid var(--border)' }}>
              <span className="text-xs muted" style={{ fontWeight: 700, textTransform: 'uppercase' }}>Nway ERP Entry Details</span>
              <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr 1fr', gap: 8 }}>
                <div>
                  <label className="text-xs muted">ERP Parent Category</label>
                  <input className="input" list="modal-pg-opts" placeholder="e.g. MATERIAL" value={parentGroup} onChange={(e) => setParentGroup(e.target.value.toUpperCase())} />
                  <datalist id="modal-pg-opts">
                    {(facets?.parent_groups || []).filter((p) => p.value !== '__NONE__').map((p) => <option key={p.value} value={p.value} />)}
                  </datalist>
                </div>
                <div>
                  <label className="text-xs muted">ERP Sub-Category / Group</label>
                  <input className="input" list="modal-ig-opts" placeholder="e.g. CEMENT, HARDWARE" value={itemGroup} onChange={(e) => setItemGroup(e.target.value.toUpperCase())} />
                  <datalist id="modal-ig-opts">
                    {(facets?.item_groups || []).map((g) => <option key={g.name} value={g.name} />)}
                  </datalist>
                </div>
                <div>
                  <label className="text-xs muted">ERP Item Type</label>
                  <input className="input" list="modal-it-opts" value={itemTypeErp} onChange={(e) => setItemTypeErp(e.target.value)} />
                  <datalist id="modal-it-opts">
                    {(facets?.item_types || []).filter((t) => t.value !== '__NONE__').map((t) => <option key={t.value} value={t.label} />)}
                  </datalist>
                </div>
              </div>
              <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr 1fr 1fr', gap: 8 }}>
                <div>
                  <label className="text-xs muted">Primary UOM</label>
                  <input className="input" placeholder="NOS / KGS / MTR" value={primaryUom} onChange={(e) => setPrimaryUom(e.target.value.toUpperCase())} />
                </div>
                <div>
                  <label className="text-xs muted">Alt UOMs (comma)</label>
                  <input className="input" placeholder="BAG, TON" value={altUoms} onChange={(e) => setAltUoms(e.target.value.toUpperCase())} />
                </div>
                <div>
                  <label className="text-xs muted">Short Name</label>
                  <input className="input" placeholder="Optional" value={shortName} onChange={(e) => setShortName(e.target.value.toUpperCase())} />
                </div>
                <div>
                  <label className="text-xs muted">HSN Code</label>
                  <input className="input mono" placeholder="e.g. 25232910" value={hsnCode} onChange={(e) => setHsnCode(e.target.value)} />
                </div>
              </div>
              <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr 1fr 1fr', gap: 8 }}>
                <div>
                  <label className="text-xs muted">Tax Name</label>
                  <input className="input" placeholder="e.g. GST 18%" value={taxName} onChange={(e) => setTaxName(e.target.value)} />
                </div>
                <div>
                  <label className="text-xs muted">Purchase A/c</label>
                  <input className="input" placeholder="e.g. PURCHASE ACCOUNT" value={purchaseAccount} onChange={(e) => setPurchaseAccount(e.target.value.toUpperCase())} />
                </div>
                <div>
                  <label className="text-xs muted">Brand</label>
                  <input className="input" placeholder="Optional" value={brand} onChange={(e) => setBrand(e.target.value.toUpperCase())} />
                </div>
                <div>
                  <label className="text-xs muted">OEM Part No.</label>
                  <input className="input mono" placeholder="Optional" value={oemPartNo} onChange={(e) => setOemPartNo(e.target.value.toUpperCase())} />
                </div>
              </div>
              <div>
                <label className="text-xs muted">Search Aliases (comma-separated, e.g., Hindi/Gujarati or alternate names)</label>
                <input className="input" placeholder="e.g. GPS TRACKER, VEHICLE TRACKER" value={aliases} onChange={(e) => setAliases(e.target.value.toUpperCase())} />
              </div>
              <div className="row">
                <input ref={fileRef} type="file" accept="image/jpeg,image/png,image/webp" multiple hidden onChange={(e) => { if (e.target.files) addFiles(e.target.files); e.target.value = ''; }} />
                <button className="btn btn-sm" onClick={() => fileRef.current?.click()}><ImagePlus size={13} /> Attach Photos ({files.length}/5)</button>
                {previews.map((u, i) => (
                  <img key={u} src={u} alt={`item-${i}`} style={{ width: 34, height: 34, objectFit: 'cover', borderRadius: 6, border: '1px solid var(--border)' }} />
                ))}
              </div>
            </div>

              {err && <div className="chip err">{err}</div>}
            </div>

            <div className="modal-footer">
              <span className="text-xs muted">Saved items automatically appear in the <b>Nway ERP Checklist</b> reminder.</span>
              <div className="row">
                <button className="btn" onClick={onClose}>Cancel</button>
                <button className="btn btn-primary" disabled={busy || !preview || !name.trim()} onClick={handleSubmit}>
                  {busy ? 'Saving…' : `Create Official Item (${preview?.code || '…'})`}
                </button>
              </div>
            </div>
          </>
        )}
      </div>
    </div>
  );
}
