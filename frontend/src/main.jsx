import { StrictMode } from 'react';
import { createRoot } from 'react-dom/client';
import App from './App.jsx';
import './styles/genco-theme.css';
import './styles/tokens.css';
import './styles/base.css';
import './styles/shell.css';
import './styles/views.css';
import './styles/flow.css';
import './styles/review.css';
import './styles/export.css';
import './styles/fonts.css';
import './styles/login-blueprint.css';

// Pages build: load the chart chunk at start, so an open tab never needs it after an update (spec 4.6).
if (import.meta.env.MODE === 'pages') import('./components/StrategyPie.jsx');

createRoot(document.getElementById('root')).render(
  <StrictMode>
    <App />
  </StrictMode>,
);
