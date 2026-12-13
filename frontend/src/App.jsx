import { BrowserRouter, Link, Route, Routes } from 'react-router'
import PostDetail from './pages/PostDetail.jsx'
import PostList from './pages/PostList.jsx'
import PostWrite from './pages/PostWrite.jsx'

export default function App() {
  return (
    <BrowserRouter>
      <header>
        <Link to="/" className="logo">정글 학습 게시판</Link>
        <Link to="/write" className="button">글쓰기</Link>
      </header>
      <main>
        <Routes>
          <Route path="/" element={<PostList />} />
          <Route path="/posts/:id" element={<PostDetail />} />
          <Route path="/write" element={<PostWrite />} />
          <Route path="*" element={<p>없는 페이지입니다.</p>} />
        </Routes>
      </main>
    </BrowserRouter>
  )
}
