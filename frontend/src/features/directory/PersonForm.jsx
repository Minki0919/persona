// 같은 양식을 신규 인물 등록과 기존 인물 수정에 사용한다.
import React, { useState } from 'react';
import Icon from '../../components/Icon.jsx';

export default function PersonForm({ person, busy, onSave, onCancel }) {
  const [values, setValues] = useState({ name: person?.name || '', department: person?.department || '', role: person?.role || '' });
  const [consent, setConsent] = useState(false);
  const editing = Boolean(person);

  async function submit(event) {
    event.preventDefault();
    if (busy) return;
    const saved = await onSave({ ...values, consent }, person?.id);
    // 등록에 성공하면 다음 참가자를 위해 입력값과 동의 체크를 비운다.
    if (saved && !editing) {
      setValues({ name: '', department: '', role: '' });
      setConsent(false);
    }
  }

  return (
    <section className="person-form panel" id="person-form" aria-labelledby="person-form-title">
      <div className="panel-heading">
        <div className="panel-icon"><Icon name={editing ? 'edit' : 'plus'} /></div>
        <div>
          <p className="eyebrow">{editing ? 'EDIT PROFILE' : 'NEW PROFILE'}</p>
          <h2 id="person-form-title">{editing ? '인물 정보 수정' : '새 인물 등록'}</h2>
        </div>
      </div>
      <p className="panel-copy">{editing ? `ID ${person.id}의 정보를 수정하고 저장하세요.` : '함께할 사람의 기본 정보를 입력해 주세요.'}</p>
      <form onSubmit={submit} autoComplete="off">
        {[
          ['name', '이름', '이름을 입력하세요'],
          ['department', '학과', '소속 학과를 입력하세요'],
          ['role', '역할', '예: 학생, 교수, 연구원'],
        ].map(([field, label, placeholder]) => (
          <label className="field-label" key={field}>
            <span>{label}{field === 'name' && <span className="required-mark">필수</span>}</span>
            <input
              name={field}
              value={values[field]}
              onChange={(event) => setValues({ ...values, [field]: event.target.value })}
              required={field === 'name'}
              maxLength={100}
              disabled={busy}
              placeholder={placeholder}
            />
          </label>
        ))}
        {!editing && (
          <label className="consent-card checkbox-label">
            <input type="checkbox" checked={consent} onChange={(event) => setConsent(event.target.checked)} required disabled={busy} />
            <span className="consent-copy">
              <strong>정보 등록 동의 확인</strong>
              <span>본인 또는 참가자가 이름·학과·역할의 저장과 로그인한 사용자의 조회에 동의했습니다. 삭제는 관리자에게 요청할 수 있습니다.</span>
            </span>
          </label>
        )}
        <div className="actions">
          <button className="button-icon" disabled={busy || !values.name.trim() || (!editing && !consent)}>
            <Icon name={editing ? 'check' : 'plus'} />
            {busy ? '저장하고 있습니다…' : editing ? '변경 사항 저장' : '인물 등록하기'}
          </button>
          {editing && <button type="button" className="secondary" disabled={busy} onClick={onCancel}>취소</button>}
        </div>
      </form>
    </section>
  );
}
