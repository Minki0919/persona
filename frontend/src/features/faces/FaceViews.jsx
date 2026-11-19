// 얼굴 관리, 동의, 사진 미리보기와 인식 결과를 그리는 화면 모음.
import React, { useEffect, useState } from 'react';
import FaceCapture from './FaceCapture.jsx';

export function WorkspaceIcon({ name }) {
  return (
    <img
      src={new URL(`../../assets/workspace/${name}.svg`, import.meta.url).href}
      alt=""
      aria-hidden="true"
    />
  );
}

function SelectedPerson({ person }) {
  return (
    <div className="pw-mini">
      <span className="pw-avatar">{person.name.slice(0, 1)}</span>
      <div>
        <strong>{person.name}</strong>
        <p>{[person.department, person.role].filter(Boolean).join(' · ') || '소속 정보 없음'}</p>
      </div>
    </div>
  );
}

function Details({ rows }) {
  return (
    <dl className="pw-details">
      {rows.map(([label, value]) => (
        <div key={label}>
          <dt>{label}</dt>
          <dd>{value || '—'}</dd>
        </div>
      ))}
    </dl>
  );
}

export function Manage({ people, person, onSelect, busy, message, go }) {
  return (
    <div className="pw-grid pw-management">
      <section className="pw-card pw-persons">
        <header>
          <h2>등록 인물</h2>
          <span>{people.length}명</span>
        </header>
        <div className="pw-person-list">
          {people.map((p) => (
            <button
              type="button"
              key={p.id}
              disabled={busy}
              aria-pressed={p.id === person?.id}
              onClick={() => onSelect(p)}
            >
              <span className="pw-avatar">{p.name.slice(0, 1)}</span>
              <span className="pw-option-name">
                <strong>{p.name}</strong>
                <small>
                  {p.department || '소속 미입력'} · ID {p.id}
                </small>
              </span>
              {p.id === person?.id && (
                <span aria-hidden="true" className="pw-tick">
                  ✓
                </span>
              )}
            </button>
          ))}
          {!people.length && <p>등록된 인물이 없습니다.</p>}
        </div>
        <button className="pw-text pw-dir-link" onClick={() => go('directory')}>
          인물 추가·관리
        </button>
      </section>
      <section className="pw-card pw-info">
        <header>
          <h2>얼굴 등록 정보</h2>
          {person && (
            <span className={person.face_registered ? 'pw-tag good' : 'pw-tag'}>
              {person.face_registered ? '등록됨' : '미등록'}
            </span>
          )}
        </header>
        {person ? (
          <>
            <Details
              rows={[
                ['이름', person.name],
                ['소속 학과', person.department],
                ['역할', person.role],
              ]}
            />
            <p role="status" className={'pw-banner ' + (person.face_registered ? 'good' : '')}>
              {message ||
                (person.face_registered
                  ? '얼굴이 등록되어 사진으로 조회할 수 있어요.'
                  : '이 인물의 얼굴을 등록하면 사진으로 조회할 수 있어요.')}
            </p>
            <div className="pw-buttons">
              {person.face_registered ? (
                <>
                  <button onClick={() => go('search')}>얼굴로 조회</button>
                  <button className="secondary" onClick={() => go('del')}>
                    등록 얼굴 삭제
                  </button>
                </>
              ) : (
                <button onClick={() => go('enroll')}>얼굴 등록하기</button>
              )}
            </div>
            {Boolean(person.face_registered) && (
              <button className="pw-text pw-replace" onClick={() => go('enroll')}>
                얼굴 다시 등록
              </button>
            )}
          </>
        ) : (
          <div className="pw-empty-body">
            <p>이름과 소속을 먼저 등록한 뒤 얼굴을 연결하세요.</p>
            <button onClick={() => go('directory')}>새 인물 등록</button>
          </div>
        )}
      </section>
    </div>
  );
}

export function Consent({ person, checked, onCheck, onNext, onCancel }) {
  return (
    <div className="pw-grid pw-consent-grid">
      <section className="pw-card pw-terms">
        <header>
          <h2>얼굴 특징 수집 및 이용</h2>
        </header>
        <dl className="pw-notes">
          <dt>수집 항목</dt>
          <dd>사진에서 추출한 얼굴 특징을 암호화해 저장합니다. 원본 사진은 저장하지 않습니다.</dd>
          <dt>이용 목적</dt>
          <dd>로그인한 사용자가 얼굴로 이름·학과·역할을 조회하는 수업 실습에 사용합니다.</dd>
          <dt>보관 및 삭제</dt>
          <dd>
            관리자가 얼굴 특징을 삭제할 때까지 보관합니다. 참가자는 언제든 삭제를 요청할 수
            있습니다.
          </dd>
        </dl>
        <label className={'pw-check' + (checked ? ' checked' : '')}>
          <input type="checkbox" checked={checked} onChange={(e) => onCheck(e.target.checked)} />
          참가자가 위 내용에 동의했음을 확인했습니다.
        </label>
        <div className="pw-buttons">
          <button disabled={!checked} onClick={onNext}>
            얼굴 촬영으로
          </button>
          <button className="secondary" onClick={onCancel}>
            취소
          </button>
        </div>
      </section>
      <section className="pw-card pw-target">
        <h2>등록 대상</h2>
        <SelectedPerson person={person} />
        <p>얼굴 특징은 이 인물에게 연결됩니다.</p>
      </section>
    </div>
  );
}

