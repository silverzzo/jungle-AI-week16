import { useState } from 'react'
import Markdown from 'react-markdown'
import remarkGfm from 'remark-gfm'
import { api } from '../api.js'
import ToolList from '../ToolList.jsx'

export default function Agent() {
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
      setResult(await api('/agent/run', { question }))
    } catch (err) {
      setError(err.message)
    } finally {
      setLoading(false)
    }
  }

  return (
    <>
      <form onSubmit={submit}>
        <h1>AI Agent</h1>
        <label>요청 <textarea value={question} onChange={(e) => setQuestion(e.target.value)} maxLength={2000} rows={3} required /></label>
        <p className="hint">질문 답변, 글 요약, 태그 추천, 중복 확인을 할 수 있습니다. 중복 확인은 제목과 본문을 함께 적어 주세요. AI가 필요한 도구를 골라 쓰며, 요청 한 번에 AI를 최대 5번 호출합니다.</p>
        <button disabled={loading}>{loading ? '실행하는 중…' : '실행하기'}</button>
      </form>
      <div aria-live="polite">
        {error && <p className="error">{error}</p>}
        {result && <Result {...result} />}
      </div>
    </>
  )
}

// LLM이 쓴 링크는 확인되지 않은 주소라 글자만 남긴다
const TextOnly = ({ children }) => children

function Result({ answer, type, tools, stopped }) {
  return (
    <section>
      <h2>답변</h2>
      <div className="meta"><span>요청 유형: {type}</span></div>
      {stopped === 'limit' && <p>AI 호출 5번을 모두 써서, 그때까지 찾은 내용으로 답했습니다.</p>}
      <div className="body">
        <Markdown remarkPlugins={[remarkGfm]} components={{ a: TextOnly }} disallowedElements={['img']}>{answer}</Markdown>
      </div>
      <ToolList tools={tools} />
    </section>
  )
}
