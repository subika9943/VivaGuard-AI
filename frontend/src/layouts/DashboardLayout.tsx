import React, { useCallback, useEffect, useState } from 'react';
import { Outlet } from 'react-router-dom';
import { Navbar } from '../components/Navbar';
import { NavItem, Sidebar } from '../components/Sidebar';
import { useEventWebSocket } from '../hooks/useWebSocket';
import { apiRequest } from '../services/api';
import { NotificationItem, UserRole } from '../types';

interface DashboardLayoutProps {
  role: UserRole;
  navItems: NavItem[];
  wsRoom?: string;
}

export const DashboardLayout: React.FC<DashboardLayoutProps> = ({
  role,
  navItems,
  wsRoom = 'global',
}) => {
  const [mobileOpen, setMobileOpen] = useState(false);
  const [notifications, setNotifications] = useState<NotificationItem[]>([]);

  const loadNotifications = useCallback(async () => {
    try {
      const data = await apiRequest<NotificationItem[]>('/api/notifications/');
      setNotifications(data);
    } catch {
      // ignore
    }
  }, []);

  useEffect(() => {
    loadNotifications();
  }, [loadNotifications]);

  const { connected } = useEventWebSocket(wsRoom, () => {
    loadNotifications();
  });

  return (
    <div className="flex min-h-screen bg-slate-50 text-slate-900 dark:bg-[#070D19] dark:text-slate-100">
      <Sidebar role={role} items={navItems} mobileOpen={mobileOpen} onClose={() => setMobileOpen(false)} />
      <div className="flex min-w-0 flex-1 flex-col">
        <Navbar
          onOpenMobileNav={() => setMobileOpen(true)}
          wsConnected={connected}
          notifications={notifications}
          onRefreshNotifications={loadNotifications}
        />
        <main className="flex-1 p-4 sm:p-6 lg:p-8">
          <Outlet />
        </main>
      </div>
    </div>
  );
};
