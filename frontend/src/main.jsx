import React, { useEffect, useRef, useState } from 'react';
import { createRoot } from 'react-dom/client';
import { requestApi, useResource } from './api';
import './styles.css';

const ACTORS = {
  'demo-east': { name: 'alice@east.test', tenant: 'East', timezone: 'Australia/Sydney' },
  'demo-west': { name: 'bob@west.test', tenant: 'West', timezone: 'Australia/Perth' },
};

const REASONS = {
  incomplete: 'Course incomplete',
  already_certified: 'Already certified',
  issuance_failed: 'Could not issue certificate',
};

function Status({ value }) {
  const label = value.toLowerCase();
  return <span className={`status ${label}`}>{label}</span>;
}

function BulkIssue({ token, scope, open, onChanged, onClose }) {
  const courses = useResource(open ? '/courses' : null, token);
  const [course, setCourse] = useState('');
  const [retryKey, setRetryKey] = useState(null);
  const [result, setResult] = useState(null);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const inFlight = useRef(false);

  async function issue(event) {
    event.preventDefault();
    if (inFlight.current || !course) return;
    inFlight.current = true;
    setBusy(true);
    setError('');
    setResult(null);
    const signal = scope.current.signal;
    const key = retryKey ?? crypto.randomUUID();
    try {
      const response = await requestApi('/certificates/bulk-issue', token, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', 'Idempotency-Key': key },
        body: JSON.stringify({ courseId: Number(course) }),
        signal,
      });
      const data = await response.json();
      if (signal.aborted) return;
      setRetryKey(null);
      setResult(data);
      onChanged();
    } catch (failure) {
      if (signal.aborted) return;
      setRetryKey(!failure.status || failure.status >= 500 ? key : null);
      setError(failure.message);
    } finally {
      inFlight.current = false;
      if (!signal.aborted) setBusy(false);
    }
  }

  if (!open) return null;
  const outcomes = result?.outcomes;
  return (
    <section className="panel workflow" aria-labelledby="issue-title">
      <div className="panel-heading">
        <h2 id="issue-title">Bulk issue</h2>
        <button type="button" onClick={onClose}>Close</button>
      </div>
      {courses.loading && <p role="status">Loading courses…</p>}
      {courses.error && <p role="alert">{courses.error}</p>}
      {courses.data?.items.length === 0 && <p>No courses are available for this tenant.</p>}
      {courses.data?.items.length > 0 && (
        <form className="controls" onSubmit={issue}>
          <label>Course
            <select value={course} disabled={busy} onChange={event => {
              setCourse(event.target.value);
              setRetryKey(null);
              setResult(null);
              setError('');
            }}>
              <option value="">Select a course</option>
              {courses.data.items.map(item => <option key={item.id} value={item.id}>{item.title}</option>)}
            </select>
          </label>
          <button className="primary" disabled={!course || busy} type="submit">
            {busy ? 'Issuing…' : retryKey ? 'Retry issuance' : 'Issue certificates'}
          </button>
        </form>
      )}
      {busy && <p role="status">Issuing certificates for the selected course…</p>}
      {error && <p role="alert">{error}</p>}
      {outcomes && (
        <>
          <p role="status">{outcomes.length ? 'Issuance complete.' : 'This course has no enrollments.'}</p>
          {outcomes.length > 0 && <ul className="outcomes">
            {outcomes.map(row => <li key={row.learnerId}>
              <strong>{row.learnerName}</strong>
              <Status value={row.status} />
              {row.reason && <span className="muted">{REASONS[row.reason]}</span>}
            </li>)}
          </ul>}
        </>
      )}
    </section>
  );
}

