import { useState } from 'react'
import { useNavigate } from 'react-router'
import { api } from '../api.js'

export default function PostWrite() {
  const navigate = useNavigate()
  const [form, setForm] = useState({ title: '', author: '', tags: '', body: '' })
  const [error, setError] = useState('')
  const [saving, setSaving] = useState(false)
  const change = (e) => setForm({ ...form, [e.target.name]: e.target.value })

  async function submit(e) {
    e.preventDefault()
    setSaving(true)
    setError('')
    try {
      const post = await api('/posts', { ...form, tags: form.tags.split(',') })
      navigate(`/posts/${post.id}`)
    } catch (err) {
      setError(err.message)
      setSaving(false)
    }
  }

  return (
    <form onSubmit={submit}>
      <h1>글쓰기</h1>
      <label>제목 <input name="title" value={form.title} onChange={change} maxLength={200} required /></label>
      <label>작성자 <input name="author" value={form.author} onChange={change} maxLength={50} required /></label>
      <label>태그 (쉼표로 구분) <input name="tags" value={form.tags} onChange={change} placeholder="C, 포인터" /></label>
      <label>본문 (마크다운) <textarea name="body" value={form.body} onChange={change} maxLength={50000} rows={14} required /></label>
      {error && <p role="alert" className="error">{error}</p>}
      <button disabled={saving}>저장</button>
    </form>
  )
}
