export default function ToolList({ tools }) {
  return (
    <>
      <h2>사용한 도구 {tools.length}개</h2>
      {tools.length === 0 && <p>도구를 쓰지 않은 답변입니다. 게시판 내용을 확인하지 않았습니다.</p>}
      <ol className="tools">
        {tools.map((t, i) => (
          <li key={i}>
            <code>{t.name} {JSON.stringify(t.arguments)}</code>
            <div className="meta"><span>{t.ok ? '성공' : '실패'}</span><span>{t.ms}ms</span></div>
            {t.notice && <p>{t.notice}</p>}
            {!t.ok && <p className="error">{t.error}</p>}
          </li>
        ))}
      </ol>
    </>
  )
}