function CertificateDetail({ id, token, scope, onChanged, onClose }) {
  const detail = useResource(`/certificates/${id}`, token);
  const [updated, setUpdated] = useState(null);
  const [confirm, setConfirm] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const row = updated ?? detail.data;

  async function revoke() {
    setBusy(true);
    setError('');
    const signal = scope.current.signal;
    try {
      const response = await requestApi(`/certificates/${id}/revoke`, token, { method: 'POST', signal });
      const data = await response.json();
      if (signal.aborted) return;
      setUpdated(data);
      setConfirm(false);
      onChanged();
    } catch (failure) {
      if (!signal.aborted) setError(failure.message);
    } finally {
      if (!signal.aborted) setBusy(false);
    }
  }

  return (
    <section className="panel workflow" aria-labelledby="detail-title">
      <div className="panel-heading">
        <h2 id="detail-title">Certificate details</h2>
        <button type="button" onClick={onClose}>Close</button>
      </div>
      {detail.loading && <p role="status">Loading certificate…</p>}
      {detail.error && <p role="alert">{detail.error}</p>}
      {row && <>
        <dl className="detail-grid">
          <div><dt>Serial number</dt><dd className="serial">{row.serialNumber}</dd></div>
          <div><dt>Learner</dt><dd>{row.learnerName}</dd></div>
          <div><dt>Course</dt><dd>{row.courseTitle}</dd></div>
          <div><dt>Local issue time</dt><dd><time dateTime={row.issuedLocalDateTime}>
            {row.issuedLocalDateTime.slice(0, 16).replace('T', ' ')} UTC{row.issuedLocalDateTime.slice(-6)}
          </time></dd></div>
          <div><dt>Status</dt><dd><Status value={row.status} /></dd></div>
        </dl>
        {row.status === 'ACTIVE' && (confirm ? <>
          <p>Revoke this certificate for {row.learnerName}? Revocation is permanent.</p>
          <div className="actions">
            <button type="button" className="danger" disabled={busy} onClick={revoke}>
              {busy ? 'Revoking…' : 'Confirm revocation'}
            </button>
            <button type="button" disabled={busy} onClick={() => { setConfirm(false); setError(''); }}>Cancel</button>
          </div>
        </> : <button type="button" onClick={() => setConfirm(true)}>Revoke certificate</button>)}
        {updated && <p role="status">Certificate revoked.</p>}
        {error && <p role="alert">{error}</p>}
      </>}
    </section>
  );
}

