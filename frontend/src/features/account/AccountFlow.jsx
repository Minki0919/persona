// 로그인부터 재설정·서약까지 공통 계정 화면과 양식을 렌더링한다.
import React, { useEffect, useRef, useState } from 'react';
import { api } from '../../api.js';
import './account.css';

const ASSETS = '/persona/';
const pledgeItems = [
  ['조회 목적', '참가자가 동의한 수업 실습에서만 인물 정보를 조회합니다.'],
  ['사진 사용', '촬영 또는 업로드 전에 당사자에게 조회 목적을 알리고 동의를 받습니다.'],
  ['정보 취급', '조회한 개인정보를 외부에 공유하거나 다른 용도로 사용하지 않습니다.'],
];

function BrandPanel() {
  return (
    <aside className="account-brand" aria-label="PERSONA">
      <div className="account-brand-inner">
        <img className="account-logo" src={ASSETS + 'brand-light.png'} width="183" height="51" alt="PERSONA" />
        <div className="account-brand-intro">
          <h2>얼굴로 찾는<br />인물 디렉터리</h2>
          <p>등록한 얼굴과 인물 정보를 한곳에서 관리하세요.</p>
        </div>
        <img className="account-scan" src={ASSETS + 'face-scan.svg'} width="420" height="300" alt="" />
        <footer><strong>PERSONA</strong><span>인물 관리 워크스페이스</span></footer>
      </div>
    </aside>
  );
}

function Intro({ title, description, icon }) {
  return (
    <header className="account-intro">
      {icon && <span className="account-status-icon"><img src={ASSETS + icon} width="24" height="24" alt="" /></span>}
      <h1 tabIndex={-1}>{title}</h1>
      <p>{description}</p>
    </header>
  );
}

function Field({ label, ...inputProps }) {
  return <label className="account-field"><span>{label}</span><input required {...inputProps} /></label>;
}

function LinkButton({ children, onClick, disabled }) {
  return <button className="account-link" type="button" onClick={onClick} disabled={disabled}>{children}</button>;
}

function Submit({ children, busy, disabled = false }) {
  return <button className="account-primary" type="submit" disabled={busy || disabled} aria-busy={busy}>{busy ? '처리 중…' : children}</button>;
}

function newPassword(data) {
  const password = data.get('password');
  if (password !== data.get('confirmation')) throw new Error('입력한 두 비밀번호가 서로 다릅니다.');
  return password;
}

function PasswordFields() {
  return (
    <>
      <Field name="password" type="password" label="새 비밀번호" placeholder="12자 이상 입력하세요" autoComplete="new-password" minLength={12} maxLength={256} />
      <Field name="confirmation" type="password" label="새 비밀번호 확인" placeholder="새 비밀번호를 한 번 더 입력하세요" autoComplete="new-password" minLength={12} maxLength={256} />
    </>
  );
}

async function postAuth(path, body) {
  // 로그인 등 계정 변경 요청 전에 현재 세션의 CSRF 토큰을 받는다.
  await api('/auth/csrf');
  return api('/auth/' + path, { method: 'POST', body });
}

const DELIVERY_KEY = 'persona.reset.delivery';

function rememberDelivery(info) {
  // 새로고침에 대비해 메일 안내 문구와 채널만 브라우저에 남긴다.
  try { sessionStorage.setItem(DELIVERY_KEY, JSON.stringify(info)); } catch { /* 저장소를 사용할 수 없으면 현재 화면에서만 표시한다. */ }
}

function lastDelivery() {
  try { return JSON.parse(sessionStorage.getItem(DELIVERY_KEY)) || {}; } catch { return {}; }
}

