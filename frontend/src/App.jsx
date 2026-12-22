import { UserDeactivateModal } from './components/users/UserDeactivateModal';
import { UserRound } from 'lucide-react';
import { UserProfileForm } from './components/users/UserProfileForm';
import { apiClient } from './services/api';
import { ReviewerAssignmentPanel } from './components/articles/ReviewerAssignmentPanel';
import { CorrectedSubmissionView } from './components/articles/CorrectedSubmissionView';
import { FinalSubmissionView } from './components/articles/FinalSubmissionView';
import { PublicationAvalView } from './components/articles/PublicationAvalView';
import { PresentationAvalView } from './components/reviews/PresentationAvalView';
import { ReviewerAssignmentsView } from './components/reviews/ReviewerAssignmentsView';
import { ScheduleConfigWizard } from './components/schedule/ScheduleConfigWizard';
import { PublicScheduleCalendar } from './components/schedule/PublicScheduleCalendar';
import { ConferenceSettingsView } from './components/conferences/ConferenceSettingsView';
import { lazy, Suspense, useState, useEffect } from 'react';
import { UserListView } from './components/users/UserListView';
import { loadConfiguredUsers } from './services/usersApi';
import { UserCreationForm } from './components/users/UserCreationForm';
import { ArticleSubmissionForm } from './components/articles/ArticleSubmissionForm';
import { ArticleCatalogView } from './views/ArticleCatalogView';
import { Navigate, useNavigate } from 'react-router-dom';
import { useAuth } from './context/SessionContext';
import { SymposiaLogo } from './components/brand/SymposiaLogo';
import { AuthBrandPanel } from './components/auth/AuthBrandPanel';

const AuthorDashboardView = lazy(() =>
  import('./views/AuthorDashboardView').then((module) => ({
    default: module.default,
  }))
);
const AdminCommitteeDashboardView = lazy(() =>
  import('./views/AdminCommitteeDashboardView').then(({ AdminCommitteeDashboardView }) => ({
    default: AdminCommitteeDashboardView,
  }))
);

