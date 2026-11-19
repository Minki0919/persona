// 인물 조건 검색과 관리자용 등록·수정·삭제를 연결한다.
import React, { useEffect, useRef, useState } from 'react';
import { api, getNoticeVersion } from '../../api.js';
import PersonTable from './PersonTable.jsx';
import PersonForm from './PersonForm.jsx';
import './directory.css';

export default function PersonDirectory({ admin, onFace, onChanged }) {
  const [people, setPeople] = useState([]);
  const [query, setQuery] = useState('');
  const [department, setDepartment] = useState('');
  const [editing, setEditing] = useState(null);
  const [busy, setBusy] = useState(true);
  const [loaded, setLoaded] = useState(false);
  const [error, setError] = useState('');
  const [message, setMessage] = useState('');
  const form = useRef(null);

  useEffect(() => {
    const controller = new AbortController();
    api('/persons', { signal: controller.signal })
      .then((rows) => {
        setPeople(rows);
        setLoaded(true);
      })
      .catch((e) => {
        if (e.name !== 'AbortError') setError(e.message);
      })
      .finally(() => {
        if (!controller.signal.aborted) setBusy(false);
      });
    return () => controller.abort();
  }, []);

  async function refresh() {
    // API에 검색어와 학과 일치 조건을 각각 전달한다.
    const params = new URLSearchParams({ q: query.trim(), department: department.trim() });
    setPeople(await api('/persons?' + params));
    setLoaded(true);
  }
  async function search(e) {
    e.preventDefault();
    setBusy(true);
    setError('');
    setMessage('');
    try {
      await refresh();
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }
  async function save(values, id) {
    setBusy(true);
    setError('');
    setMessage('');
    let saved = false;
    try {
      const body = {
        name: values.name.trim(),
        department: values.department.trim(),
        role: values.role.trim(),
      };
      // 신규 등록에만 최신 안내문 버전과 참가자 동의를 함께 보낸다.
      if (!id) Object.assign(body, { consent: values.consent, notice_version: getNoticeVersion() });
      const res = await api(id ? '/persons/' + id : '/persons', {
        method: id ? 'PUT' : 'POST',
        body,
      });
      saved = true;
      setMessage(res.message);
      setEditing(null);
      await onChanged();
      await refresh();
    } catch (e) {
      setError((saved ? '저장 후 목록 갱신 실패. ' : '') + e.message);
    } finally {
      setBusy(false);
    }
    return saved;
  }
  async function remove(p) {
    if (!window.confirm(p.name + ' 님의 인물 정보와 등록된 얼굴 특징을 모두 삭제할까요?')) return;
    setBusy(true);
    setError('');
    setMessage('');
    try {
      const res = await api('/persons/' + p.id, { method: 'DELETE' });
      setMessage(res.message);
      if (editing?.id === p.id) setEditing(null);
      await onChanged();
      await refresh();
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }
  function edit(p) {
    setEditing(p);
    form.current?.scrollIntoView({ block: 'nearest' });
  }
  return (
    <>
      {message && (
        <p className="pw-feedback" role="status">
          {message}
        </p>
      )}
      {error && (
        <p className="pw-feedback pw-error" role="alert">
          {error}
        </p>
      )}
      <div className={'pw-directory' + (admin ? ' admin' : '')}>
        <section className="pw-card">
          <h2>등록 인물</h2>
          <form className="pw-directory-search" onSubmit={search}>
            <input
              aria-label="이름·학과·역할 통합 검색"
              placeholder="이름, 학과, 역할 검색"
              maxLength={100}
              value={query}
              onChange={(e) => setQuery(e.target.value)}
            />
            <input
              aria-label="학과 일치 조건"
              placeholder="학과 일치 조건"
              maxLength={100}
              value={department}
              onChange={(e) => setDepartment(e.target.value)}
            />
            <button disabled={busy}>검색</button>
          </form>
          <PersonTable
            people={people}
            admin={admin}
            busy={busy}
            loaded={loaded}
            onEdit={edit}
            onDelete={remove}
            onFace={onFace}
          />
          <p className="pw-table-count">{people.length}명 표시 · 최대 100명</p>
        </section>
        {admin && (
          <div ref={form}>
            <PersonForm
              key={editing?.id || 'new'}
              person={editing}
              busy={busy}
              onSave={save}
              onCancel={() => setEditing(null)}
            />
          </div>
        )}
      </div>
    </>
  );
}
