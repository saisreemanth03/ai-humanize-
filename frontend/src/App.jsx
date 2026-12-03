import { BrowserRouter, Routes, Route, Navigate } from 'react-router-dom';
import { AuthProvider } from './context/AuthContext';
import Home from './pages/Home';
import Login from './pages/Login';
import SignUp from './pages/SignUp';
import OAuthCallback from './pages/OAuthCallback';
import Account from './pages/Account';
import StudioLayout from './layouts/StudioLayout';
import TextStudio from './pages/studio/TextStudio';
import DocumentStudio from './pages/studio/DocumentStudio';
import MediaStudio from './pages/studio/MediaStudio';
import YouTubeStudio from './pages/studio/YouTubeStudio';
import ChatLinkStudio from './pages/studio/ChatLinkStudio';
import './App.css';

export default function App() {
  return (
    <AuthProvider>
      <BrowserRouter>
        <Routes>
          {/* Marketing Landing Page */}
          <Route path="/" element={<Home />} />

          {/* Authentication Pages */}
          <Route path="/login" element={<Login />} />
          <Route path="/signup" element={<SignUp />} />
          <Route path="/oauth/callback" element={<OAuthCallback />} />
          <Route path="/account" element={<Account />} />

          {/* Studio Workspace (Independent layout with no home hero) */}
          <Route path="/studio" element={<StudioLayout />}>
            <Route index element={<Navigate to="/studio/text" replace />} />
            <Route path="text" element={<TextStudio />} />
            <Route path="chat-link" element={<ChatLinkStudio />} />
            <Route path="document" element={<DocumentStudio />} />
            <Route path="media" element={<MediaStudio />} />
            <Route path="youtube" element={<YouTubeStudio />} />
          </Route>

          {/* Fallback route */}
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </BrowserRouter>
    </AuthProvider>
  );
}
