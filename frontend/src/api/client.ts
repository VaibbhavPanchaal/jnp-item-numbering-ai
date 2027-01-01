import type {
  AnalysisResult,
  BackupSnapshot,
  CodePreview,
  DeviceConfig,
  EqReferenceData,
  FunctionalConcept,
  HealthData,
  Item,
  MasterCategory,
  RuleSuggestion,
  SearchResult,
  SimilarityMatch,
  TaxonomyFacets,
  UpdateStatus,
} from '../types';

async function request<T>(url: string, init?: RequestInit): Promise<T> {
  const resp = await fetch(url, init);
  if (!resp.ok) {
    let msg = `HTTP ${resp.status}`;
    try {
      const data = await resp.json();
      msg = data.detail || msg;
    } catch {
      /* ignore */
    }
    throw new Error(msg);
  }
  return resp.json() as Promise<T>;
}

export const api = {
  health: () => request<HealthData>('/api/health'),
  restartVlm: () => request<{ restarted: boolean; vlm: HealthData['vlm'] }>('/api/health/restart-vlm', { method: 'POST' }),
  heartbeat: () => fetch('/api/heartbeat', { method: 'POST' }).catch(() => undefined),
  shutdown: () => request<{ status: string }>('/api/system/shutdown', { method: 'POST' }),

  settings: () => request<{ device: DeviceConfig; backups: BackupSnapshot[] }>('/api/settings'),
  updateSettings: (body: Partial<DeviceConfig>) =>
    request<{ device: DeviceConfig }>('/api/settings', {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    }),
  createBackup: () => request<{ created: string; backups: BackupSnapshot[] }>('/api/system/backup', { method: 'POST' }),
  restoreBackup: (filename: string) =>
    request<{ restored_from: string; safety_backup: string; backups: BackupSnapshot[] }>('/api/system/restore', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ filename }),
    }),

  rebuildIndex: () =>
    request<{ fts_indexed: number; text_indexed: number; image_indexed: number }>('/api/system/rebuild-index', {
      method: 'POST',
    }),

  searchText: (
    q: string,
    limit = 10,
    scope?: { master_code?: string; group_code?: string; parent_group_erp?: string; item_group_erp?: string }
  ) => {
    const sp = new URLSearchParams({ q, limit: String(limit) });
    if (scope?.master_code) sp.set('master_code', scope.master_code);
    if (scope?.group_code) sp.set('group_code', scope.group_code);
    if (scope?.parent_group_erp) sp.set('parent_group_erp', scope.parent_group_erp);
    if (scope?.item_group_erp) sp.set('item_group_erp', scope.item_group_erp);
    return request<{ query: string; count: number; results: SearchResult[] }>(`/api/search/text?${sp.toString()}`);
  },

  async analyzeStream(
    params: {
      q: string;
      useAi: boolean;
      files: File[];
      scope?: { master_code?: string; group_code?: string; parent_group_erp?: string; item_group_erp?: string };
      signal?: AbortSignal;
    },
    handlers: {
      onStage1: (res: AnalysisResult) => void;
      onStage2: (res: AnalysisResult | { skipped: true; reason: string; detail?: string }) => void;
    }
  ): Promise<void> {
    const fd = new FormData();
    fd.append('q', params.q);
    fd.append('use_ai', params.useAi ? 'true' : 'false');
    if (params.scope?.master_code) fd.append('master_code', params.scope.master_code);
    if (params.scope?.group_code) fd.append('group_code', params.scope.group_code);
    if (params.scope?.parent_group_erp) fd.append('parent_group_erp', params.scope.parent_group_erp);
    if (params.scope?.item_group_erp) fd.append('item_group_erp', params.scope.item_group_erp);
    params.files.slice(0, 5).forEach((f) => fd.append('files', f, f.name || `photo-${Date.now()}.jpg`));

    const resp = await fetch('/api/agent/analyze', {
      method: 'POST',
      body: fd,
      signal: params.signal,
    });
    if (!resp.ok || !resp.body) {
      let msg = `HTTP ${resp.status}`;
      try {
        const err = await resp.json();
        msg = err.detail || msg;
      } catch {
        /* ignore */
      }
      throw new Error(msg);
    }

    const reader = resp.body.getReader();
    const decoder = new TextDecoder();
    let buffer = '';
    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      const blocks = buffer.split('\n\n');
      buffer = blocks.pop() || '';
      for (const blk of blocks) {
        const lines = blk.split('\n');
        let ev = 'message';
        let dataLine = '';
        for (const ln of lines) {
          if (ln.startsWith('event:')) ev = ln.slice(6).trim();
          else if (ln.startsWith('data:')) dataLine += ln.slice(5).trim();
        }
        if (!dataLine) continue;
        const parsed = JSON.parse(dataLine);
        if (ev === 'stage1') handlers.onStage1(parsed as AnalysisResult);
        else if (ev === 'stage2') handlers.onStage2(parsed);
      }
    }
  },

  listItems: (params: Record<string, string | number | boolean | undefined>) => {
    const sp = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => {
      if (v !== undefined && v !== '') sp.set(k, String(v));
    });
    return request<{
      total: number;
      limit: number;
      offset: number;
      taxonomy_mode?: string;
      suggested_unnumbered_count?: number;
      items: Item[];
    }>(`/api/items?${sp.toString()}`);
  },
  checkSimilarity: (body: { query_text: string; item_group_erp?: string; master_code?: string; exclude_id?: string; limit?: number }) =>
    request<{ concepts: FunctionalConcept[]; matches: SimilarityMatch[] }>('/api/items/check-similarity', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    }),
  addAlias: (itemId: string, alias: string, source = 'LEARNED') =>
    request<{ item: Item; added_alias: string; already_existed: boolean }>(`/api/items/${itemId}/add-alias`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ alias, source }),
    }),
  scanSimilarDuplicates: () =>
    request<{ clusters_created: number; clusters_updated: number }>('/api/duplicates/scan-similar', {
      method: 'POST',
    }),
  dismissPair: (item_id_a: string, item_id_b: string, reason = '') =>
    request<{ pair_key: string; status: string }>('/api/duplicates/dismiss-pair', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ item_id_a, item_id_b, reason }),
    }),
  getItem: (id: string) => request<Item>(`/api/items/${id}`),
  createItem: (body: Record<string, unknown>) =>
    request<Item>('/api/items', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    }),
  updateItem: (id: string, body: Record<string, unknown>) =>
    request<Item>(`/api/items/${id}`, {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    }),
  assignCode: (id: string, body: Record<string, unknown>) =>
    request<Item>(`/api/items/${id}/assign-code`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    }),
  fixSwap: (id: string) => request<Item>(`/api/items/${id}/fix-swap`, { method: 'POST' }),
  mergeItems: (keep_id: string, drop_id: string) =>
    request<Item>('/api/items/merge', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ keep_id, drop_id }),
    }),
  dismissCluster: (clusterId: string) =>
    request<{ id: string; status: string }>(`/api/duplicates/${clusterId}`, { method: 'PATCH' }),
  uploadImage: (itemId: string, file: File) => {
    const fd = new FormData();
    fd.append('file', file);
    return request<Record<string, unknown>>(`/api/items/${itemId}/images`, { method: 'POST', body: fd });
  },
  setPrimaryImage: (itemId: string, imageId: string) =>
    request(`/api/items/${itemId}/images/${imageId}/primary`, { method: 'PATCH' }),
  deleteImage: (itemId: string, imageId: string) =>
    request(`/api/items/${itemId}/images/${imageId}`, { method: 'DELETE' }),

  taxonomy: () =>
    request<{
      masters: MasterCategory[];
      nonmanual_suggestions: { legacy_prefix: string; suggested_master: string; suggested_group: string; note: string }[];
    }>('/api/taxonomy'),
  taxonomyFacets: (params?: { record_status?: string; parent_group_erp?: string }) => {
    const sp = new URLSearchParams();
    if (params?.record_status) sp.set('record_status', params.record_status);
    if (params?.parent_group_erp) sp.set('parent_group_erp', params.parent_group_erp);
    return request<TaxonomyFacets>(`/api/taxonomy/facets?${sp.toString()}`);
  },
  listConcepts: () => request<FunctionalConcept[]>('/api/taxonomy/concepts'),
  upsertConcept: (body: { concept_code: string; label: string; terms: string[]; category_hint: string; caution_note: string }) =>
    request<FunctionalConcept>('/api/taxonomy/concepts', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    }),
  previewCode: (mt: string, gr: string, tp: string, spec: string) =>
    request<CodePreview>(
      `/api/taxonomy/preview-code?mt=${encodeURIComponent(mt)}&gr=${encodeURIComponent(gr)}&tp=${encodeURIComponent(tp)}&spec=${encodeURIComponent(spec || '000')}`
    ),
  eqPreviewCode: (sub: string, nameCode: string) =>
    request<CodePreview>(
      `/api/taxonomy/eq-preview-code?sub=${encodeURIComponent(sub)}&name_code=${encodeURIComponent(nameCode)}`
    ),
  eqReference: () => request<EqReferenceData>('/api/taxonomy/eq-reference'),
  importMissingEqReference: () =>
    request<{ imported_count: number; imported_part_nos: string[] }>('/api/taxonomy/eq-reference/import-missing', {
      method: 'POST',
    }),
  decodeCode: (code: string) =>
    request<Record<string, unknown>>(`/api/taxonomy/decode?code=${encodeURIComponent(code)}`),
  listTypes: (mt?: string, gr?: string) => {
    const sp = new URLSearchParams();
    if (mt) sp.set('mt', mt);
    if (gr) sp.set('gr', gr);
    return request<{ master_code: string; group_code: string; type_code: string; type_name: string; synonyms: string[]; updated_at: string }[]>(
      `/api/taxonomy/types?${sp.toString()}`
    );
  },
  upsertType: (body: { master_code: string; group_code: string; type_code: string; type_name: string; synonyms: string[] }) =>
    request('/api/taxonomy/types', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    }),
  listEscalations: () =>
    request<
      {
        id: string;
        query_text: string | null;
        raw_name: string | null;
        suggested_master: string | null;
        suggested_group: string | null;
        reason: string;
        status: string;
        updated_at: string;
      }[]
    >('/api/escalations?status=OPEN'),
  createEscalation: (body: Record<string, unknown>) =>
    request('/api/escalations', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    }),
  resolveEscalation: (id: string, status: 'RESOLVED' | 'DISMISSED' = 'RESOLVED') =>
    request(`/api/escalations/${id}/resolve`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ status }),
    }),

  backfillSuggestRules: (queue: string, limit = 50, offset = 0, itemIds?: string[]) =>
    request<{ queue: string; count: number; suggestions: RuleSuggestion[] }>(
      `/api/backfill/suggest-rules?queue=${encodeURIComponent(queue)}&limit=${limit}&offset=${offset}`,
      {
        method: 'POST',
        headers: itemIds ? { 'Content-Type': 'application/json' } : undefined,
        body: itemIds ? JSON.stringify(itemIds) : undefined,
      }
    ),
  backfillSuggestAi: (item_ids: string[]) =>
    request<{ suggestions: RuleSuggestion[] }>('/api/backfill/suggest-ai', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ item_ids }),
    }),
  backfillCommit: (items: { item_id: string; master_code: string; group_code: string; type_code: string; spec_code: string }[]) =>
    request<{ committed: { item_id: string; part_no: string }[]; errors: { item_id: string; error: string }[] }>(
      '/api/backfill/commit',
      { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ items }) }
    ),

  syncStatus: () =>
    request<{
      origin_pc_id: string;
      operator_name: string;
      nas_sync_path: string;
      nas_reachable: boolean;
      last_pushed_at: string;
      last_nas_sync_at: string;
      conflicts_count: number;
      history: { batch_filename: string; direction: string; items_count: number; images_count: number; conflicts_count: number; applied_at: string }[];
    }>('/api/sync/status'),
  updateSyncConfig: (body: Partial<DeviceConfig>) =>
    request('/api/sync/config', {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    }),
  runNasSync: () =>
    request<{
      pushed_file: string | null;
      pushed_items: number;
      pushed_images: number;
      pulled_files: number;
      pulled_items: number;
      pulled_images: number;
      conflicts: number;
    }>('/api/sync/run-nas', { method: 'POST' }),
  importSyncZip: (file: File) => {
    const fd = new FormData();
    fd.append('file', file);
    return request<{ pulled_items: number; pulled_images: number; conflicts: number }>('/api/sync/import-zip', {
      method: 'POST',
      body: fd,
    });
  },
  resolveConflict: (itemId: string, body: Record<string, unknown>) =>
    request(`/api/sync/conflicts/${itemId}/resolve`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    }),

  previewImport: (file: File) => {
    const fd = new FormData();
    fd.append('file', file);
    return request<{
      total_rows: number;
      new_rows: number;
      existing_update_rows: number;
      counts: Record<string, number>;
      nonmanual_prefixes: Record<string, number>;
      suspected_dup_clusters: number;
    }>('/api/import/preview', { method: 'POST', body: fd });
  },
  commitImport: (file: File, overwriteCurated: boolean) => {
    const fd = new FormData();
    fd.append('file', file);
    fd.append('overwrite_curated', overwriteCurated ? 'true' : 'false');
    return request<Record<string, number>>('/api/import/commit', { method: 'POST', body: fd });
  },
  updateErpChecklist: (itemId: string, body: { checklist?: Record<string, boolean>; erp_id?: string | null; remind_after?: string | null }) =>
    request<Item>(`/api/items/${itemId}/erp-checklist`, {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    }),
  markErpAdded: (itemId: string, body: { erp_id?: string | null; note?: string | null }) =>
    request<Item>(`/api/items/${itemId}/mark-erp-added`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    }),
  updateStatus: () => request<UpdateStatus>('/api/updates/status'),
  checkUpdate: () => request<UpdateStatus>('/api/updates/check', { method: 'POST' }),
  downloadUpdate: () => request<UpdateStatus>('/api/updates/download', { method: 'POST' }),
  applyUpdate: () => request<{ status: string; version: string }>('/api/updates/apply', { method: 'POST' }),
  skipUpdate: (version: string) =>
    request<UpdateStatus>('/api/updates/skip', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ version }),
    }),
  pendingExportIds: () =>
    request<{ count: number; new_count: number; update_count: number; overdue_count: number; items: Item[] }>(
      '/api/export/pending-ids'
    ),
  markUploaded: (item_ids: string[]) =>
    request<{ marked_at: string; remaining: number }>('/api/export/mark-uploaded', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ item_ids }),
    }),
};
