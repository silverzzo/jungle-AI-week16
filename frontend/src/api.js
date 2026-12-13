export async function api(path, body) {
  const res = await fetch(`/api${path}`, body && {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  })
  // Flask가 꺼져 있으면 Vite 프록시가 JSON이 아닌 응답을 준다
  const data = await res.json().catch(() => null)
  if (!res.ok || data === null) throw new Error(data?.error ?? '서버에 연결할 수 없습니다.')
  return data
}

export const formatDate = (iso) => new Date(iso).toLocaleDateString('ko-KR')
