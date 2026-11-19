// 로그인 후 얼굴 관리·조회·인물 디렉터리의 화면 전환과 요청을 관리한다.
import React, { useCallback, useEffect, useRef, useState } from 'react';
import { api } from '../../api.js';
import Icon from '../../components/Icon.jsx';
import PersonDirectory from '../directory/PersonDirectory.jsx';
import {
  Consent,
  Deletion,
  EmptyGallery,
  WorkspaceIcon,
  Manage,
  PhotoStep,
  RecognitionResult,
} from './FaceViews.jsx';
import './face-workspace.css';

const searchScreens = new Set(['noGallery', 'search', 'probe', 'match', 'unknown']);
const enrollScreens = new Set(['enroll', 'enrollYes', 'camera', 'review']);

export default function FaceWorkspace({ user, onLogout, screen, navigate }) {
  const admin = user.access_role === 'admin';
  const [people, setPeople] = useState([]);
  const [status, setStatus] = useState(null);
  const [selectedId, setSelectedId] = useState(null);
  const [pinned, setPinned] = useState(null);
  const [pendingPerson, setPendingPerson] = useState(null);
  const [notice, setNotice] = useState(null);
  const [photo, setPhoto] = useState(null);
  const [result, setResult] = useState(null);
  const [message, setMessage] = useState('');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const [loading, setLoading] = useState(true);
  const [refreshKey, setRefreshKey] = useState(0);
  const active = useRef(null);
  const mounted = useRef(false);
  const dataVersion = useRef(0);
  const currentScreen = useRef(screen);
  currentScreen.current = screen;

  const refresh = useCallback(async (signal) => {
    // 가장 최근 요청의 응답만 사용해 오래된 목록이 새 목록을 덮지 않게 한다.
    const version = ++dataVersion.current;
    const [rows, info] = await Promise.all([
      api('/persons', { signal }),
      api('/face/status', { signal }),
    ]);
    if (signal?.aborted || !mounted.current || version !== dataVersion.current) return;
    setPeople(rows);
    setStatus(info);
  }, []);
  useEffect(() => {
    mounted.current = true;
    return () => {
      mounted.current = false;
      active.current?.abort();
    };
  }, []);
  useEffect(() => {
    const controller = new AbortController();
    setLoading(true);
    setError('');
    refresh(controller.signal)
      .catch((e) => {
        if (e.name !== 'AbortError') setError(e.message);
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoading(false);
      });
    return () => controller.abort();
  }, [refresh, refreshKey]);

  // 동의와 사진은 등록 또는 조회 흐름을 벗어날 때 폐기한다.
  const family = searchScreens.has(screen)
    ? 'search'
    : enrollScreens.has(screen)
      ? 'enroll'
      : 'other';
  useEffect(() => {
    if (family !== 'search') setResult(null);
    if (family !== 'enroll') setNotice(null);
    return () => {
      setPhoto(null);
    };
  }, [family]);
  // 검색 목록에 고른 인물이 있어도 최근 100명에 없을 수 있어 별도로 보관한다.
  const person =
    people.find((p) => p.id === selectedId) ||
    (pinned?.id === selectedId ? pinned : null) ||
    people[0];
  // 주소만 바꿔서는 저장·삭제 대상으로 진입할 수 없고, 동의는 인물과 안내문 버전에 묶인다.
  const validTarget = admin && person?.id === pendingPerson && pendingPerson != null;
  const consentOK =
    validTarget &&
    notice?.person === person.id &&
    Boolean(status?.face_notice_version) &&
    notice?.version === status.face_notice_version;
  const searching = searchScreens.has(screen) || (!admin && screen !== 'directory');
  const directory = screen === 'directory';
  let view = 'manage';
  if (directory) view = 'directory';
  else if (searching) {
    if ((screen === 'match' || screen === 'unknown') && result && photo) view = 'result';
    else if (status?.enrolled_count === 0) view = 'noGallery';
    else view = 'searchPhoto';
  } else if (validTarget && enrollScreens.has(screen)) {
    view = (screen === 'camera' || screen === 'review') && consentOK ? 'enrollPhoto' : 'enroll';
  } else if (screen === 'del' && validTarget && person.face_registered) view = 'del';

  function go(destination) {
    if (active.current) return;
    setMessage('');
    setError('');
    setPhoto(null);
    setResult(null);
    setNotice(null);
    setPendingPerson(['enroll', 'del'].includes(destination) && admin ? person?.id : null);
    navigate(destination);
  }
  function select(p) {
    setSelectedId(p.id);
    setPinned(p);
    setMessage('');
    setError('');
  }
  function selectFromDirectory(p) {
    select(p);
    go('empty');
  }
  function checkConsent(checked) {
    setNotice(checked ? { person: person.id, version: status.face_notice_version } : null);
    navigate(checked ? 'enrollYes' : 'enroll');
  }
  function choosePhoto(file) {
    setPhoto(file);
    setResult(null);
    setError('');
    if (view === 'searchPhoto') navigate(file ? 'probe' : 'search');
    else navigate(file ? 'review' : 'camera');
  }

  async function submit(task) {
    if (active.current) return;
    if (task === 'enroll' && (!consentOK || !photo)) return;
    if (task === 'delete' && (!validTarget || !person.face_registered)) return;
    if (task === 'recognize' && !photo) return;
    const controller = new AbortController();
    active.current = controller;
    // 뒤로 가기 등으로 떠난 화면의 응답은 현재 결과에 반영하지 않는다.
    const route = screen;
    const stillHere = () =>
      mounted.current && !controller.signal.aborted && currentScreen.current === route;
    setBusy(true);
    setError('');
    try {
      if (task === 'recognize') {
        const body = new FormData();
        body.append('image', photo, 'query.jpg');
        const response = await api('/face/recognize', {
          method: 'POST',
          body,
          signal: controller.signal,
        });
        if (!stillHere()) return;
        setResult(response);
        navigate(response.matched ? 'match' : 'unknown');
        return;
      }
      const path = '/persons/' + person.id + '/face';
      const options = { method: task === 'delete' ? 'DELETE' : 'POST', signal: controller.signal };
      if (task === 'enroll') {
        const body = new FormData();
        body.append('image', photo, 'face.jpg');
        body.append('consent', 'true');
        body.append('notice_version', notice.version);
        options.body = body;
      }
      await api(path, options);
      if (!mounted.current) return;
      // 저장한 상태를 먼저 보여주고, 이어서 DB의 최신 목록을 다시 읽는다.
      const enrolled = task === 'enroll';
      const updated = { ...person, face_registered: Number(enrolled) };
      setPeople((rows) => rows.map((p) => (p.id === updated.id ? updated : p)));
      setPinned(updated);
      setStatus((previous) => ({
        ...previous,
        enrolled_count: Math.max(
          0,
          previous.enrolled_count + Number(enrolled) - Number(Boolean(person.face_registered))
        ),
      }));
      if (stillHere()) {
        setPhoto(null);
        setNotice(null);
        setPendingPerson(null);
        setMessage(
          enrolled
            ? '얼굴 등록을 완료했습니다. 이제 사진으로 조회할 수 있어요.'
            : '얼굴 특징을 삭제했습니다. 다시 등록할 수 있어요.'
        );
        navigate(enrolled ? 'saved' : 'deleted');
      }
      try {
        await refresh(controller.signal);
      } catch (e) {
        if (!controller.signal.aborted)
          setError('얼굴 정보는 저장됐지만 목록을 다시 불러오지 못했습니다. ' + e.message);
      }
    } catch (e) {
      if (stillHere() && e.name !== 'AbortError') setError(e.message);
    } finally {
      if (active.current === controller) {
        active.current = null;
        if (mounted.current) setBusy(false);
      }
    }
  }
  function nav(destination, label, icon, isActive) {
    return (
      <button
        type="button"
        onClick={() => go(destination)}
        className={'pw-nav-item' + (isActive ? ' active' : '')}
        disabled={busy}
        aria-current={isActive ? 'page' : undefined}
      >
        {icon === 'directory' ? (
          <Icon name="users" size={21} />
        ) : (
          <WorkspaceIcon name={'nav-' + icon + (isActive ? '-active' : '')} />
        )}{' '}
        {label}
      </button>
    );
  }

  const personName = person?.name || '';
  const titles = {
    manage: ['얼굴 관리', '조회에 사용할 참가자를 선택하고 등록 상태를 확인하세요.'],
    directory: ['인물 디렉터리', '이름·학과·역할로 인물 정보를 찾아보세요.'],
    enroll: ['얼굴 등록 동의', '얼굴 특징을 저장하기 전에 참가자에게 아래 내용을 안내하세요.'],
    del: ['등록 얼굴 삭제', '삭제할 대상과 항목을 확인해 주세요.'],
    enrollPhoto: ['얼굴 등록', personName + ' 님의 얼굴을 확인하고 인물 정보에 연결하세요.'],
    searchPhoto: ['얼굴로 인물 조회', '참가자 한 명의 사진으로 등록된 인물을 찾으세요.'],
    noGallery: ['얼굴로 인물 조회', '사진 속 얼굴과 등록된 특징을 비교해 인물 정보를 찾습니다.'],
    result: [
      '인물 조회 결과',
      result?.matched
        ? '등록된 얼굴과 일치하는 인물 정보를 찾았습니다.'
        : '선택한 얼굴로 확인된 등록 인물이 없습니다.',
    ],
  };
  const [title, subtitle] = titles[view];
  useEffect(() => {
    document.title = title + ' · PERSONA';
  }, [title]);
  return (
    <div className="pw-workspace">
      <a
        className="pw-skip"
        href="#pw-main"
        onClick={(e) => {
          e.preventDefault();
          document.getElementById('pw-main')?.focus();
        }}
      >
        본문으로
      </a>
      <aside className="pw-sidebar">
        <img className="pw-brand" src="/persona/brand-light.png" alt="persona." />
        <nav aria-label="주 메뉴">
          <p>워크스페이스</p>
          {admin && nav('empty', '얼굴 관리', 'manage', !searching && !directory)}
          {nav('search', '얼굴로 인물 조회', 'search', searching)}
          {nav('directory', '인물 디렉터리', 'directory', directory)}
        </nav>
        <div className="pw-account">
          <div>
            <strong>{user.username}</strong>
            <small>{admin ? '워크스페이스 관리자' : '조회 전용 계정'}</small>
          </div>
          <button
            onClick={onLogout}
            className="pw-logout"
            aria-label="로그아웃"
            title="로그아웃"
            disabled={busy}
          >
            <WorkspaceIcon name="nav-exit" />
          </button>
        </div>
      </aside>
      <div className="pw-content">
        <header className="pw-top">
          <div>
            워크스페이스 <span aria-hidden="true">›</span>{' '}
            <b>{directory ? '인물 디렉터리' : searching ? '인물 조회' : '얼굴 관리'}</b>
          </div>
          <span className="pw-access">{admin ? '관리자 계정' : '조회 계정'}</span>
        </header>
        <main className="pw-main" id="pw-main" tabIndex="-1">
          <div className="pw-title">
            <h1>{title}</h1>
            <p>{subtitle}</p>
          </div>
          {error && (
            <div className="pw-feedback pw-error" role="alert">
              {error}{' '}
              <button
                className="pw-text"
                disabled={busy}
                onClick={() => setRefreshKey((n) => n + 1)}
              >
                새로고침
              </button>
            </div>
          )}
          {loading ? (
            <p role="status">인물 정보를 불러오는 중…</p>
          ) : !status ? null : (
            <>
              {view === 'manage' && (
                <Manage
                  people={
                    person && !people.some((p) => p.id === person.id) ? [person, ...people] : people
                  }
                  person={person}
                  onSelect={select}
                  busy={busy}
                  message={message}
                  go={go}
                />
              )}
              {view === 'directory' && (
                <PersonDirectory
                  admin={admin}
                  onFace={selectFromDirectory}
                  onChanged={async () => {
                    setPinned(null);
                    await refresh();
                  }}
                />
              )}
              {view === 'enroll' && (
                <Consent
                  person={person}
                  checked={consentOK}
                  onCheck={checkConsent}
                  onNext={() => {
                    if (consentOK) navigate('camera');
                  }}
                  onCancel={() => go('empty')}
                />
              )}
              {(view === 'enrollPhoto' || view === 'searchPhoto') && (
                <PhotoStep
                  key={view}
                  search={view === 'searchPhoto'}
                  person={person}
                  photo={photo}
                  onPhoto={choosePhoto}
                  busy={busy}
                  modelReady={status.model_ready}
                  onSubmit={() => submit(view === 'searchPhoto' ? 'recognize' : 'enroll')}
                  onCancel={() => go('empty')}
                />
              )}
              {view === 'del' && (
                <Deletion
                  person={person}
                  busy={busy}
                  onCancel={() => go('empty')}
                  onDelete={() => submit('delete')}
                />
              )}
              {view === 'noGallery' && <EmptyGallery admin={admin} go={go} />}
              {view === 'result' && (
                <RecognitionResult value={result} photo={photo} onAgain={() => go('search')} />
              )}
            </>
          )}
        </main>
      </div>
    </div>
  );
}
