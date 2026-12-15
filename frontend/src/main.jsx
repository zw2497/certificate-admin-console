import React from 'react';
import { createRoot } from 'react-dom/client';

function App() {
  return (
    <main>
      <h1>Certificate Admin Console</h1>
      <p>The application scaffold is running. Certificate workflows are pending.</p>
    </main>
  );
}

createRoot(document.getElementById('root')).render(<App />);
