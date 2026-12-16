import { useState } from 'react'
import { useNavigate } from 'react-router'
import { api } from '../api.js'
import ToolList from '../ToolList.jsx'

export default function PostWrite() {
  const navigate = useNavigate()
  const [form, setForm] = useState({ title: '', author: '', tags: '', body: '' })
  const [error, setError] = useState('')
  const [saving, setSaving] = useState(false)
  const [checked, setChecked] = useState(null)
  const [checkError, setCheckError] = useState('')
  const [checking, setChecking] = useState(false)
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

  async function check() {
    setChecking(true)
    setCheckError('')
    setChecked(null)
    try {
      setChecked(await api('/agent/review', { title: form.title, body: form.body }))
    } catch (err) {
      setCheckError(err.message)
    } finally {
      setChecking(false)
    }
  }

  const tags = form.tags.split(',').map((t) => t.trim()).filter(Boolean)

  return (
    <>
      <form onSubmit={submit}>
        <h1>글쓰기</h1>
        <label>제목 <input name="title" value={form.title} onChange={change} maxLength={200} required /></label>
        <label>작성자 <input name="author" value={form.author} onChange={change} maxLength={50} required /></label>
        <label>태그 (쉼표로 구분) <input name="tags" value={form.tags} onChange={change} placeholder="C, 포인터" /></label>
        <label>본문 (마크다운) <textarea name="body" value={form.body} onChange={change} maxLength={50000} rows={14} required /></label>
        {error && <p role="alert" className="error">{error}</p>}
        <div className="actions">
          <button disabled={saving}>저장</button>
          <button type="button" onClick={check} disabled={checking || !form.title.trim() || !form.body.trim()}>
            {checking ? '점검하는 중…' : 'AI로 점검'}
          </button>
        </div>
        <p className="hint">AI로 점검은 제목과 본문을 쓰면 할 수 있습니다. 글은 저장되지 않으며, AI를 최대 5번 호출합니다.</p>
      </form>
      <div aria-live="polite">
        {checkError && <p className="error">{checkError}</p>}
        {checked && (
          <section>
            {checked.review ? (
              <Review
                {...checked.review}
                form={{ title: form.title, tags }}
                onTitle={(title) => setForm({ ...form, title })}
                onTag={(tag) => setForm({ ...form, tags: [...tags, tag].join(', ') })}
              />
            ) : <p>{checked.message}</p>}
            {checked.stopped === 'limit' && <p>AI 호출 5번을 모두 써서, 그때까지 확인한 내용으로 점검했습니다.</p>}
            <ToolList tools={checked.tools} />
          </section>
        )}
      </div>
    </>
  )
}

function Review({ duplicate, reason, related, title, tags, form, onTitle, onTag }) {
  return (
    <>
      <h2>중복 가능성: {duplicate}</h2>
      <p>{reason}</p>
      <h2>관련 글</h2>
      {related.length === 0 && <p>관련 글이 없습니다.</p>}
      {/* 작성 중인 글이 사라지지 않게 새 탭에서 연다 */}
      <ul>{related.map((p) => <li key={p.id}><a href={`/posts/${p.id}`} target="_blank" rel="noreferrer">{p.title}</a></li>)}</ul>
      <h2>추천 제목</h2>
      <p>{title}</p>
      <button type="button" onClick={() => onTitle(title)} disabled={form.title === title}>제목에 적용</button>
      <h2>추천 태그</h2>
      {tags.length === 0 && <p>추천할 태그가 없습니다.</p>}
      <div className="actions">
        {tags.map((t) => (
          <button key={t.name} type="button" onClick={() => onTag(t.name)} disabled={form.tags.includes(t.name)}>
            + {t.name}{t.new && ' (새 태그)'}
          </button>
        ))}
      </div>
    </>
  )
}
