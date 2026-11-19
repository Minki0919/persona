// 같은 주소의 Flask API에 JSON이나 사진 multipart 요청을 전달한다.
let csrfToken = '';
let noticeVersion = '';

class ApiError extends Error {
  constructor(message, status) {
    super(message);
    this.status = status;
  }
}

export function getNoticeVersion() {
  return noticeVersion;
}

// 쿠키는 브라우저가 관리한다. 요청에 넣을 CSRF 토큰만 메모리에 둔다.
export async function api(path, { method = 'GET', body, signal } = {}) {
  const headers = new Headers();
  if (method !== 'GET') headers.set('X-CSRF-Token', csrfToken);
  const multipart = body instanceof FormData;
  if (body !== undefined && !multipart) headers.set('Content-Type', 'application/json');

  let response;
  try {
    response = await fetch('/api' + path, {
      method,
      headers,
      body: body === undefined ? undefined : multipart ? body : JSON.stringify(body),
      credentials: 'same-origin',
      signal,
    });
  } catch (error) {
    if (error.name === 'AbortError') throw error;
    throw new ApiError('서버에 연결하지 못했습니다. 백엔드 실행 상태를 확인하세요.', 0);
  }

  const data = await response.json().catch((error) => {
    if (error.name === 'AbortError') throw error;
    return null;
  });
  if (data?.csrf_token) csrfToken = data.csrf_token;
  if (path === '/auth/csrf' && data?.notice_version) noticeVersion = data.notice_version;
  if (response.status === 403 && data?.code === 'csrf_invalid') {
    await api('/auth/csrf', { signal });
    // 토큰만 갱신해 같은 변경 요청이 자동으로 두 번 전송되지 않게 한다.
    throw new ApiError('보안 토큰을 갱신했습니다. 작업을 다시 시도하세요.', 403);
  }
  if (response.status === 403 && data?.code === 'pledge_required') {
    window.dispatchEvent(new Event('pledge-required'));
  }
  if (response.status === 401 && path !== '/auth/login' && path !== '/auth/me') {
    window.dispatchEvent(new Event('auth-required'));
  }
  if (!response.ok) {
    throw new ApiError(data?.error || `요청을 처리하지 못했습니다. (${response.status})`, response.status);
  }
  if (data === null) throw new ApiError('서버 응답 형식을 확인하세요.', response.status);
  return data;
}
