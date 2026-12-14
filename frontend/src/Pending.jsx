const LABELS = { body: 'AI 답변 반영 대기', comments: '새 댓글 반영 대기' }

export default function Pending({ value }) {
  return value && <span className="pending">{LABELS[value]}</span>
}
