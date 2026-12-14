import { useState } from 'react'
import Markdown from 'react-markdown'
import remarkGfm from 'remark-gfm'
import { api } from '../api.js'

export default function Ask() {
  const [question, setQuestion] = useState('')
  const [result, setResult] = useState(null)
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(false)

  async function submit(e) {
    e.preventDefault()
    setLoading(true)
    setError('')
    setResult(null)
    try {
      setResult(await api('/rag/ask', { question }))
    } catch (err) {
      setError(err.message)
    } finally {
      setLoading(false)
    }
  }

  return (
    <>
      <form onSubmit={submit}>
        <h1>AI 도우미</h1>
        <label>질문 <textarea value={question} onChange={(e) => setQuestion(e.target.value)} maxLength={500} rows={3} required /></label>
        <p className="hint">게시판 글에서 근거를 찾아 답합니다. ‘반영 대기’ 표시가 있는 글과 댓글은 아직 답변에 쓰이지 않습니다.</p>
        <button disabled={loading}>{loading ? '답변을 만드는 중…' : '질문하기'}</button>
      </form>
      <div aria-live="polite">
        {error && <p className="error">{error}</p>}
        {result && <Answer {...result} />}
      </div>
    </>
  )
}

function Answer({ answer, cited, sources }) {
  const urls = new Map(sources.flatMap((s) => s.numbers.map((n) => [String(n), `/posts/${s.id}`])))
  const linked = answer.replace(/\[자료 (\d+)\]/g, (_, n) => `[\\[${n}\\]](${urls.get(n)})`)
  const allowed = new Set(urls.values())

  // 서버가 확인한 출처만 링크로 만든다. LLM이 직접 쓴 링크는 글자만 남긴다
  const SourceLink = ({ href, children }) =>
    allowed.has(href) ? <a href={href} target="_blank">{children}</a> : children

  return (
    <section>
      <h2>답변</h2>
      <div className="body">
        <Markdown remarkPlugins={[remarkGfm]} components={{ a: SourceLink }} disallowedElements={['img']}>{linked}</Markdown>
      </div>
      <h2>{cited || sources.length === 0 ? '참고 게시글' : '검색된 글'}</h2>
      {sources.length === 0 && <p>관련 글이 없습니다.</p>}
      {!cited && sources.length > 0 && <p>AI에 보낸 글입니다. 답변의 어느 문장에 쓰였는지는 확인되지 않았습니다.</p>}
      <ul className="posts">
        {sources.map((s) => (
          <li key={s.id}>
            {cited && s.numbers.map((n) => `[${n}]`).join('') + ' '}<a href={`/posts/${s.id}`} target="_blank">{s.title}</a>
            <div className="meta">
              <span>ID {s.id}</span>
              <span>질문과의 유사도 {s.score.toFixed(3)}</span>
            </div>
          </li>
        ))}
      </ul>
      {sources.length > 0 && <p className="hint">유사도는 질문과 글의 의미가 가까운 정도이며, 답이 맞을 확률이 아닙니다.</p>}
    </section>
  )
}