export function Deletion({ person, onCancel, onDelete, busy }) {
  return (
    <section className="pw-card pw-deletion">
      <span className="pw-circle warn">
        <WorkspaceIcon name="delete" />
      </span>
      <h2>{person.name} 님의 얼굴 특징을 삭제할까요?</h2>
      <p>
        삭제하면 이 얼굴로 인물을 조회할 수 없습니다.
        <br />
        이름·학과·역할은 인물 디렉터리에 유지됩니다.
      </p>
      <div className="pw-delete-summary">
        <small>삭제할 항목</small>
        <strong>{person.name} 님의 등록된 얼굴 특징값</strong>
      </div>
      <div className="pw-buttons">
        <button className="secondary" disabled={busy} onClick={onCancel}>
          취소
        </button>
        <button className="pw-danger" disabled={busy} onClick={onDelete}>
          {busy ? '삭제 중…' : '얼굴 특징 삭제'}
        </button>
      </div>
    </section>
  );
}

const landmarkGroups = [
  { key: 'eyes', label: '양쪽 눈', color: '#58e1ff' },
  { key: 'nose', label: '코끝', color: '#ffd166' },
  { key: 'mouth', label: '입꼬리 양쪽', color: '#ff91b3' },
];

// SVG가 사진과 같은 contain 비율로 줄어야 검출 점과 사진이 일치한다.
function FaceLandmarks({ geometry }) {
  const { width, height, box: [left, top, right, bottom], points } = geometry;
  const faceWidth = right - left;
  const radius = Math.min(faceWidth * 0.045, Math.max(width, height) * 0.017);
  // SCRFD에서 받은 눈·코끝·입꼬리 순서에 범례 색을 맞춘다.
  const colors = [0, 0, 1, 2, 2].map(index => landmarkGroups[index].color);
  return (
    <svg
      className="pw-face-overlay"
      viewBox={`0 0 ${width} ${height}`}
      preserveAspectRatio="xMidYMid meet"
      role="img"
      aria-label="감지된 얼굴 테두리와 눈 두 곳, 코끝, 입꼬리 두 곳의 위치"
    >
      <rect
        className="pw-face-outline"
        x={left}
        y={top}
        width={faceWidth}
        height={bottom - top}
        rx={radius}
        vectorEffect="non-scaling-stroke"
      />
      {points.map(([x, y], index) => (
        <circle
          key={index}
          cx={x}
          cy={y}
          r={radius}
          fill={colors[index]}
          vectorEffect="non-scaling-stroke"
        />
      ))}
    </svg>
  );
}

function Preview({ photo, geometry }) {
  const [url, setUrl] = useState('');
  useEffect(() => {
    if (!photo) return;
    // 사진 Blob을 표시하는 URL은 화면을 떠나거나 사진을 바꿀 때 해제한다.
    const value = URL.createObjectURL(photo);
    setUrl(value);
    return () => URL.revokeObjectURL(value);
  }, [photo]);
  return (
    <div className="pw-preview">
      {url && <img alt="선택한 얼굴 사진" src={url} />}
      {url && geometry && <FaceLandmarks geometry={geometry} />}
    </div>
  );
}

