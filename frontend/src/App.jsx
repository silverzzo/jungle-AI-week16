import { BrowserRouter, Link, Route, Routes } from 'react-router'
import Agent from './pages/Agent.jsx'
import Ask from './pages/Ask.jsx'
import PostDetail from './pages/PostDetail.jsx'
import PostList from './pages/PostList.jsx'
import PostWrite from './pages/PostWrite.jsx'

export default function App() {
  return (
    <BrowserRouter>
      <header>
        <Link to="/" className="logo">정글 학습 게시판</Link>
        <nav>
          <Link to="/ask">AI 도우미</Link>
          <Link to="/agent">AI Agent</Link>
          <Link to="/write" className="button">글쓰기</Link>
        </nav>
      </header>
      <main>
        <Routes>
          <Route path="/" element={<PostList />} />
          <Route path="/posts/:id" element={<PostDetail />} />
          <Route path="/ask" element={<Ask />} />
          <Route path="/agent" element={<Agent />} />
          <Route path="/write" element={<PostWrite />} />
          <Route path="*" element={<p>없는 페이지입니다.</p>} />
        </Routes>
      </main>
    </BrowserRouter>
  )
}
