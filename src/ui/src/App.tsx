import { useEffect, useState } from 'react'

type BackendStatus = 'checking' | 'ok' | 'unreachable'

function App() {
  const [status, setStatus] = useState<BackendStatus>('checking')

  useEffect(() => {
    fetch('/health')
      .then((res) => setStatus(res.ok ? 'ok' : 'unreachable'))
      .catch(() => setStatus('unreachable'))
  }, [])

  return (
    <main className="app">
      <h1>VoxArena</h1>
      <p>Practise group discussions with AI participants, by voice.</p>
      <p className={`status status-${status}`}>Backend: {status}</p>
    </main>
  )
}

export default App
