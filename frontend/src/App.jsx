import React, { useCallback, useEffect, useRef, useState } from 'react';
import { api } from './api.js';
import AccountFlow from './features/account/AccountFlow.jsx';
import FaceWorkspace from './features/faces/FaceWorkspace.jsx';
import Brand from './components/Brand.jsx';

// 주소의 해시로 새로고침과 뒤로 가기를 지원하는 화면 목록.
const publicScreens = new Set(['login', 'signup', 'joined', 'recover', 'mail', 'reset', 'resetDone']);
const workspaceScreens = new Set([
  'empty', 'saved', 'deleted', 'noGallery', 'enroll', 'enrollYes', 'camera',
  'review', 'del', 'search', 'probe', 'match', 'unknown', 'directory',
]);
const viewerScreens = new Set(['directory', 'search', 'probe', 'match', 'unknown', 'noGallery']);
const resetScreens = new Set(['recover', 'mail', 'reset', 'resetDone']);

function locationRoute() {
  const fragment = window.location.hash.slice(1);
  const [name, query] = fragment.split('?');
  if (name === 'reset-password') {
    return { screen: 'reset', token: new URLSearchParams(query).get('token') || '' };
  }
  return { screen: name || 'login', token: '' };
}

function home(user) {
  return user.access_role === 'admin' ? 'empty' : 'search';
}

function allowedScreen(requested, user) {
  if (resetScreens.has(requested)) return requested;
  if (!user) return publicScreens.has(requested) ? requested : 'login';
  if (!user.pledge_accepted) return 'pledge';
  if (!workspaceScreens.has(requested)) return home(user);
  if (user.access_role !== 'admin' && !viewerScreens.has(requested)) return 'search';
  return requested;
}

export default function App() {
  const [route, setRoute] = useState(locationRoute);
  const [user, setUser] = useState(null);
  const [loading, setLoading] = useState(true);
  const [bootError, setBootError] = useState('');
  const [attempt, setAttempt] = useState(0);
  const [message, setMessage] = useState('');
  const logoutPending = useRef(false);

  const navigate = useCallback((screen, { replace = false } = {}) => {
    const url = '#' + screen;
    if (window.location.hash !== url) {
      window.history[replace ? 'replaceState' : 'pushState'](null, '', url);
    }
    setRoute(previous => ({ screen, token: screen === 'reset' ? previous.token : '' }));
    setMessage('');
    window.scrollTo(0, 0);
  }, []);

  useEffect(() => {
    function readLocation() {
      const next = locationRoute();
      // 재설정 토큰을 메모리로 옮기고 브라우저 주소에서 지운다.
      if (window.location.hash.startsWith('#reset-password?')) {
        window.history.replaceState(null, '', '#reset');
      }
      setRoute(previous => ({
        ...next,
        token: next.token || (next.screen === 'reset' ? previous.token : ''),
      }));
      setMessage('');
    }
    readLocation();
    window.addEventListener('hashchange', readLocation);
    return () => window.removeEventListener('hashchange', readLocation);
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    // 화면을 열 때 기존 쿠키로 로그인 세션을 복구한다.
    async function initialize() {
      setBootError('');
      setLoading(true);
      try {
        await api('/auth/csrf', { signal: controller.signal });
        const result = await api('/auth/me', { signal: controller.signal });
        setUser(result.user);
      } catch (failure) {
        if (!controller.signal.aborted && failure.status !== 401) setBootError(failure.message);
      } finally {
        if (!controller.signal.aborted) setLoading(false);
      }
    }
    initialize();
    return () => controller.abort();
  }, [attempt]);

  useEffect(() => {
    function expired() {
      setUser(null);
      navigate('login', { replace: true });
      setMessage('로그인이 만료되었습니다. 다시 로그인해 주세요.');
    }
    function pledgeNeeded() {
      setUser(current => current ? { ...current, pledge_accepted: false } : current);
      navigate('pledge', { replace: true });
    }
    window.addEventListener('auth-required', expired);
    window.addEventListener('pledge-required', pledgeNeeded);
    return () => {
      window.removeEventListener('auth-required', expired);
      window.removeEventListener('pledge-required', pledgeNeeded);
    };
  }, [navigate]);

  const screen = allowedScreen(route.screen, user);
  useEffect(() => {
    // 재설정 완료 후 서버가 기존 세션을 폐기했는지 확인한다.
    if (!user || route.screen !== 'resetDone') return;
    const controller = new AbortController();
    api('/auth/me', { signal: controller.signal }).catch(failure => {
      if (failure.status === 401 && !controller.signal.aborted) setUser(null);
    });
    return () => controller.abort();
  }, [route.screen, user]);
  useEffect(() => {
    if (!loading && !bootError && screen !== route.screen) navigate(screen, { replace: true });
  }, [loading, bootError, screen, route.screen, navigate]);

  function signedIn(account) {
    setUser(account);
    navigate(account.pledge_accepted ? home(account) : 'pledge', { replace: true });
  }

  async function logout() {
    if (logoutPending.current) return;
    logoutPending.current = true;
    try {
      await api('/auth/logout', { method: 'POST' });
      setUser(null);
      navigate('login', { replace: true });
      await api('/auth/csrf');
    } catch (failure) {
      setMessage(failure.message);
    } finally {
      logoutPending.current = false;
    }
  }

  if (loading || bootError) {
    return <main className="loading" role={bootError ? 'alert' : 'status'}>
      <Brand />
      {bootError ? <><p>{bootError}</p><button onClick={() => setAttempt(n => n + 1)}>다시 연결</button></> :
        <><span className="loading-bar" /><p>워크스페이스를 열고 있습니다.</p></>}
    </main>;
  }

  if (publicScreens.has(screen) || screen === 'pledge') {
    return <AccountFlow screen={screen} navigate={navigate} user={user} resetToken={route.token}
      onAccount={signedIn} onLogout={logout} message={message} />;
  }
  return <>
    {message && <p className="notice error" role="alert">{message}</p>}
    <FaceWorkspace key={user.id} user={user} screen={screen} navigate={navigate} onLogout={logout} />
  </>;
}
