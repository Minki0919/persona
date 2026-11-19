// 검색 결과와 등록 상태를 보여주고 관리자에게만 행별 작업을 제공한다.
import React from 'react';
import Icon from '../../components/Icon.jsx';

export default function PersonTable({ people, admin, busy, loaded, onEdit, onDelete, onFace }) {
  return (
    <div className="table-scroll">
      <table className="directory-table" aria-busy={busy}>
        <caption className="sr-only">인물 검색 결과</caption>
        <thead>
          <tr><th scope="col">인물</th><th scope="col">소속 학과</th><th scope="col">역할</th>{admin && <th scope="col" className="manage-heading">관리</th>}</tr>
        </thead>
        <tbody>
          {people.map((person) => (
            <tr key={person.id}>
              <td>
                <div className="person-cell">
                  <span className="person-avatar" aria-hidden="true">{person.name.trim().slice(0, 1)}</span>
                  <div className="person-meta"><strong>{person.name}</strong><span className="person-id">ID {person.id} · {person.face_registered ? '얼굴 등록됨' : '얼굴 미등록'}</span></div>
                </div>
              </td>
              <td className="department-cell">{person.department || '—'}</td>
              <td>{person.role ? <span className="role-pill">{person.role}</span> : '—'}</td>
              {admin && (
                <td className="row-actions">
                  <button className="icon-button" disabled={busy} onClick={() => onFace(person)} aria-label={`${person.name} 얼굴 등록 또는 삭제`} title="얼굴 관리"><Icon name="camera" /></button>
                  <button className="icon-button" disabled={busy} onClick={() => onEdit(person)} aria-label={`${person.name} 수정`} title="정보 수정"><Icon name="edit" /></button>
                  <button className="icon-button danger" disabled={busy} onClick={() => onDelete(person)} aria-label={`${person.name} 삭제`} title="인물 삭제"><Icon name="trash" /></button>
                </td>
              )}
            </tr>
          ))}
          {!people.length && (
            <tr><td className="empty" colSpan={admin ? 4 : 3}>
              <div className="empty-state">
                <div className="empty-icon"><Icon name={busy ? 'users' : 'search'} /></div>
                <p className="empty-title">{busy ? '인물 목록을 불러오고 있어요' : loaded ? '표시할 인물이 없습니다' : '인물 목록을 확인해 주세요'}</p>
                <p className="empty-copy">{busy ? '잠시만 기다려 주세요.' : loaded ? '검색 조건을 바꾸거나 등록된 정보가 있는지 확인해 주세요.' : '검색 버튼을 눌러 목록을 다시 불러올 수 있습니다.'}</p>
              </div>
            </td></tr>
          )}
        </tbody>
      </table>
    </div>
  );
}
