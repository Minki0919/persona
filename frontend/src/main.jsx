// 공통 스타일을 먼저 불러온 뒤 React 앱을 시작한다.
import React from 'react';
import { createRoot } from 'react-dom/client';
import './styles/base.css';
import App from './App.jsx';

createRoot(document.getElementById('root')).render(<App />);
