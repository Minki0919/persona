// 인물 목록과 양식의 버튼에 사용하는 장식용 아이콘 경로.
import React from 'react';

const paths = {
  camera: <><path d="M4 6h4l2-3h4l2 3h4a1 1 0 0 1 1 1v12a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1V7a1 1 0 0 1 1-1Z" /><circle cx="12" cy="13" r="4" /></>,
  users: <><path d="M16 21v-2a6 6 0 0 0-12 0v2m16 0v-2a6 6 0 0 0-4-5.65" /><circle cx="10" cy="7" r="3.5" /><path d="M16 3.5a3.5 3.5 0 0 1 0 7" /></>,
  search: <><circle cx="10.5" cy="10.5" r="6.5" /><path d="m16 16 4.5 4.5" /></>,
  plus: <path d="M12 5v14M5 12h14" />,
  edit: <><path d="m16 3 5 5-12 12-6 1 1-6Z" /><path d="m13 6 5 5" /></>,
  trash: <><path d="M3 6h18M9 6V3h6v3M5 6l1 15h12l1-15M10 10v7m4-7v7" /></>,
  check: <path d="m5 12 4 4L19 6" />,
};

export default function Icon({ name, size = 20 }) {
  return <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">{paths[name]}</svg>;
}
