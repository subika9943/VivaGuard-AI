import React from 'react';
import { BrowserRouter, Navigate, Route, Routes, useNavigate } from 'react-router-dom';
import {
  Accessibility,
  BookOpen,
  ClipboardCheck,
  FileBarChart2,
  LayoutDashboard,
  PlayCircle,
  ScrollText,
  Settings,
  ShieldCheck,
  Users,
  Video,
} from 'lucide-react';
import { ErrorBoundary } from './components/ErrorBoundary';
import { LoadingSpinner } from './components/LoadingSpinner';
import { NavItem } from './components/Sidebar';
import { AuthProvider, useAuth } from './context/AuthContext';
import { ThemeProvider } from './context/ThemeContext';
import { DashboardLayout } from './layouts/DashboardLayout';
import { AdminDashboard } from './pages/admin/AdminDashboard';
import { ExaminerDashboard } from './pages/examiner/ExaminerDashboard';
import { LoginPage } from './pages/LoginPage';
import { MobileCameraPage } from './pages/MobileCameraPage';
import { StudentDashboard } from './pages/student/StudentDashboard';
import { VivaSessionDetailsPage } from './pages/VivaSessionDetailsPage';
import { UserRole } from './types';

const ProtectedRoute: React.FC<{ allowedRoles: UserRole[]; children: React.ReactNode }> = ({
  allowedRoles,
  children,
}) => {
  const { user, loading } = useAuth();
  if (loading) return <LoadingSpinner fullScreen label="Verifying session..." />;
  if (!user) return <Navigate to="/login" replace />;
  if (!allowedRoles.includes(user.role)) {
    return <Navigate to={`/${user.role}`} replace />;
  }
  return <>{children}</>;
};

const RootRedirect: React.FC = () => {
  const { user, loading } = useAuth();
  if (loading) return <LoadingSpinner fullScreen />;
  if (!user) return <Navigate to="/login" replace />;
  return <Navigate to={`/${user.role}`} replace />;
};

const ADMIN_NAV: NavItem[] = [
  { label: 'Overview', to: '/admin', icon: <LayoutDashboard className="h-4 w-4" /> },
  { label: 'Users & Examiners', to: '/admin/users', icon: <Users className="h-4 w-4" /> },
  { label: 'Viva Sessions', to: '/admin/sessions', icon: <Video className="h-4 w-4" /> },
  { label: 'PS3 Agent Permissions', to: '/admin/permissions', icon: <ShieldCheck className="h-4 w-4" /> },
  { label: 'Audit Logs', to: '/admin/audit', icon: <ScrollText className="h-4 w-4" /> },
  { label: 'Reports & Analytics', to: '/admin/reports', icon: <FileBarChart2 className="h-4 w-4" /> },
  { label: 'System Settings', to: '/admin/settings', icon: <Settings className="h-4 w-4" /> },
];

const EXAMINER_NAV: NavItem[] = [
  { label: 'Sessions & Setup', to: '/examiner', icon: <LayoutDashboard className="h-4 w-4" /> },
  { label: 'Live 360° Monitor', to: '/examiner/monitor', icon: <Video className="h-4 w-4" /> },
  { label: 'AI Question Bank', to: '/examiner/questions', icon: <BookOpen className="h-4 w-4" /> },
  { label: 'Answers & Grading', to: '/examiner/answers', icon: <ClipboardCheck className="h-4 w-4" /> },
  { label: 'Accessibility', to: '/examiner/accessibility', icon: <Accessibility className="h-4 w-4" /> },
  { label: 'Reports', to: '/examiner/reports', icon: <FileBarChart2 className="h-4 w-4" /> },
];

const STUDENT_NAV: NavItem[] = [
  { label: 'Profile & Exams', to: '/student', icon: <LayoutDashboard className="h-4 w-4" /> },
  { label: 'Exam Room', to: '/student/exam', icon: <PlayCircle className="h-4 w-4" /> },
  { label: 'Accessibility', to: '/student/accessibility', icon: <Accessibility className="h-4 w-4" /> },
];

const StudentTabRoute: React.FC<{ tab: 'overview' | 'exam' | 'accessibility' }> = ({ tab }) => {
  const navigate = useNavigate();
  return <StudentDashboard activeTab={tab} onSwitchToExam={() => navigate('/student/exam')} />;
};

export const App: React.FC = () => {
  return (
    <ErrorBoundary>
      <ThemeProvider>
        <AuthProvider>
          <BrowserRouter>
            <Routes>
              <Route path="/" element={<RootRedirect />} />
              <Route path="/login" element={<LoginPage />} />
              <Route path="/mobile-camera/:pairingToken" element={<MobileCameraPage />} />

              <Route
                path="/admin"
                element={
                  <ProtectedRoute allowedRoles={['admin']}>
                    <DashboardLayout role="admin" navItems={ADMIN_NAV} />
                  </ProtectedRoute>
                }
              >
                <Route index element={<AdminDashboard activeTab="overview" />} />
                <Route path="users" element={<AdminDashboard activeTab="users" />} />
                <Route path="sessions" element={<AdminDashboard activeTab="sessions" />} />
                <Route path="sessions/:sessionId" element={<VivaSessionDetailsPage />} />
                <Route path="permissions" element={<AdminDashboard activeTab="permissions" />} />
                <Route path="audit" element={<AdminDashboard activeTab="audit" />} />
                <Route path="reports" element={<AdminDashboard activeTab="reports" />} />
                <Route path="settings" element={<AdminDashboard activeTab="settings" />} />
              </Route>

              <Route
                path="/examiner"
                element={
                  <ProtectedRoute allowedRoles={['examiner']}>
                    <DashboardLayout role="examiner" navItems={EXAMINER_NAV} />
                  </ProtectedRoute>
                }
              >
                <Route index element={<ExaminerDashboard activeTab="overview" />} />
                <Route path="sessions/:sessionId" element={<VivaSessionDetailsPage />} />
                <Route path="monitor" element={<ExaminerDashboard activeTab="monitor" />} />
                <Route path="questions" element={<ExaminerDashboard activeTab="questions" />} />
                <Route path="answers" element={<ExaminerDashboard activeTab="answers" />} />
                <Route path="accessibility" element={<ExaminerDashboard activeTab="accessibility" />} />
                <Route path="reports" element={<ExaminerDashboard activeTab="reports" />} />
              </Route>

              <Route
                path="/student"
                element={
                  <ProtectedRoute allowedRoles={['student']}>
                    <DashboardLayout role="student" navItems={STUDENT_NAV} />
                  </ProtectedRoute>
                }
              >
                <Route index element={<StudentTabRoute tab="overview" />} />
                <Route path="exam" element={<StudentTabRoute tab="exam" />} />
                <Route path="accessibility" element={<StudentTabRoute tab="accessibility" />} />
              </Route>

              <Route path="*" element={<Navigate to="/" replace />} />
            </Routes>
          </BrowserRouter>
        </AuthProvider>
      </ThemeProvider>
    </ErrorBoundary>
  );
};

export default App;