export default function AccountFlow({ screen = 'login', navigate, user, onAccount, onLogout, message, resetToken }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [accepted, setAccepted] = useState(false);
  const [delivery, setDelivery] = useState(lastDelivery);
  const section = useRef(null);
  const mounted = useRef(true);
  const pending = useRef(false);
  const activeScreen = useRef(screen);
  activeScreen.current = screen;

  useEffect(() => {
    mounted.current = true;
    return () => { mounted.current = false; };
  }, []);

  useEffect(() => {
    setError('');
    setAccepted(false);
    const heading = section.current?.querySelector('h1');
    heading?.focus({ preventScroll: true });
    document.title = (heading?.textContent || '계정') + ' · PERSONA';
  }, [screen]);

  const move = (next) => () => navigate(next);

  async function submit(event, action) {
    event.preventDefault();
    if (pending.current) return;
    const form = new FormData(event.currentTarget);
    // 응답을 기다리는 동안 뒤로 갔다면 현재 화면의 상태나 이동 경로를 바꾸지 않는다.
    const submittedScreen = screen;
    pending.current = true;
    setBusy(true);
    setError('');
    try {
      const after = await action(form);
      if (mounted.current && activeScreen.current === submittedScreen) after?.();
    } catch (failure) {
      if (mounted.current && activeScreen.current === submittedScreen) setError(failure.message);
    } finally {
      pending.current = false;
      if (mounted.current) setBusy(false);
    }
  }

  let content;
  const displayedError = error || message;
  const feedback = displayedError && <p className="account-error" role="alert">{displayedError}</p>;
  const back = <div className="account-back"><LinkButton disabled={busy} onClick={move('login')}>로그인으로 돌아가기</LinkButton></div>;
  if (screen === 'signup') {
    content = <>
      <Intro title="회원가입" description="인물 조회에 사용할 계정을 만들어 주세요." />
      <form onSubmit={(e) => submit(e, async (data) => {
        await postAuth('signup', { username: data.get('username').trim(), email: data.get('email').trim(), password: newPassword(data) });
        return move('joined');
      })}>
        <Field name="username" label="아이디" placeholder="영문 또는 숫자 3자 이상" autoComplete="username" minLength={3} maxLength={64} />
        <Field name="email" type="email" label="복구 이메일" placeholder="name@example.com" autoComplete="email" maxLength={254} />
        <Field name="password" type="password" label="비밀번호" placeholder="12자 이상 입력하세요" autoComplete="new-password" minLength={12} maxLength={256} />
        <Field name="confirmation" type="password" label="비밀번호 확인" placeholder="비밀번호를 한 번 더 입력하세요" autoComplete="new-password" minLength={12} maxLength={256} />
        {feedback}<Submit busy={busy}>계정 만들기</Submit>
      </form>{back}
    </>;
  } else if (screen === 'joined' || screen === 'resetDone') {
    const joined = screen === 'joined';
    content = <>
      <Intro title={joined ? '가입이 완료됐어요' : '비밀번호를 변경했어요'} description={joined ? <>가입한 계정으로 인물 정보를 조회할 수 있어요.<br />얼굴 등록과 삭제는 관리자가 담당합니다.</> : '새 비밀번호로 로그인해 주세요.'} icon="account-check.svg" />
      <button type="button" className="account-primary" onClick={move('login')}>로그인으로</button>
    </>;
  } else if (screen === 'recover') {
    content = <>
      <Intro title="비밀번호 찾기" description="가입할 때 등록한 이메일로 재설정 링크를 보냅니다." />
      <form onSubmit={(e) => submit(e, async (data) => {
        const result = await postAuth('password/forgot', { email: data.get('email').trim() });
        const info = { local: result.delivery === 'local', message: result.message || '' };
        return () => { rememberDelivery(info); setDelivery(info); navigate('mail'); };
      })}>
        <Field name="email" type="email" label="복구 이메일" placeholder="name@example.com" autoComplete="email" maxLength={254} />
        {feedback}<Submit busy={busy}>재설정 메일 요청</Submit>
      </form>{back}
    </>;
  } else if (screen === 'mail') {
    content = <>
      <Intro title={delivery.local ? '로컬 메일함을 확인해 주세요' : '메일함을 확인해 주세요'} description={delivery.message || '입력한 이메일에 연결된 계정이 있으면 재설정 링크를 보냈어요.'} icon="account-mail.svg" />
      <section className="account-mail-guide" aria-label="비밀번호 재설정 안내">
        <small>{delivery.local ? '이 PC의 개발용 메일함' : '받은 메일함'}</small>
        <h2>PERSONA 비밀번호 재설정</h2>
        <p>{delivery.local ? '로컬 메일함의 최신 메일을 열고 재설정 링크를 선택하세요.' : '메일을 열고 본인에게 발송된 재설정 링크를 선택하세요.'}</p>
        {delivery.local && <code>{'%USERPROFILE%\\.face-web-tools\\recovery-mail'}</code>}
      </section>
      <div className="account-dual-links"><LinkButton onClick={move('recover')}>이메일 다시 입력</LinkButton><LinkButton onClick={move('login')}>로그인으로</LinkButton></div>
    </>;
  } else if (screen === 'reset') {
    const hasToken = typeof resetToken === 'string' && resetToken.length > 0;
    content = <>
      <Intro title="새 비밀번호 설정" description={hasToken ? '다음 로그인에 사용할 비밀번호를 입력하세요.' : '메일에 있는 재설정 링크를 열거나 새 링크를 요청하세요.'} />
      {hasToken && <form onSubmit={(e) => submit(e, async (data) => {
        await postAuth('password/reset', { token: resetToken, password: newPassword(data) });
        return move('resetDone');
      })}>
        <PasswordFields />{feedback}<Submit busy={busy}>비밀번호 변경</Submit>
      </form>}
      {(!hasToken || error) && <div className="account-back"><LinkButton disabled={busy} onClick={move('recover')}>재설정 링크 다시 요청</LinkButton></div>}{back}
    </>;
  } else if (screen === 'pledge') {
    content = <>
      <Intro title="워크스페이스 이용 서약" description="처음 로그인할 때 아래 내용을 확인해 주세요." />
      <form onSubmit={(e) => submit(e, async () => {
        if (!accepted) throw new Error('이용 서약을 확인해 주세요.');
        const result = await postAuth('pledge', { accepted: true, pledge_version: user?.pledge_version });
        return () => onAccount(result.user);
      })}>
        <dl className="account-pledge-terms">{pledgeItems.map(([term, detail]) => <div key={term}><dt>{term}</dt><dd>{detail}</dd></div>)}</dl>
        <label className={'account-pledge-check' + (accepted ? ' checked' : '')}>
          <input name="pledge" type="checkbox" checked={accepted} required disabled={busy} onChange={(e) => setAccepted(e.target.checked)} />
          <span>위 내용을 읽고 서약합니다.</span>
        </label>
        {feedback}<Submit busy={busy} disabled={!accepted}>워크스페이스 열기</Submit>
      </form>
      <div className="account-back"><LinkButton disabled={busy} onClick={onLogout}>로그인으로 돌아가기</LinkButton></div>
    </>;
  } else {
    content = <>
      <Intro title="로그인" description="계정으로 로그인해 인물 디렉터리를 열어 보세요." />
      <form onSubmit={(e) => submit(e, async (data) => {
        const result = await postAuth('login', { username: data.get('username').trim(), password: data.get('password') });
        return () => onAccount(result.user);
      })}>
        <Field name="username" label="아이디" placeholder="아이디를 입력하세요" autoComplete="username" maxLength={64} />
        <Field name="password" type="password" label="비밀번호" placeholder="비밀번호를 입력하세요" autoComplete="current-password" maxLength={256} />
        <div className="account-recover-link"><LinkButton disabled={busy} onClick={move('recover')}>비밀번호 찾기</LinkButton></div>
        {feedback}<Submit busy={busy}>로그인</Submit>
      </form>
      <div className="account-signup-link">처음 방문하셨나요?<LinkButton disabled={busy} onClick={move('signup')}>회원가입</LinkButton></div>
    </>;
  }

  return (
    <main className={'account-flow account-flow--' + screen}>
      <BrandPanel />
      <section className="account-pane" aria-label="계정" ref={section}>
        <div className="account-mobile-brand"><img src={ASSETS + 'brand-light.png'} width="183" height="51" alt="PERSONA" /></div>
        <div className="account-content" key={screen}>{content}</div>
      </section>
    </main>
  );
}