export function PhotoStep({
  search,
  person,
  photo,
  onPhoto,
  busy,
  modelReady,
  onSubmit,
  onCancel,
}) {
  return (
    <div className="pw-grid pw-camera-grid">
      <section className="pw-card pw-source">
        <h2>{photo ? '선택한 사진' : '얼굴 사진'}</h2>
        {photo ? (
          <>
            <Preview photo={photo} />
            <button className="secondary pw-full" disabled={busy} onClick={() => onPhoto(null)}>
              다시 선택
            </button>
            <small>얼굴이 선명한지 확인한 뒤 진행하세요.</small>
          </>
        ) : (
          <FaceCapture onChange={onPhoto} busy={busy} />
        )}
      </section>
      <section className="pw-card pw-step">
        <h2>{search ? '인물 조회' : '등록 대상'}</h2>
        {search ? (
          <>
            <span className="pw-circle">
              <WorkspaceIcon name="scan" />
            </span>
            <h3>{photo ? '조회할 준비가 됐어요' : '조회할 사진을 선택하세요'}</h3>
            <p>
              {photo
                ? '선택한 얼굴을 등록된 참가자와 비교합니다.'
                : '카메라로 촬영하거나 파일을 선택하면 이곳에서 조회를 시작할 수 있어요.'}
            </p>
            <div className="pw-scope">
              <small>조회 대상</small>
              <strong>얼굴을 등록한 참가자</strong>
            </div>
          </>
        ) : (
          <>
            <SelectedPerson person={person} />
            <dl className="pw-notes">
              <dt>등록할 정보</dt>
              <dd>얼굴 특징을 {person.name} 님의 프로필에 연결합니다.</dd>
              <dt>촬영 안내</dt>
              <dd>밝은 곳에서 정면을 바라보세요. 사진에는 한 사람만 나와야 합니다.</dd>
            </dl>
          </>
        )}
        <div className="pw-step-actions">
          {!modelReady && <p role="alert">얼굴 인식 모델을 준비한 후 다시 시도해 주세요.</p>}
          <button className="pw-full" disabled={busy || !photo || !modelReady} onClick={onSubmit}>
            {search ? (busy ? '얼굴 분석 중…' : '인물 정보 조회') : (busy ? '처리 중…' : '이 얼굴 등록')}
          </button>
          {!search && (
            <button className="pw-text pw-full" disabled={busy} onClick={onCancel}>
              등록 취소
            </button>
          )}
        </div>
      </section>
    </div>
  );
}

export function EmptyGallery({ admin, go }) {
  return (
    <section className="pw-card pw-empty-gallery">
      <span className="pw-circle">
        <WorkspaceIcon name="scan" />
      </span>
      <h2>등록된 얼굴이 없습니다</h2>
      <p>
        {admin
          ? '먼저 참가자의 얼굴을 등록해 주세요.'
          : '관리자가 얼굴을 등록하면 사진으로 인물 정보를 조회할 수 있어요.'}
      </p>
      <button onClick={() => go(admin ? 'empty' : 'directory')}>
        {admin ? '얼굴 관리로' : '인물 디렉터리로'}
      </button>
    </section>
  );
}

export function RecognitionResult({ value, photo, onAgain }) {
  const { person, face_geometry: geometry } = value;
  const [showLandmarks, setShowLandmarks] = useState(true);
  return (
    <div className="pw-grid pw-result-grid">
      <section className="pw-card pw-source">
        <h2>조회에 사용한 사진</h2>
        <Preview photo={photo} geometry={showLandmarks ? geometry : null} />
        {geometry && (
          <div className="pw-landmark-options">
            <label>
              <input
                type="checkbox"
                checked={showLandmarks}
                onChange={(event) => setShowLandmarks(event.target.checked)}
              />
              얼굴 기준점 표시
            </label>
            {showLandmarks && (
              <ul className="pw-landmark-legend" aria-label="얼굴 기준점 범례">
                {landmarkGroups.map(({ key, label, color }) => (
                  <li key={key}><span style={{ backgroundColor: color }} aria-hidden="true" />{label}</li>
                ))}
              </ul>
            )}
            <p>SCRFD가 찾은 5개 점으로 얼굴을 정렬한 뒤, ArcFace가 얼굴 영역의 특징을 비교합니다.</p>
          </div>
        )}
        <button className="secondary pw-full" onClick={onAgain}>
          다른 사진 선택
        </button>
      </section>
      <section className="pw-card pw-result" aria-live="polite">
        {value.matched && person ? (
          <>
            <span className="pw-tag good">일치 인물</span>
            <h2>{person.name}</h2>
            <p>인물 ID {person.id}</p>
            <Details
              rows={[
                ['학과', person.department],
                ['역할', person.role],
                ['유사도', value.similarity?.toFixed(4)],
              ]}
            />
            <small>등록 인물의 ID로 조회한 정보입니다.</small>
          </>
        ) : (
          <>
            <span className="pw-circle">
              <WorkspaceIcon name="scan" />
            </span>
            <h3>일치하는 인물이 없습니다</h3>
            <p>
              {value.status === 'ambiguous'
                ? '비슷한 후보가 있어 인물을 특정하지 못했습니다. 다른 사진으로 다시 시도해 주세요.'
                : value.status === 'empty_gallery'
                  ? '등록된 얼굴이 없습니다. 먼저 참가자의 얼굴을 등록해 주세요.'
                  : '얼굴 등록 여부를 확인하고, 밝은 곳에서 찍은 정면 사진으로 다시 시도해 주세요.'}
            </p>
            <button onClick={onAgain} className="pw-full">
              다시 조회
            </button>
          </>
        )}
      </section>
    </div>
  );
}
