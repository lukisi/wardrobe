import { BrowserRouter, Routes, Route, Navigate } from 'react-router-dom';
import { Box } from '@mui/material';
import Navbar from './components/layout/Navbar';
import ServerWakeBanner from './components/layout/ServerWakeBanner';
import ProtectedRoute from './components/ProtectedRoute';
import Login from './pages/Login';
import Home from './pages/Home';
import Costumi from './pages/Costumi';
import Guida from './pages/Guida';
import Prenotazioni from './pages/Prenotazioni';
import Liste from './pages/Liste';
import ListaEditor from './pages/ListaEditor';
import Utenti from './pages/Utenti';
import NotFound from './pages/NotFound';

function App() {
  return (
    <BrowserRouter>
      <Box sx={{ minHeight: '100vh', bgcolor: 'background.default' }}>
        <Navbar />
        <ServerWakeBanner />
        <Routes>
          <Route path="/login" element={<Login />} />
          <Route
            path="/"
            element={
              <ProtectedRoute>
                <Home />
              </ProtectedRoute>
            }
          />
          <Route
            path="/costumi"
            element={
              <ProtectedRoute>
                <Costumi />
              </ProtectedRoute>
            }
          />
          <Route
            path="/prenotazioni"
            element={
              <ProtectedRoute>
                <Prenotazioni />
              </ProtectedRoute>
            }
          />
          <Route
            path="/liste"
            element={
              <ProtectedRoute>
                <Liste />
              </ProtectedRoute>
            }
          />
          <Route
            path="/liste/nuova"
            element={
              <ProtectedRoute>
                <ListaEditor />
              </ProtectedRoute>
            }
          />
          <Route
            path="/liste/:id"
            element={
              <ProtectedRoute>
                <ListaEditor />
              </ProtectedRoute>
            }
          />
          <Route
            path="/guida"
            element={
              <ProtectedRoute>
                <Guida />
              </ProtectedRoute>
            }
          />
          <Route
            path="/utenti"
            element={
              <ProtectedRoute>
                <Utenti />
              </ProtectedRoute>
            }
          />
          <Route path="/inventario" element={<Navigate to="/costumi" replace />} />
          <Route path="*" element={<NotFound />} />
        </Routes>
      </Box>
    </BrowserRouter>
  );
}

export default App;
