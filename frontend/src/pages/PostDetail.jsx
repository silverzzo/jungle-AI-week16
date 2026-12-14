import { useEffect, useState } from 'react'
import Markdown from 'react-markdown'
import { useParams } from 'react-router'
import remarkGfm from 'remark-gfm'
import { api, formatDate } from '../api.js'
import Pending from '../Pending.jsx'
import Tags from '../Tags.jsx'

export default function PostDetail() {
  const { id } = useParams()
  const [post, setPost] = useState(null)
  const [error, setError] = useState('')

  useEffect(() => {
    api(`/posts/${id}`).then(setPost).catch((e) => setError(e.message))
  }, [id])

  if (error) return <p role="alert" className="error">{error}</p>
  if (!post) return <p>불러오는 중…</p>

  const addComment = (comment) =>
    setPost((prev) => ({
      ...prev,
      comments: [...prev.comments, comment],
      pending: prev.pending ?? 'comments',
    }))

  return (
    <>
      <article>
        <h1>{post.title}</h1>
        <div className="meta">
          <span>{post.author}</span>
          <time dateTime={post.created_at}>{formatDate(post.created_at)}</time>
          <Tags tags={post.tags} />
          <Pending value={post.pending} />
        </div>
        <Summary key={id} postId={id} />
        <div className="body">
          <Markdown remarkPlugins={[remarkGfm]}>{post.body}</Markdown>
        </div>
      </article>
      <section>
        <h2>댓글 {post.comments.length}개</h2>
        <ul className="comments">
          {post.comments.map((c, i) => (
            <li key={i}>
              <div className="meta">
                <span>{c.author}</span>
                <time dateTime={c.created_at}>{formatDate(c.created_at)}</time>
              </div>
              <p>{c.body}</p>
            </li>
          ))}
        </ul>
        <CommentForm postId={id} onAdded={addComment} />
      </section>
    </>
  )
}

function Summary({ postId }) {
  const [summary, setSummary] = useState('')
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(false)

  async function summarize() {
    setLoading(true)
    setError('')
    try {
      setSummary((await api(`/posts/${postId}/summary`, {})).summary)
    } catch (err) {
      setError(err.message)
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="summary">
      <button onClick={summarize} disabled={loading}>{loading ? '요약하는 중…' : 'AI 요약'}</button>
      <div aria-live="polite">
        {error && <p className="error">{error}</p>}
        {summary && <Markdown>{summary}</Markdown>}
      </div>
    </div>
  )
}

function CommentForm({ postId, onAdded }) {
  const [author, setAuthor] = useState('')
  const [body, setBody] = useState('')
  const [error, setError] = useState('')
  const [saving, setSaving] = useState(false)

  async function submit(e) {
    e.preventDefault()
    setSaving(true)
    setError('')
    try {
      onAdded(await api(`/posts/${postId}/comments`, { author, body }))
      setBody('')
    } catch (err) {
      setError(err.message)
    } finally {
      setSaving(false)
    }
  }

  return (
    <form onSubmit={submit}>
      <label>작성자 <input value={author} onChange={(e) => setAuthor(e.target.value)} maxLength={50} required /></label>
      <label>댓글 <textarea value={body} onChange={(e) => setBody(e.target.value)} maxLength={2000} rows={3} required /></label>
      {error && <p role="alert" className="error">{error}</p>}
      <button disabled={saving}>댓글 달기</button>
    </form>
  )
}
