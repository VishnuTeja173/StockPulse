import { useState } from "react"
import { Link } from "react-router-dom"
import { useAuth } from "../../lib/authContext"
import { Button, Field, Input, Notice } from "../../ui"
import AuthLayout from "./AuthLayout"

export default function Login() {
  const { login } = useAuth()
  const [email, setEmail] = useState("")
  const [password, setPassword] = useState("")
  const [error, setError] = useState("")
  const [busy, setBusy] = useState(false)

  const submit = async (e) => {
    e.preventDefault()
    setError("")
    setBusy(true)
    try { await login(email.trim(), password) } catch (err) { setError(err.message) } finally { setBusy(false) }
  }

  return (
    <AuthLayout title="Welcome back" subtitle="Sign in to your StockPulse workspace"
      footer={<>New here? <Link to="/register" className="text-accent hover:underline">Create an account</Link></>}>
      <form onSubmit={submit} className="space-y-4">
        {error && <Notice tone="down">{error}</Notice>}
        <Field label="Email"><Input type="email" autoComplete="email" required value={email} onChange={(e) => setEmail(e.target.value)} /></Field>
        <Field label="Password"><Input type="password" autoComplete="current-password" required value={password} onChange={(e) => setPassword(e.target.value)} /></Field>
        <Button type="submit" variant="primary" className="w-full" loading={busy}>Sign in</Button>
      </form>
    </AuthLayout>
  )
}
