import { useEffect, useState } from 'react'
import { Link } from 'react-router'
import { api, formatDate } from '../api.js'
import Pending from '../Pending.jsx'
import Tags from '../Tags.jsx'

export default function PostList() {
  const [posts, setPosts] = useState(null)
  const [error, setError] = useState('')

  useEffect(() => {
    api('/posts').then(setPosts).catch((e) => setError(e.message))
  }, [])

  if (error) return <p role="alert" className="error">{error}</p>
  if (!posts) return <p>불러오는 중…</p>
  if (posts.length === 0) return <p>아직 글이 없습니다. 첫 글을 써 보세요.</p>

  return (
    <>
      <h1>전체 글 {posts.length}개</h1>
      <ul className="posts">
        {posts.map((post) => (
          <li key={post.id}>
            <Link to={`/posts/${post.id}`}>{post.title}</Link>
            <div className="meta">
              <span>{post.author}</span>
              <time dateTime={post.created_at}>{formatDate(post.created_at)}</time>
              <Tags tags={post.tags} />
              <Pending value={post.pending} />
            </div>
          </li>
        ))}
      </ul>
    </>
  )
}