function Register({ token, actor }) {
  const [filters, setFilters] = useState({ q: '', sort: 'issueDate', direction: 'desc', page: 1 });
  const [revision, setRevision] = useState(0);
  const [draft, setDraft] = useState('');
  const [issueOpen, setIssueOpen] = useState(false);
  const [selected, setSelected] = useState(null);
  const [exporting, setExporting] = useState(false);
  const [exportError, setExportError] = useState('');
  const scope = useRef(null);

  useEffect(() => {
    const controller = new AbortController();
    scope.current = controller;
    return () => controller.abort();
  }, []);

  const { q, sort, direction, page } = filters;
  const query = new URLSearchParams({ q, sort, direction });
  const list = useResource(`/certificates?${query}&page=${page}`, token, revision);
  const pageCount = Math.max(1, Math.ceil((list.data?.total ?? 0) / (list.data?.pageSize ?? 25)));
  const refresh = () => setRevision(value => value + 1);
  const filterBy = values => setFilters(current => ({ ...current, ...values, page: 1 }));

  async function download() {
    setExporting(true);
    setExportError('');
    const signal = scope.current.signal;
    try {
      const response = await requestApi(`/certificates/export.csv?${query}`, token, { signal });
      const file = await response.blob();
      if (signal.aborted) return;
      const url = URL.createObjectURL(file);
      const anchor = document.createElement('a');
      anchor.href = url;
      anchor.download = 'certificates.csv';
      document.body.append(anchor);
      anchor.click();
      anchor.remove();
      setTimeout(() => URL.revokeObjectURL(url), 0);
    } catch (failure) {
      if (!signal.aborted) setExportError(failure.message);
    } finally {
      if (!signal.aborted) setExporting(false);
    }
  }

  return (
    <main className="wrap register">
      <div className="title-row">
        <div>
          <h1>Certificates</h1>
          <p className="muted">{actor.tenant} tenant · {actor.timezone}</p>
        </div>
        <div className="actions">
          <button type="button" disabled={exporting} onClick={download}>{exporting ? 'Exporting…' : 'Export CSV'}</button>
          <button type="button" className="primary" aria-expanded={issueOpen} onClick={() => {
            setSelected(null);
            setIssueOpen(value => !value);
          }}>Bulk issue</button>
        </div>
      </div>
      {exportError && <p role="alert">{exportError}</p>}
      <BulkIssue token={token} scope={scope} open={issueOpen} onChanged={refresh} onClose={() => setIssueOpen(false)} />
      {selected !== null && <CertificateDetail key={selected} id={selected} token={token} scope={scope}
        onChanged={refresh} onClose={() => setSelected(null)} />}

      <section className="panel" aria-label="Certificate register">
        <div className="controls filters">
          <form className="controls search" onSubmit={event => { event.preventDefault(); filterBy({ q: draft.trim() }); }}>
            <label>Search
              <input type="search" value={draft} placeholder="Learner name or serial number"
                onChange={event => setDraft(event.target.value)} />
            </label>
            <button type="submit">Search</button>
          </form>
          <label>Sort by
            <select value={sort} onChange={event => filterBy({ sort: event.target.value })}>
              <option value="issueDate">Issue date</option>
              <option value="learnerName">Learner name</option>
              <option value="serialNumber">Serial number</option>
            </select>
          </label>
          <label>Order
            <select value={direction} onChange={event => filterBy({ direction: event.target.value })}>
              <option value="desc">Descending</option>
              <option value="asc">Ascending</option>
            </select>
          </label>
        </div>
        {list.loading && <p className="message" role="status">Loading certificates…</p>}
        {list.error && <div className="message"><p role="alert">{list.error}</p>
          <button type="button" onClick={refresh}>Retry list</button></div>}
        {list.data && <>
          {list.data.items.length ? <div className="table-scroll"><table>
            <thead><tr><th scope="col">Learner</th><th scope="col">Course</th><th scope="col">Serial number</th>
              <th scope="col">Local issue date</th><th scope="col">Status</th></tr></thead>
            <tbody>{list.data.items.map(row => <tr key={row.id}>
              <th scope="row">{row.learnerName}</th><td>{row.courseTitle}</td>
              <td><button type="button" className="text-button serial" onClick={() => {
                setIssueOpen(false);
                setSelected(row.id);
              }}>{row.serialNumber}</button></td>
              <td><time dateTime={row.issuedLocalDate}>{row.issuedLocalDate}</time></td>
              <td><Status value={row.status} /></td>
            </tr>)}</tbody>
          </table></div> : <p className="message" role="status">{q ? 'No certificates match this search.' : 'No certificates on this page.'}</p>}
          <div className="pagination">
            <span role="status">{list.data.total.toLocaleString()} certificates</span>
            <div className="actions" aria-label="Pagination">
              <button type="button" disabled={page <= 1} onClick={() => setFilters({ ...filters, page: page - 1 })}>Previous</button>
              <span>Page {page} of {pageCount}</span>
              <button type="button" disabled={page >= pageCount} onClick={() => setFilters({ ...filters, page: page + 1 })}>Next</button>
            </div>
          </div>
        </>}
      </section>
    </main>
  );
}

function App() {
  const [token, setToken] = useState('demo-east');
  return <>
    <header className="masthead">
      <div className="wrap masthead-inner">
        <span className="brand">Certificate Admin Console</span>
        <label>Demo actor
          <select value={token} onChange={event => setToken(event.target.value)}>
            {Object.entries(ACTORS).map(([key, actor]) => <option key={key} value={key}>{actor.name}</option>)}
          </select>
        </label>
      </div>
    </header>
    <Register key={token} token={token} actor={ACTORS[token]} />
  </>;
}

createRoot(document.getElementById('root')).render(<App />);
