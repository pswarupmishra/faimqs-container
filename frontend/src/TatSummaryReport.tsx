import PopupBrand from './PopupBrand';
import FilterableTable from './FilterableTable';
import React, { useEffect, useState } from 'react';
import './tat-report.css';
import './tat-summary.css';

type Obj = Record<string, any>;
type Process = { name: string; rules: string[] };

const number = (value: number | null | undefined) =>
  value == null ? '—' : value.toLocaleString('en-IN', { maximumFractionDigits: 2 });

function GearIcon() {
  return (
    <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor"
      strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d="m9.5 3-.6 2.2-2 .9-2-.6-2.4 4.1 1.5 1.6v2.3L2.5 15l2.4 4.1 2-.6 2 .9.6 2.1h5l.6-2.1 2-.9 2 .6 2.4-4.1-1.5-1.5v-2.3l1.5-1.6L19.1 5l-2 .6-2-.9-.6-2.2z" />
      <circle cx="12" cy="12" r="3" />
    </svg>
  );
}

export default function TatSummaryReport({ api, fetcher, materials, suppliers, openReceipt, scopeQuery }:
  { scopeQuery: string; userId: string; api: string;
    fetcher: (input: RequestInfo | URL, init?: RequestInit) => Promise<Response>;
    materials: Obj[]; suppliers: Obj[]; openReceipt: (id: string) => void }) {
  const [filters, setFilters] = useState({ person: '', resampling: 'all', supplier_id: '', material_id: '', date_from: '', date_to: '' });
  const [unit, setUnit] = useState('hours');
  const [mode, setMode] = useState<'total' | 'avg'>('total');
  const [data, setData] = useState<Obj | null>(null);
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(true);
  const [refresh, setRefresh] = useState(0);
  const [gearOpen, setGearOpen] = useState(false);
  const [mapping, setMapping] = useState<Obj | null>(null);
  const [draft, setDraft] = useState<Process[]>([]);
  const [mappingError, setMappingError] = useState('');
  const [saving, setSaving] = useState(false);
  const [logOpen, setLogOpen] = useState(false);
  const [logData, setLogData] = useState<Obj | null>(null);
  const [logError, setLogError] = useState('');

  useEffect(() => {
    let active = true;
    setLoading(true); setError(''); setData(null);
    const params = new URLSearchParams(Object.entries(filters).filter(([, v]) => v));
    new URLSearchParams(scopeQuery).forEach((v, k) => params.set(k, v));
    fetcher(api + '/reports/tat-summary?' + params)
      .then(async response => {
        const body = await response.json();
        if (!response.ok) throw new Error(body.detail || 'Unable to load TAT summary');
        return body;
      })
      .then(body => { if (active) setData(body); })
      .catch(e => { if (active) setError(e.message); })
      .finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, [api, fetcher, filters, refresh, scopeQuery]);

  const openGear = () => {
    setGearOpen(true); setMappingError('');
    fetcher(api + '/reports/tat-summary/process-mapping')
      .then(async response => {
        const body = await response.json();
        if (!response.ok) throw new Error(body.detail || 'Unable to load process mapping');
        return body;
      })
      .then(body => { setMapping(body); setDraft(JSON.parse(JSON.stringify(body.processes))); })
      .catch(e => setMappingError(e.message));
  };

  const value = (hours: number | null | undefined) =>
    number(hours == null ? null : hours / (unit === 'days' ? 24 : 1));
  const duration = (hours: number | null | undefined) => `${value(hours)} ${unit === 'days' ? 'd' : 'h'}`;
  const cellHours = (row: Obj, hours: number) => mode === 'avg' ? hours / Math.max(1, row.sample_count || 1) : hours;
  const update = (key: string, v: string) => setFilters(previous => ({ ...previous, [key]: v }));
  const processes: Process[] = data?.processes || [];
  const excluded: number = Object.values(data?.excluded || {}).reduce<number>((sum, v) => sum + Number(v), 0);

  const exportRows = () => {
    if (!data) return;
    const keys = ['material_identity', 'initial_receipt', 'latest_receipt', 'sample_id', 'sample_count', 'supplier', 'material',
      ...processes.map(p => p.name), 'total_hours', 'disposition', 'start', 'finish'];
    const cell = (v: any) => '"' + String(v ?? '').replace(/"/g, '""') + '"';
    const csv = [keys.map(cell).join(','),
      ...data.rows.map((row: Obj) => keys.map(key =>
        cell(processes.some(p => p.name === key) ? cellHours(row, row.process_hours[key]) : key === 'total_hours' ? cellHours(row, row.total_hours) : row[key])).join(','))].join('\r\n');
    const url = URL.createObjectURL(new Blob(['\ufeff' + csv], { type: 'text/csv;charset=utf-8' }));
    const a = document.createElement('a');
    a.href = url; a.download = `tat-summary-by-process-${mode}.csv`; a.click();
    URL.revokeObjectURL(url);
  };

  const moveRule = (rule: string, target: number) =>
    setDraft(previous => previous.map((process, index) => ({
      ...process,
      rules: index === target
        ? [...process.rules.filter(r => r !== rule), rule]
        : process.rules.filter(r => r !== rule),
    })));
  const renameProcess = (index: number, name: string) =>
    setDraft(previous => previous.map((process, i) => i === index ? { ...process, name } : process));
  const addProcess = () =>
    setDraft(previous => [...previous, { name: `Process ${previous.length + 1}`, rules: [] }]);
  const removeProcess = (index: number) =>
    setDraft(previous => {
      const removed = previous[index];
      const rest = previous.filter((_, i) => i !== index);
      if (!rest.length) return previous;
      rest[0] = { ...rest[0], rules: [...rest[0].rules, ...removed.rules] };
      return rest;
    });

  const saveMapping = () => {
    setSaving(true); setMappingError('');
    fetcher(api + '/reports/tat-summary/process-mapping', {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ processes: draft, version: mapping?.version }),
    }).then(async response => {
      const body = await response.json();
      if (!response.ok) throw new Error(body.detail || 'Unable to save process mapping');
      return body;
    }).then(body => {
      setMapping(body);
      setDraft(JSON.parse(JSON.stringify(body.processes)));
      setGearOpen(false);
      setRefresh(n => n + 1);
    }).catch(e => setMappingError(e.message)).finally(() => setSaving(false));
  };

  const openLog = (row: Obj) => {
    setLogOpen(true); setLogData(null); setLogError('');
    fetcher(api + '/reports/tat-summary/' + encodeURIComponent(row.material_identity) + '/events')
      .then(async response => {
        const body = await response.json();
        if (!response.ok) throw new Error(body.detail || 'Unable to load MID event log');
        return body;
      })
      .then(setLogData)
      .catch(e => setLogError(e.message));
  };

  const ruleProcess = (rule: string) => draft.findIndex(p => p.rules.includes(rule));

  return (
    <div className="tatDashboard">
      <section className="panel tatTop tatCoverageHeader">
        <div>
          <span className="eyebrow">OPERATIONS ANALYTICS / COMPLETED LIFECYCLES</span>
          <h2>TAT summary by process</h2>
          <p>One row per MID marked final — each process segment is a column, summed across every resampling sequence.</p>
        </div>
        <div className="tatTopActions">
          <label>Display unit
            <select aria-label="TAT display unit" value={unit} onChange={e => setUnit(e.target.value)}>
              <option value="hours">Hours</option><option value="days">Days</option>
            </select>
          </label>
          <button type="button" disabled={loading} onClick={() => setRefresh(n => n + 1)}>Refresh</button>
        </div>
        <div className="tatCoverage" role="note">
          <div aria-live="polite">
            {data?.coverage && <>
              <strong>{number(data.coverage.full_cycle)}</strong> full-cycle samples considered out of{' '}
              <strong>{number(data.coverage.total)}</strong> total samples ·{' '}
              <strong>{number(data.coverage.disposed)}</strong> received a final disposition
            </>}
          </div>
          <p><b>Only MIDs with a sample marked final appear.</b> Every sequence needs approved samples and a terminal
            disposition, exactly as in the TAT Report. Process columns sum each process across all MR sequences of the
            MID, so Total equals the MID TAT.</p>
        </div>
      </section>

      <section className="panel tatFilters" aria-label="TAT summary filters">
        <label>Sampling flow
          <select value={filters.resampling} onChange={e => update('resampling', e.target.value)}>
            <option value="all">All completed flows</option>
            <option value="with">With resampling</option>
            <option value="without">Without resampling</option>
          </select>
        </label>
        <label>Supplier
          <select value={filters.supplier_id} onChange={e => update('supplier_id', e.target.value)}>
            <option value="">All suppliers</option>
            {suppliers.map(row => <option value={row.id} key={row.id}>{row.supplier_name}</option>)}
          </select>
        </label>
        <label>Material
          <select value={filters.material_id} onChange={e => update('material_id', e.target.value)}>
            <option value="">All materials</option>
            {materials.map(row => <option value={row.id} key={row.id}>{row.material_name}</option>)}
          </select>
        </label>
        <label>From<input type="date" value={filters.date_from} onChange={e => update('date_from', e.target.value)} /></label>
        <label>To<input type="date" value={filters.date_to} min={filters.date_from || undefined} onChange={e => update('date_to', e.target.value)} /></label>
        <button type="button" onClick={() => setFilters({ person: '', resampling: 'all', supplier_id: '', material_id: '', date_from: '', date_to: '' })}>Reset filters</button>
      </section>
      <p className="tatLocationScope">Location filter uses the original receipt’s Plant / SMS / Store. Dates select matching MR lifecycles. All linked resampling sequences remain included.</p>
      {filters.person && <p className="tatChartFoot">Person filter: {filters.person} <button type="button" onClick={() => update('person', '')}>Clear person filter</button></p>}

      {loading && <div className="panel tatLoading" role="status">Calculating process-wise turnaround…</div>}
      {error && <div className="panel" role="alert">{error} <button onClick={() => setRefresh(n => n + 1)}>Retry</button></div>}

      {data && <>
        <div className="tatKpis">
          <article><span>Final-marked MIDs</span><strong>{data.summary.mid_count.toLocaleString()}</strong>
            <small>{excluded.toLocaleString()} ineligible chains excluded</small></article>
          <article><span>Average total TAT</span><strong>{duration(data.summary.avg_total_hours)}</strong>
            <small>Sum of process columns, per MID</small></article>
          <article><span>Process columns</span><strong>{processes.length.toLocaleString()}</strong>
            <small>Driven by the gear process mapping</small></article>
          <article><span>Slowest process (average)</span>
            <strong>{duration(Math.max(0, ...data.summary.processes.map((p: Obj) => p.avg_hours || 0)))}</strong>
            <small>{data.summary.processes.slice().sort((a: Obj, b: Obj) => (b.avg_hours || 0) - (a.avg_hours || 0))[0]?.name || '—'}</small></article>
        </div>

        <section className="panel tatDetails">
          <div className="tatChartHeading">
            <div>
              <h3>Process-wise TAT register</h3>
              <p>Latest {data.rows.length} of {data.row_count.toLocaleString()} final-marked MIDs · values in {unit} · {mode === 'avg' ? 'average per sample (cell ÷ sample count, initial to final)' : 'process time summed across sequences'}</p>
            </div>
            <div className="tatSummaryActions">
              <div className="tatSegmented" role="group" aria-label="Show total or average per sample">
                <button type="button" aria-pressed={mode === 'total'} className={mode === 'total' ? 'active' : ''}
                  onClick={() => setMode('total')}>Total</button>
                <button type="button" aria-pressed={mode === 'avg'} className={mode === 'avg' ? 'active' : ''}
                  onClick={() => setMode('avg')}>Avg</button>
              </div>
              <button type="button" className="tatGearButton" aria-label="Configure process mapping"
                aria-haspopup="dialog" title="Configure process mapping rules" onClick={openGear}>
                <GearIcon />
              </button>
              <button type="button" disabled={!data.rows.length} onClick={exportRows}>Export displayed rows</button>
            </div>
          </div>
          {!data.rows.length
            ? <div className="tatEmpty"><h3>No final-marked MIDs match these filters</h3>
                <p>Every sampling sequence must have approved samples and a completed disposition, and the latest sequence must have a sample marked final.</p></div>
            : <div className="tablewrap tatSummaryWrap">
                <FilterableTable className="tatSummaryTable">
                  <thead><tr>
                    <th>MID</th><th>MR</th><th>Sample ID</th><th className="tatNumericColumn">Samples</th><th>Supplier</th><th>Material</th>
                    {processes.map(p => <th key={p.name} className="tatProcessColumn tatNumericColumn">{p.name}</th>)}
                    <th className="tatNumericColumn">{mode === 'avg' ? 'Avg MID TAT / sample' : 'Total MID TAT'} · {unit}</th><th>Outcome</th>
                  </tr></thead>
                  <tbody>
                    {data.rows.map((row: Obj) => (
                      <tr key={row.material_identity}>
                        <td className="tatMidCell"><button type="button" className="tatMidLink" title={`${row.material_identity} — view event log`}
                          onClick={() => openLog(row)}>{row.material_identity}</button></td>
                        <td>
                          <button className="tatReceiptLink" onClick={() => openReceipt(row.latest_receipt_id)}>{row.latest_receipt}</button>
                          <small>{row.sequences} sequence{row.sequences === 1 ? '' : 's'}{row.resamples ? ` · ${row.resamples} resample${row.resamples === 1 ? '' : 's'}` : ''}</small>
                        </td>
                        <td>{row.sample_id || '—'}</td>
                        <td className="tatProcessValue" title="All samples from initial to final across every sequence">{row.sample_count}</td>
                        <td className="tatNameCell">{row.supplier}</td>
                        <td className="tatNameCell">{row.material}</td>
                        {processes.map(p => (
                          <td key={p.name} className="tatProcessValue">{value(cellHours(row, row.process_hours[p.name]))}</td>
                        ))}
                        <td className="tatProcessValue"><b>{value(cellHours(row, row.total_hours))}</b></td>
                        <td><span className="badge" data-status={row.disposition}>{String(row.disposition).replace(/_/g, ' ')}</span></td>
                      </tr>
                    ))}
                  </tbody>
                </FilterableTable>
              </div>}
          <p className="tatChartFoot">
            Average per process: {data.summary.processes.map((p: Obj) => `${p.name} ${duration(p.avg_hours)}`).join(' · ')}
            {data.summary.chains_without_events > 0 &&
              ` · ${data.summary.chains_without_events} completed chain(s) have no recorded workflow events and cannot be split by process.`}
          </p>
        </section>

        <details className="panel tatMethodology">
          <summary>Calculation methodology &amp; excluded records</summary>
          <p>{data.methodology}</p>
          <p><b>Process rule:</b> process is derived from each workflow event — stage 1 on sequence 0 is receipt
            registration, stage 1 on a later sequence is the resampling decision, stages 4–6 are sample logistics,
            7–9 lab activity, and the final-marking event is final closure (defaults; configurable from the gear icon).
            In Avg mode each cell and the Total column are divided by the MID sample count, counting every sample from initial to final across all sequences (shown in the Samples column). Waits between processes belong to the preceding process. Segment time is capped at the latest disposition,
            so final marking after disposition adds no TAT.</p>
          <ul>{Object.entries(data.excluded).map(([reason, count]) => <li key={reason}>{reason}: {String(count)}</li>)}</ul>
        </details>
      </>}

      {gearOpen && (
        <div className="modalBackdrop tatAppleBackdrop" onClick={() => setGearOpen(false)}>
          <section role="dialog" aria-modal="true" aria-label="Configure process mapping"
            className="analysisModal tatMappingModal tatAppleModal" onClick={event => event.stopPropagation()}>
            <div className="panelTitle">
              <div>
                <PopupBrand/><span className="eyebrow">TAT SUMMARY</span>
                <h2>Process mapping rules</h2>
                <p className="muted">Assign every workflow stage to a process. Process names become the report
                  columns; renaming or reassigning stages changes the grid after saving.</p>
              </div>
              <button type="button" onClick={() => setGearOpen(false)} aria-label="Close process mapping">×</button>
            </div>
            {mappingError && <p role="alert" className="message">{mappingError}</p>}
            {!mapping && !mappingError && <div className="tatLoading">Loading process mapping…</div>}
            {mapping && <>
              {!mapping.can_edit && <p className="tatChartFoot">You can view the mapping, but saving requires the
                Configuration permission.</p>}
              <div className="tatMappingProcesses">
                {draft.map((process, index) => (
                  <div className="tatMappingProcess" key={index}>
                    <input aria-label={`Process ${index + 1} name`} value={process.name}
                      disabled={!mapping.can_edit}
                      onChange={e => renameProcess(index, e.target.value)} />
                    <small>{process.rules.length} stage rule{process.rules.length === 1 ? '' : 's'}</small>
                    <button type="button" disabled={!mapping.can_edit || draft.length <= 1}
                      onClick={() => removeProcess(index)}>Remove</button>
                  </div>
                ))}
                <button type="button" disabled={!mapping.can_edit} onClick={addProcess}>Add process</button>
              </div>
              <div className="tablewrap">
                <table className="tatMappingTable">
                  <thead><tr><th>Workflow stage rule</th><th>Process column</th></tr></thead>
                  <tbody>
                    {mapping.rules.map((rule: Obj) => (
                      <tr key={rule.key}>
                        <td>{rule.label}</td>
                        <td>
                          <select aria-label={`Process for ${rule.label}`} disabled={!mapping.can_edit}
                            value={ruleProcess(rule.key)}
                            onChange={e => moveRule(rule.key, Number(e.target.value))}>
                            {draft.map((process, index) => (
                              <option key={index} value={index}>{process.name || `Process ${index + 1}`}</option>
                            ))}
                          </select>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <p className="tatChartFoot">Every stage must belong to exactly one process and every process needs a
                name and at least one stage. Removing a process moves its stages to the first remaining process.
                {mapping.updated_by && <> Last saved by {mapping.updated_by} (version {mapping.version}).</>}</p>
              <div className="tatMappingActions">
                <button type="button" disabled={!mapping.can_edit}
                  onClick={() => setDraft(JSON.parse(JSON.stringify(mapping.defaults)))}>
                  Reset to defaults
                </button>
                <button type="button" onClick={() => setGearOpen(false)}>Cancel</button>
                <button type="button" className="primary" disabled={!mapping.can_edit || saving} onClick={saveMapping}>
                  {saving ? 'Saving…' : 'Save mapping'}
                </button>
              </div>
            </>}
          </section>
        </div>
      )}
      {logOpen && (
        <div className="modalBackdrop tatAppleBackdrop" onClick={() => setLogOpen(false)}>
          <section role="dialog" aria-modal="true" aria-label="MID event log"
            className="analysisModal tatLogModal tatAppleModal" onClick={event => event.stopPropagation()}>
            <div className="panelTitle">
              <div>
                <PopupBrand/><span className="eyebrow">TAT SUMMARY · EVENT LOG</span>
                <h2>{logData ? logData.material_identity : 'MID event log'}</h2>
                <p className="muted">{logData
                  ? `${logData.supplier} · ${logData.material} · final sample ${logData.sample_id || '—'} · ${logData.sample_count} samples initial to final · ${String(logData.disposition).replace(/_/g, ' ')}`
                  : 'Loading events…'}</p>
              </div>
              <button type="button" onClick={() => setLogOpen(false)} aria-label="Close event log">×</button>
            </div>
            {logError && <p role="alert" className="message">{logError}</p>}
            {!logData && !logError && <div className="tatLoading">Loading event log…</div>}
            {logData && <>
              <div className="tablewrap tatLogWrap">
                <table className="tatMappingTable tatLogTable">
                  <thead><tr>
                    <th>Process</th><th>MR seq</th><th>Sample</th><th>Stage</th><th>Event</th>
                    <th>Timestamp (as stored, UTC)</th><th>Actor</th><th className="tatProcessValue">Hours to next</th>
                  </tr></thead>
                  <tbody>
                    {logData.events.map((event: Obj, index: number) => (
                      <tr key={index} className={event.event === 'Marked final' ? 'tatLogFinal' : ''}>
                        <td>{event.process}</td>
                        <td>{event.sequence}</td>
                        <td>{event.sample_id || '—'}</td>
                        <td>{event.stage}</td>
                        <td>{event.event}</td>
                        <td className="tatLogTimestamp">{String(event.changed_at).replace('T', ' ')}</td>
                        <td>{event.actor || '—'}</td>
                        <td className="tatProcessValue">{number(event.hours)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <div className="tatLogTotals">
                {logData.processes.map((p: Process) => (
                  <span key={p.name}>{p.name}<b>{duration(logData.process_totals[p.name])}</b></span>
                ))}
                <span className="tatLogGrandTotal">Total<b>{duration(logData.total_hours)}</b></span>
              </div>
              <p className="tatChartFoot">Hours to next event are capped at the latest disposition, so summing by
                process reproduces the grid columns and Total equals the MID TAT ({duration(logData.mid_tat_hours)}).
                Timestamps are shown raw as stored (UTC, no timezone suffix).</p>
            </>}
          </section>
        </div>
      )}
    </div>
  );
}