function App() {
  const { session, logout, startSession, selectActiveRole } = useAuth();
  const canAccessReviewerAssignment = session?.activeRole === "ADMIN" || session?.activeRole === "COMITE";
  const [deactivationTarget, setDeactivationTarget] = useState(null);
  const [profileTarget, setProfileTarget] = useState(null);
  const [isProfileLoading, setIsProfileLoading] = useState(false);
  const [profileNotice, setProfileNotice] = useState(null);
  const [directoryVersion, setDirectoryVersion] = useState(0);
  let currentUserId = null;
  try { currentUserId = Number(JSON.parse(atob(session.accessToken.split(".")[1].replace(/-/g, "+").replace(/_/g, "/"))).user_id); } catch { /* No authenticated session. */ }
  const notifyProfile = (message, error = false) => setProfileNotice({ message, error });
  useEffect(() => { if (!profileNotice) return; const timer = setTimeout(() => setProfileNotice(null), 7000); return () => clearTimeout(timer); }, [profileNotice]);
  const openMyProfile = async () => {
    if (!currentUserId || isProfileLoading) return;
    setIsProfileLoading(true);
    try {
      const { data } = await apiClient.get(`/users/${currentUserId}/`);
      setIsMobileMenuOpen(false);
      setProfileTarget(data);
    } catch { notifyProfile("No pudimos cargar tu perfil.", true); }
    finally { setIsProfileLoading(false); }
  };
  const navigate = useNavigate();
  const user = session ? { full_name: session.fullName } : null;
  const role = session?.activeRole;
  const canAccessAnalyticsDashboard = role === 'ADMIN' || role === 'COMITE';
  const canManageConference = role === 'ADMIN';
  const canManageUsers = session?.roles.some((userRole) => userRole === 'ADMIN' || userRole === 'COMITE');
  const canAccessPublicationAval = role === 'COMITE';

  // Estados de navegación y vistas
  const [currentView, setCurrentView] = useState(() => {
    const hash = window.location.hash.toLowerCase();
    const path = window.location.pathname.toLowerCase();
    if (hash === '#agenda-publica') return 'publicSchedule';
    if (hash === '#registro' || hash === '#public') return 'public';
    if (hash === '#articulos' || path.includes('/articles') || path.includes('/catalogo')) {
      return 'workspace';
    }
    if (hash === '#usuarios' || path.includes('/usuarios') || path.includes('/users')) {
      return 'workspace';
    }
    if (
      hash === '#entrega-final' ||
      hash === '#aval-publicacion' ||
      hash === '#version-corregida' ||
      hash === '#aval-presentacion' ||
      hash === '#agenda' ||
      hash === '#dashboard' ||
      hash === '#author-dashboard'
    ) {
      return 'workspace';
    }
    return 'workspace'; // Por defecto iniciamos en el Workspace para visualizar de inmediato el Catálogo
  });

  const [workspaceTab, setWorkspaceTab] = useState(() => {
    const hash = window.location.hash.toLowerCase();
    const path = window.location.pathname.toLowerCase();
    if (hash === '#usuarios' || path.includes('/usuarios') || path.includes('/users')) {
      return 'usuarios';
    }
    if (hash === '#author-dashboard') {
      return role === 'AUTOR' ? 'author-dashboard' : 'articulos';
    }
    if (hash === '#dashboard') {
      return canAccessAnalyticsDashboard ? 'dashboard' : role === 'AUTOR' ? 'author-dashboard' : 'articulos';
    }
    if (hash === '#configuracion') {
      return canManageConference ? 'configuracion' : 'articulos';
    }
    if (hash === '#jurados') {
      return 'jurados';
    }
    if (hash === '#evaluaciones') {
      return 'evaluaciones';
    }
    if (hash === '#version-corregida') {
      return role === 'AUTOR' ? 'version-corregida' : 'articulos';
    }
    if (hash === '#aval-presentacion') {
      return role === 'COMITE' ? 'aval-presentacion' : 'articulos';
    }
    if (hash === '#entrega-final') {
      return role === 'AUTOR' ? 'entrega-final' : 'articulos';
    }
    if (hash === '#aval-publicacion') {
      return canAccessPublicationAval ? 'aval-publicacion' : 'articulos';
    }
    if (hash === '#agenda') {
      return role === 'COMITE' ? 'agenda' : 'articulos';
    }
    return canAccessAnalyticsDashboard ? 'dashboard' : role === 'AUTOR' ? 'author-dashboard' : 'articulos';
  });

  const [isSubmissionOpen, setIsSubmissionOpen] = useState(false);
  const [isAdminModalOpen, setIsAdminModalOpen] = useState(false);
  const [lastCreatedUser, setLastCreatedUser] = useState(null);
  const [isMobileMenuOpen, setIsMobileMenuOpen] = useState(false);

  // Sincronización con eventos de historial y hash de navegación
  useEffect(() => {
    const handleHashChange = () => {
      const hash = window.location.hash.toLowerCase();
      if (hash === '#author-dashboard') {
        setCurrentView('workspace');
        setWorkspaceTab(role === 'AUTOR' ? 'author-dashboard' : 'articulos');
        if (role !== 'AUTOR') window.location.hash = '#articulos';
      } else if (hash === '#dashboard') {
        setCurrentView('workspace');
        if (canAccessAnalyticsDashboard) {
          setWorkspaceTab('dashboard');
        } else {
          setWorkspaceTab('articulos');
          window.location.hash = '#articulos';
        }
      } else if (hash === '#configuracion') {
        setCurrentView('workspace');
        setWorkspaceTab(canManageConference ? 'configuracion' : 'articulos');
        if (!canManageConference) window.location.hash = '#articulos';
      } else if (hash === '#articulos' || hash === '#catalogo') {
        setCurrentView('workspace');
        setWorkspaceTab('articulos');
      } else if (hash === '#usuarios') {
        setCurrentView('workspace');
        setWorkspaceTab('usuarios');
      } else if (hash === '#jurados') {
        setCurrentView('workspace');
        setWorkspaceTab('jurados');
      } else if (hash === '#evaluaciones') {
        setCurrentView('workspace');
        setWorkspaceTab('evaluaciones');
      } else if (hash === '#version-corregida') {
        setCurrentView('workspace');
        setWorkspaceTab(role === 'AUTOR' ? 'version-corregida' : 'articulos');
      } else if (hash === '#aval-presentacion') {
        setCurrentView('workspace');
        setWorkspaceTab(role === 'COMITE' ? 'aval-presentacion' : 'articulos');
        if (role !== 'COMITE') window.location.hash = '#articulos';
      } else if (hash === '#entrega-final') {
        setCurrentView('workspace');
        setWorkspaceTab(role === 'AUTOR' ? 'entrega-final' : 'articulos');
      } else if (hash === '#aval-publicacion') {
        setCurrentView('workspace');
        setWorkspaceTab(canAccessPublicationAval ? 'aval-publicacion' : 'articulos');
        if (!canAccessPublicationAval) window.location.hash = '#articulos';
      } else if (hash === '#agenda') {
        setCurrentView('workspace');
        setWorkspaceTab(role === 'COMITE' ? 'agenda' : 'articulos');
        if (role !== 'COMITE') window.location.hash = '#articulos';
      } else if (hash === '#registro' || hash === '#public') {
        setCurrentView('public');
        return;
      } else if (hash === '#agenda-publica') {
        setCurrentView('publicSchedule');
        return;
      }
      if ((hash === '#entrega-final' || hash === '#version-corregida') && role !== 'AUTOR') {
        window.location.hash = '#articulos';
      }
    };

    window.addEventListener('hashchange', handleHashChange);
    return () => window.removeEventListener('hashchange', handleHashChange);
  }, [canAccessAnalyticsDashboard, canAccessPublicationAval, canAccessReviewerAssignment, canManageConference, role]);

  const navigateTo = (view, tab) => {
    setIsSubmissionOpen(false);

    setCurrentView(view);
    setIsMobileMenuOpen(false);
    if (tab) {
      setWorkspaceTab(tab);
      window.location.hash = `#${tab}`;
    } else if (view === 'publicSchedule') {
      window.location.hash = '#agenda-publica';
    } else if (view === 'public') {
      window.location.hash = '#registro';
    }
  };

  const handleActiveRoleChange = (event) => {
    const nextRole = event.target.value;
    if (!session?.roles.includes(nextRole)) return;

    selectActiveRole(nextRole);
    setIsSubmissionOpen(false);
    if (nextRole === 'AUTOR' && role !== 'AUTOR') {
      setWorkspaceTab('author-dashboard');
      window.location.hash = '#author-dashboard';
      return;
    }
    if (
      role === 'AUTOR' &&
      (nextRole === 'ADMIN' || nextRole === 'COMITE')
    ) {
      setWorkspaceTab('dashboard');
      window.location.hash = '#dashboard';
      return;
    }
    if (
      (workspaceTab === 'dashboard' && nextRole !== 'ADMIN' && nextRole !== 'COMITE') ||
      (workspaceTab === 'evaluaciones' && nextRole !== 'COMITE') ||
      (workspaceTab === 'aval-presentacion' && nextRole !== 'COMITE') ||
      (workspaceTab === 'jurados' && nextRole === 'AUTOR') ||
      (workspaceTab === 'version-corregida' && nextRole !== 'AUTOR') ||
      (workspaceTab === 'entrega-final' && nextRole !== 'AUTOR') ||
      (workspaceTab === 'aval-publicacion' && nextRole !== 'COMITE') ||
      (workspaceTab === 'agenda' && nextRole !== 'COMITE') ||
      (workspaceTab === 'configuracion' && nextRole !== 'ADMIN')
    ) {
      setWorkspaceTab('articulos');
      window.location.hash = '#articulos';
    }
  };

  const userInitials = user?.full_name
    ? user.full_name
        .split(' ')
        .filter(Boolean)
        .map((n) => n[0])
        .slice(0, 2)
        .join('')
        .toUpperCase()
    : 'SY';

  const roleLabel =
    role === 'ADMIN'
      ? 'Administrador'
      : role === 'COMITE'
      ? 'Comité Científico'
      : role === 'AUTOR'
        ? 'Autor'
        : 'Invitado';

  const handleLogout = () => {
    logout();
    navigate('/login', { replace: true });
  };

  if (currentView === 'workspace' && !session?.activeRole) {
    return <Navigate to="/login" replace />;
  }

  if (currentView === 'workspace' && isSubmissionOpen && role === 'AUTOR') {
    return <ArticleSubmissionForm onBackToMenu={() => navigateTo('workspace', 'articulos')} />;
  }

  return (
    <div className="min-h-screen bg-slate-50 text-slate-900 font-sans relative selection:bg-indigo-100 selection:text-indigo-900">
      <UserDeactivateModal
        key={deactivationTarget?.id ?? 'none'}
        user={deactivationTarget}
        isOpen={Boolean(deactivationTarget)}
        onClose={() => setDeactivationTarget(null)}
        onSuccess={() => {
          setDeactivationTarget(null);
          setDirectoryVersion((value) => value + 1);
          notifyProfile('Usuario desactivado correctamente');
        }}
      />
      <UserProfileForm isOpen={Boolean(profileTarget)} targetUser={profileTarget} currentUser={currentUserId ? { id: currentUserId, roles: session?.roles ?? [] } : null} onClose={() => setProfileTarget(null)} onNotice={notifyProfile} onSaved={(updated) => { setDirectoryVersion(value => value + 1); if (updated.id === currentUserId) { const activeRole = session?.activeRole && updated.roles.includes(session.activeRole) ? session.activeRole : updated.roles[0] ?? null; startSession({ ...session, fullName: updated.full_name, roles: updated.roles, activeRole }); } }} />
      {profileNotice && <div role={profileNotice.error ? 'alert' : 'status'} className={`fixed right-4 top-4 z-[100] max-w-sm rounded-xl border p-4 text-sm shadow-lg ${profileNotice.error ? 'border-rose-200 bg-rose-50 text-rose-800' : 'border-emerald-200 bg-emerald-50 text-emerald-800'}`}>{profileNotice.message}<button type="button" aria-label="Cerrar notificación" onClick={() => setProfileNotice(null)} className="ml-3">×</button></div>}
      {/* ========================================================
          1. VISTA PÚBLICA (SPLIT SCREEN: ARQUITECTURA + PORTAL)
         ======================================================== */}
      {currentView === 'public' && (
        <div className="min-h-screen flex w-full lg:h-screen lg:overflow-hidden">
          <AuthBrandPanel />

          {/* Lado derecho: Portal y Formulario flotante */}
          <div className="w-full lg:w-1/2 xl:w-7/12 flex flex-col justify-between min-h-screen p-4 sm:p-8 lg:h-screen lg:min-h-0 lg:p-12 bg-slate-50 overflow-y-auto">
            {/* Header del portal */}
            <header className="flex items-center justify-between w-full max-w-lg mx-auto pb-6 gap-2">
              <SymposiaLogo size="sm" />

              <div className="flex items-center gap-3">
                <button
                  type="button"
                  onClick={() => navigateTo('publicSchedule')}
                  className="text-xs font-semibold text-indigo-600 hover:text-indigo-800 transition-colors"
                >
                  Agenda pública
                </button>
                <button
                  type="button"
                  onClick={() =>
                    session?.activeRole
                      ? navigateTo('workspace', 'articulos')
                      : navigate('/login')
                  }
                  className="text-xs font-semibold text-indigo-600 hover:text-indigo-800 transition-colors"
                >
                  {session?.activeRole ? 'Ver Catálogo →' : 'Iniciar sesión →'}
                </button>
              </div>
            </header>

            {/* Contenedor central con UserCreationForm en modo público */}
            <main className="my-auto py-4">
              <UserCreationForm
                mode="public"
                onSuccess={(newUser) => setLastCreatedUser(newUser)}
              />

              {lastCreatedUser && (
                <div className="max-w-lg mx-auto mt-4 p-4 bg-emerald-50 border border-emerald-200 rounded-xl text-left text-xs text-emerald-800">
                  <span className="font-semibold block mb-1">
                    Usuario registrado en la base de datos (Respuesta HTTP 201):
                  </span>
                  <pre className="max-w-full whitespace-pre-wrap break-all rounded bg-white/80 p-2 text-[11px]">
                    {JSON.stringify(lastCreatedUser, null, 2)}
                  </pre>
                </div>
              )}
            </main>

            {/* Footer */}
            <footer className="w-full max-w-lg mx-auto pt-6 text-center text-xs text-slate-400">
              © 2026 Symposia. Todos los derechos reservados.
            </footer>
          </div>
        </div>
      )}

      {currentView === 'publicSchedule' && (
        <div className="min-h-screen bg-slate-50">
          <header className="flex items-center justify-between gap-3 border-b border-slate-200 bg-white px-4 py-3 sm:px-6">
            <SymposiaLogo size="sm" />
            <button
              type="button"
              onClick={() => navigateTo('public')}
              className="rounded-lg px-3 py-2 text-sm font-semibold text-indigo-700 hover:bg-indigo-50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-indigo-600"
            >
              Volver al portal
            </button>
          </header>
          <PublicScheduleCalendar />
        </div>
      )}

      {/* ========================================================
          2. ESPACIO DE TRABAJO (DASHBOARD SYMPOSIA + SIDEBAR)
         ======================================================== */}
      {currentView === 'workspace' && (
        <div className="h-screen flex bg-slate-50 relative overflow-hidden">
          {/* Overlay de menú móvil */}
          {isMobileMenuOpen && (
            <div
              className="fixed inset-0 z-40 bg-slate-900/50 backdrop-blur-sm md:hidden"
              onClick={() => setIsMobileMenuOpen(false)}
            />
          )}

          {/* Sidebar Symposia (Desktop fijo, móvil deslizable) */}
          <aside
            className={`fixed inset-y-0 left-0 z-50 w-64 bg-white border-r border-slate-200 p-5 flex flex-col justify-between transition-transform duration-200 md:static md:translate-x-0 md:h-screen md:shrink-0 ${
              isMobileMenuOpen ? 'translate-x-0 shadow-2xl' : '-translate-x-full'
            }`}
          >
            {/* Encabezado fijo superior */}
            <div className="shrink-0 space-y-6">
              {/* Brand */}
              <div className="flex items-center justify-between px-1">
                <SymposiaLogo size="md" />

                <button
                  type="button"
                  onClick={() => setIsMobileMenuOpen(false)}
                  className="p-1 rounded-lg text-slate-400 hover:text-slate-600 md:hidden"
                  aria-label="Cerrar menú móvil"
                >
                  ✕
                </button>
              </div>

              <button type="button" onClick={openMyProfile} disabled={isProfileLoading} className="w-full rounded-xl px-3 py-2 text-left text-sm font-medium text-indigo-700 hover:bg-indigo-50">Mi Perfil</button>
              {/* Selector de Conferencia */}
              <div className="p-2.5 rounded-xl border border-slate-200 bg-slate-50/70 flex items-center justify-between text-left">
                <div className="flex items-center gap-2.5">
                  <span className="w-7 h-7 rounded-lg bg-indigo-100 text-indigo-700 font-bold text-[10px] flex items-center justify-center">
                    S26
                  </span>
                  <div>
                    <span className="text-xs font-semibold text-slate-800 block leading-tight">
                      Symposia 2026
                    </span>
                    <span className="text-[10px] text-slate-400 block">Universidad del Valle</span>
                  </div>
                </div>
                <svg className="w-4 h-4 text-slate-400" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                  <path strokeLinecap="round" strokeLinejoin="round" strokeWidth="2" d="M8 9l4-4 4 4m0 6l-4 4-4-4" />
                </svg>
              </div>
            </div>

            {/* Menú de navegación central scrollable si la pantalla es baja */}
            <nav className="flex-1 min-h-0 overflow-y-auto py-4 space-y-1 text-xs text-left">
              <span className="text-[10px] font-semibold text-slate-400 uppercase tracking-wider px-2 block mb-2">
                Espacio de Trabajo
              </span>

              {canAccessAnalyticsDashboard && (
                <button
                  type="button"
                  onClick={() => navigateTo('workspace', 'dashboard')}
                  className={`w-full flex items-center justify-start px-3 py-2 rounded-xl font-medium text-left transition-colors ${
                    workspaceTab === 'dashboard'
                      ? 'bg-indigo-50 text-indigo-700 font-semibold shadow-xs'
                      : 'text-slate-600 hover:bg-slate-100'
                  }`}
                  data-testid="hu19-nav-dashboard"
                >
                  <div className="flex items-center gap-3">
                    <svg
                      className={`w-4 h-4 ${
                        workspaceTab === 'dashboard' ? 'text-indigo-600' : 'text-slate-400'
                      }`}
                      fill="none"
                      viewBox="0 0 24 24"
                      stroke="currentColor"
                    >
                      <path
                        strokeLinecap="round"
                        strokeLinejoin="round"
                        strokeWidth="2"
                        d="M3 3v18h18M7 14l4-4 4 4 6-7"
                      />
                    </svg>
                    <span>Dashboard analítico</span>
                  </div>
                </button>
              )}

              {role === 'AUTOR' && (
                <button
                  type="button"
                  onClick={() => navigateTo('workspace', 'author-dashboard')}
                  className={`w-full flex items-center justify-start px-3 py-2 rounded-xl font-medium text-left transition-colors ${
                    workspaceTab === 'author-dashboard'
                      ? 'bg-indigo-50 text-indigo-700 font-semibold shadow-xs'
                      : 'text-slate-600 hover:bg-slate-100'
                  }`}
                  data-testid="hu20-nav-author-dashboard"
                >
                  <div className="flex items-center gap-3">
                    <span className="text-indigo-500">D</span>
                    <span>Mi dashboard</span>
                  </div>
                </button>
              )}
              {/* Catálogo de artículos */}
              <button
                type="button"
                onClick={() => navigateTo('workspace', 'articulos')}
                className={`w-full flex items-center justify-start px-3 py-2 rounded-xl font-medium text-left transition-colors ${
                  workspaceTab === 'articulos'
                    ? 'bg-indigo-50 text-indigo-700 font-semibold shadow-xs'
                    : 'text-slate-600 hover:bg-slate-100'
                }`}
              >
                <div className="flex items-center gap-3">
                  <svg
                    className={`w-4 h-4 ${
                      workspaceTab === 'articulos' ? 'text-indigo-600' : 'text-slate-400'
                    }`}
                    fill="none"
                    viewBox="0 0 24 24"
                    stroke="currentColor"
                  >
                    <path
                      strokeLinecap="round"
                      strokeLinejoin="round"
                      strokeWidth="2"
                      d="M9 12h6m-6 4h6m2 5H7a2 2 0 01-2-2V5a2 2 0 012-2h5.586a1 1 0 01.707.293l5.414 5.414a1 1 0 01.293.707V19a2 2 0 01-2 2z"
                    />
                  </svg>
                  <span>Artículos y Postulaciones</span>
                </div>
              </button>

              {role === 'AUTOR' && (
                <button
                  type="button"
                  onClick={() => navigateTo('workspace', 'version-corregida')}
                  data-testid="hu14-nav-correction-btn"
                  className={`w-full flex items-center justify-start px-3 py-2 rounded-xl font-medium text-left transition-colors ${
                    workspaceTab === 'version-corregida'
                      ? 'bg-indigo-50 text-indigo-700 font-semibold shadow-xs'
                      : 'text-slate-600 hover:bg-slate-100'
                  }`}
                >
                  <div className="flex items-center gap-3">
                    <svg
                      className={`w-4 h-4 ${
                        workspaceTab === 'version-corregida' ? 'text-indigo-600' : 'text-slate-400'
                      }`}
                      fill="none"
                      viewBox="0 0 24 24"
                      stroke="currentColor"
                    >
                      <path
                        strokeLinecap="round"
                        strokeLinejoin="round"
                        strokeWidth="2"
                        d="M9 12h6m-6 4h6m2 5H7a2 2 0 01-2-2V5a2 2 0 012-2h5.586a1 1 0 01.707.293l5.414 5.414a1 1 0 01.293.707V19a2 2 0 01-2 2z"
                      />
                    </svg>
                    <span>Versión corregida</span>
                  </div>
                </button>
              )}

              {role === 'AUTOR' && (
                <button
                  type="button"
                  onClick={() => navigateTo('workspace', 'entrega-final')}
                  data-testid="hu15-nav-final-submission-btn"
                  className={`w-full flex items-center justify-start px-3 py-2 rounded-xl font-medium text-left transition-colors ${
                    workspaceTab === 'entrega-final'
                      ? 'bg-indigo-50 text-indigo-700 font-semibold shadow-xs'
                      : 'text-slate-600 hover:bg-slate-100'
                  }`}
                >
                  <div className="flex items-center gap-3">
                    <svg
                      className={`w-4 h-4 ${
                        workspaceTab === 'entrega-final' ? 'text-indigo-600' : 'text-slate-400'
                      }`}
                      fill="none"
                      viewBox="0 0 24 24"
                      stroke="currentColor"
                    >
                      <path
                        strokeLinecap="round"
                        strokeLinejoin="round"
                        strokeWidth="2"
                        d="M12 16V4m0 0L8 8m4-4 4 4M4 16v4h16v-4"
                      />
                    </svg>
                    <span>Entrega final</span>
                  </div>
                </button>
              )}

              {/* Ítem: Directorio de Usuarios */}
              <button
                type="button"
                onClick={() => navigateTo('workspace', 'usuarios')}
                className={`w-full flex items-center justify-start px-3 py-2 rounded-xl font-medium text-left transition-colors ${
                  workspaceTab === 'usuarios'
                    ? 'bg-indigo-50 text-indigo-700 font-semibold shadow-xs'
                    : 'text-slate-600 hover:bg-slate-100'
                }`}
              >
                <div className="flex items-center gap-3">
                  <svg
                    className={`w-4 h-4 ${
                      workspaceTab === 'usuarios' ? 'text-indigo-600' : 'text-slate-400'
                    }`}
                    fill="none"
                    viewBox="0 0 24 24"
                    stroke="currentColor"
                  >
                    <path
                      strokeLinecap="round"
                      strokeLinejoin="round"
                      strokeWidth="2"
                      d="M12 4.354a4 4 0 110 5.292M15 21H3v-1a6 6 0 0112 0v1zm0 0h6v-1a6 6 0 00-9-5.197M13 7a4 4 0 11-8 0 4 4 0 018 0z"
                    />
                  </svg>
                  <span>Directorio de Usuarios</span>
                </div>
              </button>

              {/* Asignación de jurados — solo ADMIN y COMITE */}
              {canAccessReviewerAssignment && (
                <button
                  type="button"
                  onClick={() => navigateTo('workspace', 'jurados')}
                  className={`w-full flex items-center justify-start px-3 py-2 rounded-xl font-medium text-left transition-colors ${
                    workspaceTab === 'jurados'
                      ? 'bg-indigo-50 text-indigo-700 font-semibold shadow-xs'
                      : 'text-slate-600 hover:bg-slate-100'
                  }`}
                >
                  <div className="flex items-center gap-3">
                    <svg
                      className={`w-4 h-4 ${
                        workspaceTab === 'jurados' ? 'text-indigo-600' : 'text-slate-400'
                      }`}
                      fill="none"
                      viewBox="0 0 24 24"
                      stroke="currentColor"
                    >
                      <path
                        strokeLinecap="round"
                        strokeLinejoin="round"
                        strokeWidth="2"
                        d="M9 5H7a2 2 0 00-2 2v12a2 2 0 002 2h10a2 2 0 002-2V7a2 2 0 00-2-2h-2M9 5a2 2 0 002 2h2a2 2 0 002-2M9 5a2 2 0 012-2h2a2 2 0 012 2m-6 9l2 2 4-4"
                      />
                    </svg>
                    <span>Asignación de Jurados</span>
                  </div>
                </button>
              )}

              {role === 'COMITE' && (
                <button
                  type="button"
                  onClick={() => navigateTo('workspace', 'evaluaciones')}
                  data-testid="hu13-nav-reviewer-assignments-btn"
                  className={`w-full flex items-center justify-start px-3 py-2 rounded-xl font-medium text-left transition-colors ${
                    workspaceTab === 'evaluaciones'
                      ? 'bg-indigo-50 text-indigo-700 font-semibold shadow-xs'
                      : 'text-slate-600 hover:bg-slate-100'
                  }`}
                >
                  <div className="flex items-center gap-3">
                    <svg
                      className={`w-4 h-4 ${
                        workspaceTab === 'evaluaciones' ? 'text-indigo-600' : 'text-slate-400'
                      }`}
                      fill="none"
                      viewBox="0 0 24 24"
                      stroke="currentColor"
                    >
                      <path
                        strokeLinecap="round"
                        strokeLinejoin="round"
                        strokeWidth="2"
                        d="M9 5H7a2 2 0 00-2 2v12a2 2 0 002 2h10a2 2 0 002-2V7a2 2 0 00-2-2h-2M9 5a2 2 0 002 2h2a2 2 0 002-2M9 5a2 2 0 012-2h2a2 2 0 012 2m-6 9l2 2 4-4"
                      />
                    </svg>
                    <span>Mis evaluaciones</span>
                  </div>
                </button>
              )}

              {role === 'COMITE' && (
                <button
                  type="button"
                  onClick={() => navigateTo('workspace', 'aval-presentacion')}
                  data-testid="hu14-nav-presentation-aval-btn"
                  className={`w-full flex items-center justify-start px-3 py-2 rounded-xl font-medium text-left transition-colors ${
                    workspaceTab === 'aval-presentacion'
                      ? 'bg-indigo-50 text-indigo-700 font-semibold shadow-xs'
                      : 'text-slate-600 hover:bg-slate-100'
                  }`}
                >
                  <div className="flex items-center gap-3">
                    <svg
                      className={`w-4 h-4 ${
                        workspaceTab === 'aval-presentacion'
                          ? 'text-indigo-600'
                          : 'text-slate-400'
                      }`}
                      fill="none"
                      viewBox="0 0 24 24"
                      stroke="currentColor"
                    >
                      <path
                        strokeLinecap="round"
                        strokeLinejoin="round"
                        strokeWidth="2"
                        d="M9 12l2 2 4-4m6 2a9 9 0 11-18 0 9 9 0 0118 0z"
                      />
                    </svg>
                    <span>Aval para presentación</span>
                  </div>
                </button>
              )}

              {canAccessPublicationAval && (
                <button
                  type="button"
                  onClick={() => navigateTo('workspace', 'aval-publicacion')}
                  data-testid="hu15-nav-publication-aval-btn"
                  className={`w-full flex items-center justify-start px-3 py-2 rounded-xl font-medium text-left transition-colors ${
                    workspaceTab === 'aval-publicacion'
                      ? 'bg-indigo-50 text-indigo-700 font-semibold shadow-xs'
                      : 'text-slate-600 hover:bg-slate-100'
                  }`}
                >
                  <div className="flex items-center gap-3">
                    <svg
                      className={`w-4 h-4 ${
                        workspaceTab === 'aval-publicacion'
                          ? 'text-indigo-600'
                          : 'text-slate-400'
                      }`}
                      fill="none"
                      viewBox="0 0 24 24"
                      stroke="currentColor"
                    >
                      <path
                        strokeLinecap="round"
                        strokeLinejoin="round"
                        strokeWidth="2"
                        d="M9 12l2 2 4-4m5 2a9 9 0 11-18 0 9 9 0 0118 0z"
                      />
                    </svg>
                    <span>Aval de publicación</span>
                  </div>
                </button>
              )}

              <div className="pt-2" hidden={role !== 'COMITE'}>
                <span className="text-[10px] font-semibold text-slate-400 uppercase tracking-wider px-2 block mb-2">
                  Otros Módulos
                </span>
                <button
                  type="button"
                  onClick={() => navigateTo('workspace', 'agenda')}
                  data-testid="hu16-nav-schedule-wizard"
                  className={`w-full flex items-center gap-3 px-3 py-2 rounded-xl font-medium text-left transition-colors ${
                    workspaceTab === 'agenda'
                      ? 'bg-indigo-50 text-indigo-700 font-semibold shadow-xs'
                      : 'text-slate-600 hover:bg-slate-100'
                  }`}
                >
                  <svg className="w-4 h-4 text-slate-400" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth="2" d="M8 7V3m8 4V3m-9 8h10M5 21h14a2 2 0 002-2V7a2 2 0 00-2-2H5a2 2 0 00-2 2v12a2 2 0 002 2z" />
                  </svg>
                  <span>Agenda del Evento</span>
                </button>

              </div>

              {canManageConference && (
                <div className="pt-2">
                  <span className="text-[10px] font-semibold text-slate-400 uppercase tracking-wider px-2 block mb-2">
                    Administración
                  </span>
                  <button
                    type="button"
                    onClick={() => navigateTo('workspace', 'configuracion')}
                    data-testid="nav-conference-configuration"
                    aria-current={workspaceTab === 'configuracion' ? 'page' : undefined}
                    className={`w-full flex items-center gap-3 px-3 py-2 rounded-xl font-medium text-left transition-colors ${
                      workspaceTab === 'configuracion'
                        ? 'bg-indigo-50 text-indigo-700 font-semibold shadow-xs'
                        : 'text-slate-600 hover:bg-slate-100'
                    }`}
                  >
                    <svg
                      className="w-4 h-4 text-slate-400"
                      fill="none"
                      viewBox="0 0 24 24"
                      stroke="currentColor"
                    >
                      <path
                        strokeLinecap="round"
                        strokeLinejoin="round"
                        strokeWidth="2"
                        d="M10.325 4.317c.426-1.756 2.924-1.756 3.35 0a1.724 1.724 0 002.573 1.066c1.543-.94 3.31.826 2.37 2.37a1.724 1.724 0 001.065 2.572c1.756.426 1.756 2.924 0 3.35a1.724 1.724 0 00-1.066 2.573c.94 1.543-.826 3.31-2.37 2.37a1.724 1.724 0 00-2.572 1.065c-.426 1.756-2.924 1.756-3.35 0a1.724 1.724 0 00-2.573-1.066c-1.543.94-3.31-.826-2.37-2.37a1.724 1.724 0 00-1.065-2.572c-1.756-.426-1.756-2.924 0-3.35a1.724 1.724 0 001.066-2.573c-.94-1.543.826-3.31 2.37-2.37.996.608 2.296.07 2.572-1.065z"
                      />
                      <path
                        strokeLinecap="round"
                        strokeLinejoin="round"
                        strokeWidth="2"
                        d="M15 12a3 3 0 11-6 0 3 3 0 016 0z"
                      />
                    </svg>
                    <span>Configuración de conferencia</span>
                  </button>
                </div>
              )}
            </nav>

            {/* Perfil del Usuario Autenticado en el pie del Sidebar */}
            <div className="shrink-0 pt-4 border-t border-slate-200 flex items-center justify-between">
              <div className="flex items-center gap-2.5 text-left truncate">
                <div className="w-8 h-8 rounded-full bg-indigo-100 text-indigo-700 font-bold text-xs flex items-center justify-center flex-shrink-0">
                  {userInitials}
                </div>
                <div className="truncate">
                  <span className="text-xs font-semibold text-slate-800 block leading-tight truncate">
                    {user?.full_name || 'Usuario'}
                  </span>
                  <span className="text-[10px] text-slate-400 block truncate">
                    {roleLabel}
                  </span>
                </div>
              </div>
              <button
                type="button"
                onClick={handleLogout}
                aria-label="Cerrar sesión"
                title="Cerrar sesión"
                className="cursor-pointer rounded-lg p-1.5 text-slate-400 hover:bg-rose-50 hover:text-rose-600 transition-colors focus:outline-none focus:ring-2 focus:ring-rose-500/30 flex-shrink-0"
              >
                <svg className="w-4 h-4" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                  <path strokeLinecap="round" strokeLinejoin="round" strokeWidth="2" d="M17 16l4-4m0 0l-4-4m4 4H7m6 4v1a3 3 0 01-3 3H6a3 3 0 01-3-3V7a3 3 0 013-3h4a3 3 0 013 3v1" />
                </svg>
              </button>
            </div>
          </aside>

          {/* Área principal de contenido del Espacio de Trabajo */}
          <div data-workspace-surface className={`flex-1 flex flex-col h-full min-w-0 ${workspaceTab === 'usuarios' ? 'overflow-hidden' : 'overflow-y-auto'}`}>
            {/* Topbar del Dashboard */}
            <header className="h-14 border-b border-slate-200 bg-white px-4 sm:px-8 flex items-center justify-between sticky top-0 z-30 shrink-0">
              <div className="flex items-center gap-3">
                {/* Botón Hamburger para pantallas móviles */}
                <button
                  type="button"
                  onClick={() => setIsMobileMenuOpen(true)}
                  className="p-1.5 rounded-lg text-slate-500 hover:text-slate-800 hover:bg-slate-100 md:hidden"
                  aria-label="Abrir navegación móvil"
                >
                  <svg className="w-5 h-5" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth="2" d="M4 6h16M4 12h16M4 18h16" />
                  </svg>
                </button>

                <div className="flex items-center gap-2 text-xs text-slate-400">
                  <span className="hidden sm:inline">Espacio de Trabajo</span>
                  <span className="hidden sm:inline">/</span>
                  <span className="text-slate-800 font-medium">
                    {workspaceTab === 'articulos'
                      ? 'Catálogo de Artículos'
                      : workspaceTab === 'dashboard'
                      ? 'Dashboard analítico'
                      : workspaceTab === 'usuarios'
                      ? 'Directorio de Usuarios'
                      : workspaceTab === 'evaluaciones'
                      ? 'Mis evaluaciones'
                      : workspaceTab === 'version-corregida'
                      ? 'Versión corregida'
                      : workspaceTab === 'aval-presentacion'
                      ? 'Aval para presentación'
                      : workspaceTab === 'entrega-final'
                      ? 'Entrega final'
                      : workspaceTab === 'aval-publicacion'
                      ? 'Aval de publicación'
                      : workspaceTab === 'agenda'
                      ? 'Agenda del Evento'
                      : workspaceTab === 'configuracion'
                      ? 'Configuración de conferencia'
                      : 'Asignación de Jurados'}
                  </span>
                </div>
              </div>

              <div className="flex items-center gap-2 sm:gap-3">
                <button type="button" onClick={openMyProfile} disabled={isProfileLoading} aria-label="Abrir mi perfil" aria-busy={isProfileLoading} aria-haspopup="dialog" className="inline-flex shrink-0 items-center gap-2 rounded-lg px-2 py-2 text-xs font-semibold text-indigo-700 transition-colors hover:bg-indigo-50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-indigo-500 disabled:opacity-60 sm:px-3">
                  <UserRound className="h-4 w-4" aria-hidden="true" />
                  <span className="hidden sm:inline">{isProfileLoading ? 'Cargando…' : 'Mi perfil'}</span>
                </button>
                <div className="h-4 w-px bg-slate-200 hidden sm:block" />
                {session?.roles.length > 1 ? (
                  <label>
                    <span className="sr-only">Cambiar vista activa</span>
                    <select
                      value={role ?? ''}
                      onChange={handleActiveRoleChange}
                      aria-label="Cambiar vista activa"
                      title="Cambiar vista activa"
                      data-testid="active-role-switcher"
                      className="h-9 w-[5.5rem] rounded-lg border border-indigo-200 bg-indigo-50 px-2 text-[11px] font-semibold text-indigo-700 outline-none transition focus:border-indigo-500 focus:ring-2 focus:ring-indigo-500/20 sm:w-auto sm:min-w-[8rem]"
                    >
                      {session.roles.map((userRole) => (
                        <option key={userRole} value={userRole}>
                          {userRole === 'ADMIN' ? 'Admin' : userRole === 'COMITE' ? 'Comité' : 'Autor'}
                        </option>
                      ))}
                    </select>
                  </label>
                ) : (
                  <span className="text-[11px] font-semibold text-indigo-700 bg-indigo-50 border border-indigo-200/60 px-2 py-0.5 rounded-md">
                    {roleLabel}
                  </span>
                )}
                <button
                  type="button"
                  onClick={handleLogout}
                  className="text-xs font-medium text-slate-600 hover:text-slate-900"
                >
                  Cerrar sesión
                </button>
              </div>
            </header>

            {/* Contenido dinámico según la pestaña activa */}
            <main className={`p-4 sm:p-6 lg:p-8 max-w-7xl w-full mx-auto ${workspaceTab === 'usuarios' ? 'flex flex-1 min-h-0 flex-col' : 'space-y-6'}`}>
              {workspaceTab === 'author-dashboard' && role === 'AUTOR' && (
                <Suspense
                  fallback={
                    <div className="rounded-2xl border border-slate-200 bg-white p-6 text-sm text-slate-500" role="status">
                      Loading author dashboard...
                    </div>
                  }
                >
                  <AuthorDashboardView
                    onStartSubmission={() => setIsSubmissionOpen(true)}
                    onNavigateToCorrection={() => navigateTo('workspace', 'version-corregida')}
                    onNavigateToFinal={() => navigateTo('workspace', 'entrega-final')}
                  />
                </Suspense>
              )}
              {workspaceTab === 'dashboard' && canAccessAnalyticsDashboard && (
                <Suspense
                  fallback={
                    <div className="rounded-2xl border border-slate-200 bg-white p-6 text-sm text-slate-500" role="status">
                      Cargando dashboard analítico...
                    </div>
                  }
                >
                  <AdminCommitteeDashboardView />
                </Suspense>
              )}

              {workspaceTab === 'articulos' && (
                  <>
                    {role === 'AUTOR' && <div className="flex justify-end"><button type="button" onClick={() => setIsSubmissionOpen(true)} className="rounded-lg bg-indigo-600 px-4 py-2 text-sm font-semibold text-white hover:bg-indigo-700">Postular artículo</button></div>}
                    <ArticleCatalogView />
                  </>
              )}

              {workspaceTab === 'jurados' && (
                <div className="block min-w-0">
                  <ReviewerAssignmentPanel />
                </div>
              )}

              {workspaceTab === 'evaluaciones' && role === 'COMITE' && (
                <ReviewerAssignmentsView />
              )}

              {workspaceTab === 'version-corregida' && role === 'AUTOR' && (
                <CorrectedSubmissionView />
              )}

              {workspaceTab === 'aval-presentacion' && role === 'COMITE' && (
                <PresentationAvalView />
              )}

              {workspaceTab === 'entrega-final' && role === 'AUTOR' && (
                <FinalSubmissionView />
              )}

              {workspaceTab === 'aval-publicacion' && canAccessPublicationAval && (
                <PublicationAvalView />
              )}

              {workspaceTab === 'agenda' && role === 'COMITE' && (
                <ScheduleConfigWizard />
              )}

              {workspaceTab === 'configuracion' && canManageConference && (
                <ConferenceSettingsView />
              )}

              {workspaceTab === 'usuarios' && (
                <>

                  <UserListView key={`${lastCreatedUser?.id ?? 'directory'}-${directoryVersion}`} embedded onToggleUserStatus={["ADMIN", "COMITE"].includes(role) ? setDeactivationTarget : undefined} canToggleUserStatus={(target) => ["ADMIN", "COMITE"].includes(role) && target.id !== currentUserId && target.is_active} headerAction={canManageUsers ? <button type="button" onClick={() => setIsAdminModalOpen(true)} className="inline-flex shrink-0 items-center gap-2 rounded-xl bg-indigo-600 px-4 py-2.5 text-sm font-medium text-white shadow-sm transition hover:bg-indigo-700 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-indigo-500 focus-visible:ring-offset-2"><span aria-hidden="true">+</span> Añadir usuario</button> : null} loadUsers={loadConfiguredUsers} onEditProfile={(target) => { if (target.id === currentUserId || ["ADMIN", "COMITE"].includes(role)) setProfileTarget(target); }} canEditProfile={(target) => target.is_active && (target.id === currentUserId || ["ADMIN", "COMITE"].includes(role))} />
                </>
              )}
            </main>

            {/* Modal Flotante de Creación de Usuario */}
            {isAdminModalOpen && (
              <UserCreationForm
                mode="admin"
                currentUserRoles={session?.roles ?? []}
                isModal={true}
                onCancel={() => setIsAdminModalOpen(false)}
                onSuccess={(newUser) => {
                  setLastCreatedUser(newUser);
                  setIsAdminModalOpen(false);
                }}
              />
            )}
          </div>
        </div>
      )}
    </div>
  );
}

export default App;
