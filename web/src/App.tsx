import { Navigate, Route, Routes } from 'react-router-dom';
import DashboardShell from './components/layout/DashboardShell';
import Landing from './pages/Landing';
import Login from './pages/Login';
import Signup from './pages/Signup';
import Approvals from './pages/dashboard/Approvals';
import Inventory from './pages/dashboard/Inventory';
import Orders from './pages/dashboard/Orders';
import Oven from './pages/dashboard/Oven';
import Overview from './pages/dashboard/Overview';
import TryIt from './pages/dashboard/TryIt';

export default function App() {
  return (
    <Routes>
      <Route path="/" element={<Landing />} />
      <Route path="/login" element={<Login />} />
      <Route path="/signup" element={<Signup />} />
      <Route path="/dashboard" element={<DashboardShell />}>
        <Route index element={<Overview />} />
        <Route path="approvals" element={<Approvals />} />
        <Route path="orders" element={<Orders />} />
        <Route path="oven" element={<Oven />} />
        <Route path="inventory" element={<Inventory />} />
        <Route path="try" element={<TryIt />} />
      </Route>
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  );
}
