import { useState } from 'react'

import { Arena } from './arena/Arena'
import type { SessionCreated } from './arena/api'
import { PastSessions } from './report/PastSessions'
import { ReportView } from './report/ReportView'
import { Setup } from './setup/Setup'

function App() {
  const [session, setSession] = useState<SessionCreated | null>(null)
  const [reportId, setReportId] = useState<string | null>(null)

  if (reportId) {
    return (
      <main className="app">
        <ReportView sessionId={reportId} onBack={() => setReportId(null)} />
      </main>
    )
  }

  if (session) {
    return (
      <main className="app">
        <Arena
          sessionId={session.session_id}
          config={session.config}
          onLeave={() => setSession(null)}
          onReport={() => {
            setReportId(session.session_id)
            setSession(null)
          }}
        />
      </main>
    )
  }

  return (
    <main className="app">
      <h1>VoxArena</h1>
      <p>Practise group discussions with AI participants, by voice.</p>
      <Setup onStart={setSession} />
      <PastSessions onOpen={setReportId} />
    </main>
  )
}

export default App
