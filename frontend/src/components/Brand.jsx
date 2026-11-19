// 초기 로딩 화면에 표시하는 PERSONA 워드마크.
import React from 'react';

export default function Brand() {
  return (
    <div className="brand">
      <span className="brand-mark" aria-hidden="true"><i /><i /><i /><i /></span>
      <span>persona<span className="brand-dot">.</span></span>
    </div>
  );
}
