import { useState } from "react"
import { Link } from "react-router-dom"
import { useAuth } from "../../lib/authContext"
import { Button, Field, Input, Notice } from "../../ui"
import AuthLayout from "./AuthLayout"

export default function Register() {
  const { register } = useAuth()
  const [form, setForm] = useState({ name: "", email: "", password: "", confirm: "" })
  const [error, setError] = useState("")
  const [busy, setBusy] = useState(false)
  const set = (k) => (e) => setForm((f) => ({ ...f, [k]: e.target.value }))

  const submit = async (e) => {
    e.preventDefault()
    setError("")
    if (form.password.length < 8) return setError("Use at least 8 characters for the password.")
    if (form.password !== form.confirm) return setError("The passwords don't match.")
    setBusy(true)
    try { await register(form.email.trim(), form.password, form.name.trim()) } catch (err) { setError(err.message) } finally { setBusy(false) }
  }

  return (
    <AuthLayout title="Create your account" subtitle="Portfolio, research and paper trading for NSE"
      footer={<>Already have an account? <Link to="/login" className="text-accent hover:underline">Sign in</Link></>}>
      <form onSubmit={submit} className="space-y-4">
        {error && <Notice tone="down">{error}</Notice>}
        <Field label="Name (optional)"><Input value={form.name} onChange={set("name")} autoComplete="name" /></Field>
        <Field label="Email"><Input type="email" required value={form.email} onChange={set("email")} autoComplete="email" /></Field>
        <Field label="Password" hint="At least 8 characters"><Input type="password" required value={form.password} onChange={set("password")} autoComplete="new-password" /></Field>
        <Field label="Confirm password"><Input type="password" required value={form.confirm} onChange={set("confirm")} autoComplete="new-password" /></Field>
        <Button type="submit" variant="primary" className="w-full" loading={busy}>Create account</Button>
      </form>
    </AuthLayout>
  )
}
