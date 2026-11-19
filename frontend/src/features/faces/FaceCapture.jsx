// 카메라 한 프레임을 촬영하거나 로컬 이미지 한 장을 선택한다.
import React, { useEffect, useRef, useState } from 'react';
import { preparePhoto } from './preparePhoto.js';

export default function FaceCapture({ onChange, busy }) {
  const video = useRef(null);
  const stream = useRef(null);
  const generation = useRef(0);
  const [starting, setStarting] = useState(false);
  const [reading, setReading] = useState(false);
  const [camera, setCamera] = useState(false);
  const [error, setError] = useState('');

  function stop() {
    // 대기 중인 카메라·사진 처리 결과도 함께 무효화한다.
    generation.current += 1;
    stream.current?.getTracks().forEach((track) => track.stop());
    stream.current = null;
    if (video.current) video.current.srcObject = null;
    setStarting(false);
    setReading(false);
    setCamera(false);
  }

  useEffect(() => () => {
    generation.current += 1;
    stream.current?.getTracks().forEach((track) => track.stop());
  }, []);

  async function start() {
    if (starting || reading || busy) return;
    setError('');
    if (!navigator.mediaDevices?.getUserMedia) {
      setError('이 브라우저에서는 카메라를 사용할 수 없습니다. 사진을 선택해 주세요.');
      return;
    }
    const current = ++generation.current;
    setStarting(true);
    try {
      const media = await navigator.mediaDevices.getUserMedia({ video: { facingMode: 'user', width: { ideal: 1280 }, height: { ideal: 720 } }, audio: false });
      if (current !== generation.current) { media.getTracks().forEach((track) => track.stop()); return; }
      stream.current = media;
      video.current.srcObject = media;
      await video.current.play();
      if (current !== generation.current) return;
      setCamera(true);
    } catch (failure) {
      if (current !== generation.current) return;
      stop();
      setError(failure.name === 'NotAllowedError' ? '카메라 사용 권한을 허용하거나 사진 파일을 선택해 주세요.' : '카메라를 열지 못했습니다. 다른 앱의 카메라 사용 여부를 확인하세요.');
    } finally {
      if (current === generation.current) setStarting(false);
    }
  }

  function capture() {
    if (!video.current?.videoWidth || busy) return;
    const current = generation.current;
    const canvas = document.createElement('canvas');
    canvas.width = video.current.videoWidth;
    canvas.height = video.current.videoHeight;
    canvas.getContext('2d').drawImage(video.current, 0, 0);
    canvas.toBlob((blob) => {
      if (current !== generation.current) return;
      if (blob) { onChange(blob); stop(); }
      else setError('촬영에 실패했습니다. 다시 시도해 주세요.');
    }, 'image/jpeg', 0.92);
  }

  async function upload(event) {
    const file = event.target.files?.[0];
    // 같은 파일을 다시 골라도 change 이벤트를 받도록 입력값을 비운다.
    event.target.value = '';
    if (!file || busy) return;
    stop();
    const current = generation.current;
    setError('');
    setReading(true);
    try {
      const prepared = await preparePhoto(file);
      if (current === generation.current) onChange(prepared);
    } catch (failure) {
      if (current === generation.current) {
        setError(failure instanceof Error && failure.name === 'Error'
          ? failure.message
          : '사진 파일을 읽지 못했습니다. 이 PC에서 사진이 열리는지 확인한 뒤 다시 선택해 주세요.');
      }
    } finally {
      if (current === generation.current) setReading(false);
    }
  }

  return (
    <div className="face-capture">
      <div className="face-preview">
        <video
          ref={video}
          autoPlay
          playsInline
          muted
          hidden={!camera && !starting}
          aria-label="촬영할 얼굴 미리보기"
        />
        {!camera && !starting && <div className="face-placeholder"><span className="camera-idle">카메라 대기</span></div>}
        {starting && <span className="camera-starting" role="status">카메라를 연결하고 있습니다…</span>}
      </div>
      <div className="face-capture-actions">
        {camera ? (
          <>
            <button type="button" disabled={busy} onClick={capture}>촬영</button>
            <button type="button" className="secondary" disabled={busy} onClick={stop}>카메라 끄기</button>
          </>
        ) : (
          <button type="button" className="secondary" disabled={busy || starting || reading} onClick={start}>
            카메라 켜기
          </button>
        )}
        {starting && <button type="button" className="secondary" onClick={stop}>연결 취소</button>}
        <label className={'file-button' + (busy ? ' disabled' : '')}>
          사진 선택
          <input
            type="file"
            accept=".jpg,.jpeg,.jfif,.png,.webp,image/jpeg,image/png,image/webp"
            onChange={upload}
            disabled={busy}
          />
        </label>
      </div>
      {reading && <p className="face-help" role="status">사진을 여는 중입니다…</p>}
      {error && <p className="notice error" role="alert">{error}</p>}
      <p className="face-help">JPG · PNG · WebP 사진을 선택하세요. 큰 사진은 자동으로 줄이며 원본은 서버에 보관하지 않습니다.</p>
    </div>
  );
}
