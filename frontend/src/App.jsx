import { useState, useEffect } from 'react'
import ChatPage from './pages/ChatPage'
import { LoginPage } from './components/auth/LoginPage'
import { getMe } from './lib/api'

function App() {
  const [user, setUser] = useState(null)
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    // Check if already authenticated via cookie
    getMe()
      .then((u) => setUser(u))
      .catch(() => setUser(null))
      .finally(() => setLoading(false))
  }, [])

  if (loading) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-gray-50 dark:bg-gray-900">
        <p className="text-gray-500">Loading...</p>
      </div>
    )
  }

  if (!user) {
    return <LoginPage onAuth={(res) => setUser({ user_id: res.user_id, email: res.email, full_name: res.full_name })} />
  }

  return <ChatPage user={user} onLogout={() => setUser(null)} />
}

export default App
