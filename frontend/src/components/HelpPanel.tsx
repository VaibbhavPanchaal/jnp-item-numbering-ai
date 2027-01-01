import { useMemo, useState } from 'react';
import {
  AlertTriangle,
  ArrowLeft,
  ArrowRight,
  BookOpen,
  CheckCircle2,
  Clock,
  Compass,
  Info,
  Lightbulb,
  Search,
  X,
} from 'lucide-react';
import { APP_TAB_GUIDES, HELP_ARTICLES, type HelpArticle, type HelpNavTarget } from '../data/helpArticles';

interface Props {
  onNavigateTab: (tab: HelpNavTarget) => void;
}

export function HelpPanel({ onNavigateTab }: Props) {
  const [query, setQuery] = useState('');
  const [activeId, setActiveId] = useState<string | null>(null);

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    if (!q) return HELP_ARTICLES;
    return HELP_ARTICLES.filter((a) => {
      const hay = [
        a.title,
        a.summary,
        a.category,
        a.quickAnswer,
        ...a.keywords,
        ...a.sections.flatMap((s) => [
          s.heading,
          ...(s.paragraphs || []),
          ...(s.steps || []),
          ...(s.bullets || []),
          ...(s.table ? s.table.rows.flat() : []),
        ]),
      ]
        .join(' ')
        .toLowerCase();
      return hay.includes(q);
    });
  }, [query]);

  const activeArticle: HelpArticle | null = useMemo(
    () => (activeId ? HELP_ARTICLES.find((a) => a.id === activeId) || null : null),
    [activeId]
  );

  const activeIndex = activeArticle ? HELP_ARTICLES.findIndex((a) => a.id === activeArticle.id) : -1;
  const prevArticle = activeIndex > 0 ? HELP_ARTICLES[activeIndex - 1] : null;
  const nextArticle = activeIndex >= 0 && activeIndex < HELP_ARTICLES.length - 1 ? HELP_ARTICLES[activeIndex + 1] : null;

  return (
    <div className="stack">
      {/* Microsoft Support-style Search Hero */}
      <section className="glass-card stack" style={{ padding: 24 }}>
        <div className="between">
          <div>
            <div className="row" style={{ gap: 8 }}>
              <BookOpen size={20} color="var(--accent)" />
              <h1 style={{ margin: 0, fontSize: 22, letterSpacing: '-0.02em' }}>Help Center</h1>
              <span className="chip ok">Offline Ready</span>
            </div>
            <div className="text-sm muted" style={{ marginTop: 4 }}>
              See what every tab does, learn Categories &amp; Sub-Categories, Auto Similarity, AI/Photo search, Backfill, and Sync.
            </div>
          </div>
          {activeArticle && (
            <button className="btn btn-sm" onClick={() => setActiveId(null)}>
              <ArrowLeft size={13} /> All Help Topics
            </button>
          )}
        </div>

        <div className="row" style={{ flexWrap: 'nowrap' }}>
          <div style={{ position: 'relative', flex: 1 }}>
            <Search
              size={16}
              style={{ position: 'absolute', left: 12, top: '50%', transform: 'translateY(-50%)', color: 'var(--text-muted)' }}
            />
            <input
              className="input"
              style={{ paddingLeft: 38, height: 44 }}
              placeholder="Search help articles (e.g., subcategory, duct tape, teltonika, filter, photo, AI index, NAS sync)…"
              value={query}
              onChange={(e) => {
                setQuery(e.target.value);
                if (activeId) setActiveId(null);
              }}
            />
          </div>
          {query && (
            <button className="btn" style={{ height: 44 }} onClick={() => setQuery('')}>
              <X size={15} /> Clear
            </button>
          )}
        </div>
      </section>

      {!activeArticle ? (
        <div className="stack" style={{ gap: 20 }}>
          {/* Visual Tab-by-Tab App Tour */}
          {!query.trim() && (
            <section className="stack" style={{ gap: 10 }}>
              <div className="row" style={{ gap: 6 }}>
                <Compass size={15} color="var(--accent)" />
                <div className="text-xs muted" style={{ fontWeight: 700, textTransform: 'uppercase', letterSpacing: '0.04em' }}>
                  App Tabs Guide — What Each Tab Is Used For ({APP_TAB_GUIDES.length} Tabs)
                </div>
              </div>
              <div className="help-grid">
                {APP_TAB_GUIDES.map((t) => (
                  <div key={t.tabKey} className="glass-card stack" style={{ padding: 16, gap: 8 }}>
                    <div className="between">
                      <span className="chip info" style={{ fontWeight: 700 }}>{t.label}</span>
                      <span className="text-xs muted">{t.whenToUse}</span>
                    </div>
                    <div className="text-sm" style={{ fontWeight: 600, lineHeight: 1.4 }}>{t.usedFor}</div>
                    <div className="text-xs muted" style={{ lineHeight: 1.45 }}>
                      <b>Key tools:</b> {t.keyControls}
                    </div>
                    <div className="row" style={{ gap: 6, marginTop: 4 }}>
                      {t.navigable && t.tabKey !== 'help' && (
                        <button className="btn btn-primary btn-sm" onClick={() => onNavigateTab(t.tabKey as HelpNavTarget)}>
                          Open {t.label} <ArrowRight size={12} />
                        </button>
                      )}
                      {t.articleId && (
                        <button className="btn btn-sm" onClick={() => setActiveId(t.articleId!)}>
                          How to use →
                        </button>
                      )}
                    </div>
                  </div>
                ))}
              </div>
            </section>
          )}

          {/* Help Center Detailed Articles */}
          <section className="stack">
            <div className="text-xs muted" style={{ fontWeight: 600, textTransform: 'uppercase', letterSpacing: '0.04em' }}>
              {query.trim() ? `Matching Articles (${filtered.length})` : `Browse All Guides (${HELP_ARTICLES.length})`}
            </div>
            <div className="help-grid">
              {filtered.map((art) => (
                <button
                  key={art.id}
                  className="glass-card kpi-card stack"
                  style={{ padding: 18, gap: 8 }}
                  onClick={() => setActiveId(art.id)}
                >
                  <div className="between" style={{ width: '100%' }}>
                    <span className="chip info">{art.category}</span>
                    <span className="text-xs muted row" style={{ gap: 4 }}>
                      <Clock size={11} /> {art.readTime}
                    </span>
                  </div>
                  <div style={{ fontSize: 16, fontWeight: 700, letterSpacing: '-0.01em' }}>{art.title}</div>
                  <div className="text-sm muted" style={{ fontWeight: 400, lineHeight: 1.45 }}>{art.summary}</div>
                  <div className="text-xs" style={{ color: 'var(--accent)', fontWeight: 600, marginTop: 4 }}>
                    Read article →
                  </div>
                </button>
              ))}
            </div>
            {filtered.length === 0 && (
              <div className="glass-card muted text-sm">No help articles match "{query}". Try simpler keywords like "subcategory", "similarity", "photo", or "sync".</div>
            )}
          </section>
        </div>
      ) : (
        /* Microsoft Learn-style Article Reader with Left Sidebar */
        <div className="help-layout">
          <aside className="glass-card help-sidebar stack" style={{ padding: 14, gap: 6 }}>
            <div className="text-xs muted" style={{ fontWeight: 700, textTransform: 'uppercase', padding: '2px 8px' }}>
              Documentation
            </div>
            {HELP_ARTICLES.map((art) => (
              <button
                key={art.id}
                className={`help-nav-item ${art.id === activeArticle.id ? 'active' : ''}`}
                onClick={() => setActiveId(art.id)}
              >
                <div className="text-xs muted" style={{ fontWeight: 500 }}>{art.category}</div>
                <div style={{ fontSize: 13, fontWeight: art.id === activeArticle.id ? 700 : 500 }}>{art.title}</div>
              </button>
            ))}
          </aside>

          <article className="glass-card stack" style={{ padding: 26, gap: 18 }}>
            {/* Breadcrumb + metadata */}
            <div className="stack" style={{ gap: 8 }}>
              <div className="text-xs muted row" style={{ gap: 6 }}>
                <button className="help-link-btn" onClick={() => setActiveId(null)}>Help Center</button>
                <span>/</span>
                <span>{activeArticle.category}</span>
                <span>/</span>
                <span>{activeArticle.title}</span>
              </div>
              <div className="between">
                <h2 style={{ margin: 0, fontSize: 24, letterSpacing: '-0.02em' }}>{activeArticle.title}</h2>
                {activeArticle.targetTab && (
                  <button className="btn btn-primary btn-sm" onClick={() => onNavigateTab(activeArticle.targetTab!)}>
                    {activeArticle.targetLabel || 'Open Tab'} <ArrowRight size={13} />
                  </button>
                )}
              </div>
              <div className="row text-xs muted">
                <span className="chip">{activeArticle.appliesTo}</span>
                <span className="chip"><Clock size={11} /> {activeArticle.readTime} read</span>
              </div>
            </div>

            {/* Quick Answer Callout */}
            <div className="help-callout ok">
              <div className="row" style={{ gap: 6, fontWeight: 700, fontSize: 13 }}>
                <CheckCircle2 size={15} /> Quick answer
              </div>
              <div className="text-sm" style={{ marginTop: 4, lineHeight: 1.55 }}>{activeArticle.quickAnswer}</div>
            </div>

            {/* Article Sections */}
            {activeArticle.sections.map((sec) => (
              <section key={sec.heading} className="stack" style={{ gap: 10 }}>
                <h3 style={{ margin: 0, fontSize: 17, borderBottom: '1px solid var(--border)', paddingBottom: 6 }}>
                  {sec.heading}
                </h3>
                {sec.paragraphs?.map((p, i) => (
                  <p key={i} className="text-sm" style={{ margin: 0, lineHeight: 1.6 }}>{p}</p>
                ))}
                {sec.steps && (
                  <ol className="help-steps">
                    {sec.steps.map((s, i) => (
                      <li key={i} className="text-sm">{s}</li>
                    ))}
                  </ol>
                )}
                {sec.bullets && (
                  <ul className="help-bullets">
                    {sec.bullets.map((b, i) => (
                      <li key={i} className="text-sm">{b}</li>
                    ))}
                  </ul>
                )}
                {sec.table && (
                  <div className="table-wrap">
                    <table>
                      <thead>
                        <tr>
                          {sec.table.headers.map((h) => <th key={h}>{h}</th>)}
                        </tr>
                      </thead>
                      <tbody>
                        {sec.table.rows.map((row, ri) => (
                          <tr key={ri}>
                            {row.map((cell, ci) => (
                              <td key={ci} className={ci === 0 ? 'mono' : ''} style={ci === 0 ? { fontWeight: 600 } : undefined}>
                                {cell}
                              </td>
                            ))}
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
                {sec.callout && (
                  <div className={`help-callout ${sec.callout.kind}`}>
                    <div className="row" style={{ gap: 6, fontWeight: 700, fontSize: 13 }}>
                      {sec.callout.kind === 'tip' ? (
                        <Lightbulb size={15} />
                      ) : sec.callout.kind === 'warning' ? (
                        <AlertTriangle size={15} />
                      ) : (
                        <Info size={15} />
                      )}
                      {sec.callout.title}
                    </div>
                    <div className="text-sm" style={{ marginTop: 4, lineHeight: 1.5 }}>{sec.callout.body}</div>
                  </div>
                )}
              </section>
            ))}

            {/* Related Articles */}
            {activeArticle.relatedIds.length > 0 && (
              <section className="stack" style={{ gap: 8, borderTop: '1px solid var(--border)', paddingTop: 14 }}>
                <div className="text-xs muted" style={{ fontWeight: 700, textTransform: 'uppercase' }}>Related Articles</div>
                <div className="row">
                  {activeArticle.relatedIds.map((rid) => {
                    const rel = HELP_ARTICLES.find((a) => a.id === rid);
                    if (!rel) return null;
                    return (
                      <button key={rid} className="btn btn-sm" onClick={() => setActiveId(rid)}>
                        {rel.title}
                      </button>
                    );
                  })}
                </div>
              </section>
            )}

            {/* Prev / Next Navigation */}
            <div className="between" style={{ borderTop: '1px solid var(--border)', paddingTop: 14 }}>
              <div>
                {prevArticle && (
                  <button className="btn btn-sm" onClick={() => setActiveId(prevArticle.id)}>
                    <ArrowLeft size={13} /> {prevArticle.title}
                  </button>
                )}
              </div>
              <div>
                {nextArticle && (
                  <button className="btn btn-sm" onClick={() => setActiveId(nextArticle.id)}>
                    {nextArticle.title} <ArrowRight size={13} />
                  </button>
                )}
              </div>
            </div>
          </article>
        </div>
      )}
    </div>
  );
}
