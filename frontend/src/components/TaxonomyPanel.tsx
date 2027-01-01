import { useEffect, useState } from 'react';
import { Plus } from 'lucide-react';
import { api } from '../api/client';
import type { CatalogFilterPreset, EqReferenceData, FunctionalConcept, MasterCategory, TaxonomyFacets } from '../types';
import { CodeAnatomyBadge } from './CodeAnatomyBadge';

interface Props {
  masters: MasterCategory[];
  onFilterCatalog: (preset: CatalogFilterPreset) => void;
  onCopy: (code: string) => void;
  onChanged: (msg: string) => void;
}

export function TaxonomyPanel({ masters, onFilterCatalog, onCopy, onChanged }: Props) {
  const [decodeInput, setDecodeInput] = useState('MTCMOP05301');
  const [decoded, setDecoded] = useState<Record<string, unknown> | null>(null);
  const [decodeErr, setDecodeErr] = useState('');
  const [facets, setFacets] = useState<TaxonomyFacets | null>(null);
  const [eqRef, setEqRef] = useState<EqReferenceData | null>(null);
  const [eqSubFilter, setEqSubFilter] = useState('');
  const [eqBusy, setEqBusy] = useState(false);
  const [erpQuery, setErpQuery] = useState('');
  const [concepts, setConcepts] = useState<FunctionalConcept[]>([]);
  const [cCode, setCCode] = useState('');
  const [cLabel, setCLabel] = useState('');
  const [cTerms, setCTerms] = useState('');
  const [cHint, setCHint] = useState('');
  const [cCaution, setCCaution] = useState('');
  const [escalations, setEscalations] = useState<
    { id: string; query_text: string | null; raw_name: string | null; suggested_master: string | null; suggested_group: string | null; reason: string; status: string; updated_at: string }[]
  >([]);
  const [extMap, setExtMap] = useState<{ legacy_prefix: string; suggested_master: string; suggested_group: string; note: string }[]>([]);

  async function loadExtras() {
    const [tax, fac, esc, con, eqr] = await Promise.all([
      api.taxonomy(),
      api.taxonomyFacets({ record_status: 'ACTIVE' }),
      api.listEscalations(),
      api.listConcepts(),
      api.eqReference(),
    ]);
    setExtMap(tax.nonmanual_suggestions);
    setFacets(fac);
    setEscalations(esc);
    setConcepts(con);
    setEqRef(eqr);
  }

  useEffect(() => {
    loadExtras().catch(() => undefined);
  }, []);

  async function runDecode() {
    setDecodeErr('');
    try {
      const res = await api.decodeCode(decodeInput.trim());
      setDecoded(res);
    } catch (e) {
      setDecoded(null);
      setDecodeErr(e instanceof Error ? e.message : 'Invalid code');
    }
  }

  async function saveConcept() {
    if (!cCode.trim() || !cLabel.trim() || !cTerms.trim()) return;
    try {
      await api.upsertConcept({
        concept_code: cCode.trim(),
        label: cLabel.trim(),
        terms: cTerms.split(',').map((t) => t.trim()).filter(Boolean),
        category_hint: cHint.trim(),
        caution_note: cCaution.trim(),
      });
      setCCode(''); setCLabel(''); setCTerms(''); setCHint(''); setCCaution('');
      await loadExtras();
      onChanged('Saved functional similarity group');
    } catch (e) {
      onChanged(e instanceof Error ? e.message : 'Failed to save concept');
    }
  }

  const filteredErpGroups = (facets?.item_groups || []).filter((g) => {
    const q = erpQuery.trim().toLowerCase();
    if (!q) return true;
    return g.name.toLowerCase().includes(q) || g.parent_group.toLowerCase().includes(q) || `${g.suggested_master || ''}-${g.suggested_group || ''}`.toLowerCase().includes(q);
  });

  const facetMasterMap = new Map((facets?.masters || []).map((m) => [m.code, m]));

  return (
    <div className="stack">
      <section className="glass-card stack">
        <div className="between">
          <h2 style={{ margin: 0, fontSize: 18 }}>Part Number Decoder (General 11-Char &amp; Equipment EQ-12)</h2>
          <div className="row" style={{ gap: 6 }}>
            <button className="btn btn-sm" onClick={() => setDecodeInput('MTCMOP05301')}>Sample: General</button>
            <button className="btn btn-sm" onClick={() => setDecodeInput('EQFL-JFK5002')}>Sample: EQ-12</button>
            <button className="btn btn-sm" onClick={() => setDecodeInput('EQTH-J00TH01')}>Sample: TH Tooth</button>
          </div>
        </div>
        <div className="row">
          <input
            className="input mono"
            style={{ maxWidth: 260 }}
            value={decodeInput}
            onChange={(e) => setDecodeInput(e.target.value.toUpperCase())}
            placeholder="e.g. MTCMOP05301 or EQFL-JFK5002"
          />
          <button className="btn btn-primary" onClick={runDecode}>Decode</button>
          {decoded && <CodeAnatomyBadge code={String(decoded.code)} onCopy={onCopy} />}
        </div>
        {decodeErr && <div className="chip err">{decodeErr}</div>}
        {decoded && (
          <div className="row text-xs">
            <span className={`chip ${decoded.is_official_manual ? 'ok' : 'warn'}`}>
              {decoded.is_official_manual
                ? decoded.numbering_scheme === 'EQ_12'
                  ? 'OFFICIAL EQ-12 (EQUIPMENT PARTS)'
                  : 'OFFICIAL MANUAL v1.0'
                : 'NON-MANUAL / LEGACY'}
            </span>
            <span className="chip">Master: {String(decoded.master_code)} ({String(decoded.master_name)})</span>
            <span className="chip">Sub-Category: {String(decoded.group_code)} ({String(decoded.group_name)})</span>
            {decoded.numbering_scheme === 'EQ_12' ? (
              <span className="chip">Name Code (6–10): {String(decoded.spec_code)}</span>
            ) : (
              <>
                <span className="chip">Type: {String(decoded.type_code)}</span>
                <span className="chip">Spec: {String(decoded.spec_code)}</span>
              </>
            )}
            <span className="chip">Run: {String(decoded.run_no)}</span>
            {Boolean(decoded.note) && <span className="chip warn">{String(decoded.note)}</span>}
          </div>
        )}
      </section>

      {eqRef && (
        <section className="glass-card stack">
          <div className="between">
            <div>
              <h2 style={{ margin: 0, fontSize: 18 }}>
                Machine &amp; Equipment Parts Scheme (<span className="mono">EQXX-YYYYY##</span>, 12-Char)
              </h2>
              <div className="text-xs muted">
                16 approved sub-categories · {eqRef.in_catalog_count}/{eqRef.total_reference} reference parts in catalog
                {eqRef.missing_count > 0 ? ` · ${eqRef.missing_count} missing from ERP catalog` : ''}
              </div>
            </div>
            <div className="row">
              <button
                className="btn btn-sm"
                onClick={() => onFilterCatalog({ partNoStatus: 'OFFICIAL_EQ_12' })}
              >
                View All EQ Parts in Catalog
              </button>
              {eqRef.missing_count > 0 && (
                <button
                  className="btn btn-primary btn-sm"
                  disabled={eqBusy}
                  onClick={async () => {
                    setEqBusy(true);
                    try {
                      const res = await api.importMissingEqReference();
                      await loadExtras();
                      onChanged(`Imported ${res.imported_count} missing EQ-12 reference part(s) (Pending Nway ERP)`);
                    } catch (e) {
                      onChanged(e instanceof Error ? e.message : 'Failed to import missing EQ parts');
                    } finally {
                      setEqBusy(false);
                    }
                  }}
                >
                  <Plus size={13} /> {eqBusy ? 'Importing…' : `Import Missing (${eqRef.missing_count}) to ERP Checklist`}
                </button>
              )}
            </div>
          </div>

          <div className="row" style={{ gap: 6 }}>
            <button
              className={`chip ${eqSubFilter === '' ? 'info' : ''}`}
              style={{ cursor: 'pointer', border: 'none' }}
              onClick={() => setEqSubFilter('')}
            >
              All ({eqRef.total_reference})
            </button>
            {eqRef.sub_categories.map((s) => (
              <button
                key={s.sub_code}
                className={`chip ${eqSubFilter === s.sub_code ? 'info' : ''}`}
                style={{ cursor: 'pointer', border: 'none' }}
                title={s.excel_name !== s.name ? `Excel spelling: ${s.excel_name}` : s.name}
                onClick={() => setEqSubFilter(eqSubFilter === s.sub_code ? '' : s.sub_code)}
              >
                {s.sub_code} · {s.name} ({s.item_count}/{s.ref_count})
              </button>
            ))}
          </div>

          <div className="table-wrap" style={{ maxHeight: 320, overflowY: 'auto' }}>
            <table>
              <thead>
                <tr><th>Part Number</th><th>Part Name</th><th>Sub</th><th>Catalog</th><th>Status / Notes</th></tr>
              </thead>
              <tbody>
                {eqRef.reference_items
                  .filter((r) => !eqSubFilter || r.sub_code === eqSubFilter)
                  .map((r) => (
                    <tr key={r.part_no}>
                      <td><CodeAnatomyBadge code={r.part_no} compact onCopy={onCopy} /></td>
                      <td>{r.part_name}</td>
                      <td className="mono">{r.sub_code}</td>
                      <td>
                        {r.in_catalog ? (
                          <span className="chip ok">{r.erp_id ? `ERP #${r.erp_id}` : 'IN CATALOG (PENDING ERP)'}</span>
                        ) : (
                          <span className="chip warn">MISSING</span>
                        )}
                      </td>
                      <td className="text-xs muted">
                        <span className="chip" style={{ marginRight: 6 }}>{r.ref_status}</span>
                        {r.note}
                      </td>
                    </tr>
                  ))}
              </tbody>
            </table>
          </div>
          <div className="text-xs muted">
            Note: <b>TH</b> in positions 3–4 means <b>TOOTH</b> (e.g., <span className="mono">EQTH-J00TH01</span>); <b>TH</b> in positions 6–7 means <b>TATA HITACHI</b> (e.g., <span className="mono">EQFL-THK5001</span>). Optional import leaves ERP ID and Short Name blank and queues items in the Nway ERP Checklist.
          </div>
        </section>
      )}

      <section className="glass-card stack">
        <div className="between">
          <h2 style={{ margin: 0, fontSize: 18 }}>
            Official JNP Taxonomy ({masters.length} Masters × {masters.reduce((s, m) => s + m.groups.length, 0)} Approved Sub-Categories)
          </h2>
          <span className="chip info">Shows Official + ERP-suggested counts</span>
        </div>
        <div className="bento-grid">
          {masters.map((m) => {
            const fm = facetMasterMap.get(m.code);
            return (
              <div key={m.code} className="glass-card stack" style={{ padding: 14, gap: 8 }}>
                <div className="between">
                  <b style={{ fontSize: 14 }}>
                    <span className="mono" style={{ color: m.color_hex }}>{m.code}</span> · {m.name}
                  </b>
                  <span className="chip">{m.groups.length} sub</span>
                </div>
                {m.groups.length === 0 ? (
                  <div className="text-xs muted">Undefined in current Manual v1.0 — items escalate or map to closest approved group.</div>
                ) : (
                  <div className="row" style={{ gap: 5 }}>
                    {m.groups.map((g) => {
                      const fg = fm?.groups.find((x) => x.group_code === g.group_code);
                      const count = fg ? fg.total_count : g.item_count;
                      return (
                        <button
                          key={g.group_code}
                          className="btn btn-sm"
                          style={{ fontSize: 11, padding: '3px 7px' }}
                          onClick={() => onFilterCatalog({ master: m.code, group: g.group_code, taxonomyMode: 'include_suggested' })}
                          title={`${m.name} -> ${g.name} (${fg?.official_count ?? g.item_count} official, ${fg?.suggested_count ?? 0} suggested)`}
                        >
                          <span className="mono">{g.group_code}</span> {g.name} ({count})
                        </button>
                      );
                    })}
                  </div>
                )}
              </div>
            );
          })}
        </div>
      </section>

      {/* ERP Sub-Categories Browser (all 148 real item_group_erp values) */}
      <section className="glass-card stack">
        <div className="between">
          <div>
            <h2 style={{ margin: 0, fontSize: 18 }}>ERP Sub-Categories ({facets?.item_groups.length || 0})</h2>
            <div className="text-xs muted">Every real ERP Item Group imported from your catalog, with its Parent Category & Official Manual v1.0 mapping</div>
          </div>
          <input
            className="input"
            style={{ maxWidth: 260 }}
            placeholder="Search ERP sub-category…"
            value={erpQuery}
            onChange={(e) => setErpQuery(e.target.value)}
          />
        </div>
        <div className="table-wrap" style={{ maxHeight: 340, overflow: 'auto' }}>
          <table>
            <thead>
              <tr><th>ERP Sub-Category</th><th>ERP Parent Category</th><th>Items</th><th>Mapped Official</th><th></th></tr>
            </thead>
            <tbody>
              {filteredErpGroups.map((g) => (
                <tr key={g.name}>
                  <td><b>{g.name}</b></td>
                  <td className="text-xs muted">{g.parent_group}</td>
                  <td className="mono">{g.item_count}</td>
                  <td>
                    {g.suggested_master ? (
                      <span className="chip info mono">{g.suggested_master}-{g.suggested_group}</span>
                    ) : (
                      <span className="text-xs muted">Unmapped</span>
                    )}
                  </td>
                  <td>
                    <button
                      className="btn btn-sm"
                      onClick={() => onFilterCatalog({ itemGroup: g.name })}
                    >
                      View in Catalog
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      {/* Editable Auto Functional Similarity Groups */}
      <section className="glass-card stack">
        <div>
          <h2 style={{ margin: 0, fontSize: 18 }}>Functional Similarity Groups ({concepts.length})</h2>
          <div className="text-xs muted">
            Teaches the app which differently-named items do the SAME job (e.g. <b>TELTONIKA ↔ GPS DEVICE</b>, <b>DUCT TAPE ↔ PLASTIC TAPE</b>).
          </div>
        </div>
        <div className="row">
          <input className="input mono" style={{ flex: '1 1 150px' }} placeholder="CODE (e.g. GPS_TRACKER)" value={cCode} onChange={(e) => setCCode(e.target.value.toUpperCase())} />
          <input className="input" style={{ flex: '2 1 180px' }} placeholder="Label (e.g. Vehicle GPS Tracker)" value={cLabel} onChange={(e) => setCLabel(e.target.value)} />
          <input className="input" style={{ flex: '3 1 240px' }} placeholder="Comma-separated terms (TELTONIKA, GPS DEVICE, VLT)" value={cTerms} onChange={(e) => setCTerms(e.target.value)} />
          <input className="input" style={{ flex: '1 1 120px' }} placeholder="Cat hint (AS-IT)" value={cHint} onChange={(e) => setCHint(e.target.value)} />
          <input className="input" style={{ flex: '2 1 180px' }} placeholder="Caution note (optional)" value={cCaution} onChange={(e) => setCCaution(e.target.value)} />
          <button className="btn btn-primary btn-sm" onClick={saveConcept}><Plus size={13} /> Save Group</button>
        </div>
        <div className="table-wrap" style={{ maxHeight: 320, overflow: 'auto' }}>
          <table>
            <thead>
              <tr><th>Code</th><th>Working Function</th><th>Equivalent Terms</th><th>Hint</th></tr>
            </thead>
            <tbody>
              {concepts.map((c) => (
                <tr key={c.concept_code}>
                  <td className="mono"><b>{c.concept_code}</b></td>
                  <td>
                    <div className="text-sm" style={{ fontWeight: 600 }}>{c.label}</div>
                    {c.caution_note && <div className="text-xs muted">{c.caution_note}</div>}
                  </td>
                  <td className="text-xs">{c.terms.join(', ')}</td>
                  <td className="mono text-xs muted">{c.category_hint || '—'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      <section className="glass-card stack">
        <h2 style={{ margin: 0, fontSize: 18 }}>Non-Manual Prefix Suggestions ({extMap.length})</h2>
        <div className="table-wrap">
          <table>
            <thead>
              <tr><th>Legacy Prefix</th><th>Suggested Manual v1.0</th><th>Reason / Mapping Note</th></tr>
            </thead>
            <tbody>
              {extMap.map((x) => (
                <tr key={x.legacy_prefix}>
                  <td className="mono"><b>{x.legacy_prefix}</b></td>
                  <td><span className="chip ok mono">{x.suggested_master}-{x.suggested_group}</span></td>
                  <td className="text-xs muted">{x.note}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      <section className="glass-card stack">
        <h2 style={{ margin: 0, fontSize: 18 }}>Open Escalation Queue ({escalations.length})</h2>
        {escalations.length === 0 ? (
          <div className="muted text-sm">No open escalations.</div>
        ) : (
          <div className="table-wrap">
            <table>
              <thead>
                <tr><th>Item / Query</th><th>Suggested</th><th>Reason</th><th>Action</th></tr>
              </thead>
              <tbody>
                {escalations.map((e) => (
                  <tr key={e.id}>
                    <td><b>{e.raw_name || e.query_text}</b></td>
                    <td className="mono">{e.suggested_master ? `${e.suggested_master}-${e.suggested_group || ''}` : '—'}</td>
                    <td className="text-xs muted">{e.reason}</td>
                    <td>
                      <button
                        className="btn btn-sm"
                        onClick={async () => {
                          await api.resolveEscalation(e.id, 'DISMISSED');
                          await loadExtras();
                          onChanged('Escalation dismissed');
                        }}
                      >
                        Dismiss
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </div>
  );
}
