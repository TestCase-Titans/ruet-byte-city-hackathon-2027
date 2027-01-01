import { useQuery } from "@tanstack/react-query";
import { Navigate, Route, Routes } from "react-router-dom";

import { api } from "./api/client";
import type { Me } from "./api/types";
import { SunIcon } from "./components/icons";
import Layout from "./components/Layout";
import AdminOverview from "./pages/AdminOverview";
import Banks from "./pages/Banks";
import CasePage from "./pages/CasePage";
import Cases from "./pages/Cases";
import Dashboard from "./pages/Dashboard";
import Documents from "./pages/Documents";
import Freezes from "./pages/Freezes";
import Login from "./pages/Login";
import Notices from "./pages/Notices";
import Pending from "./pages/Pending";
import Signup from "./pages/Signup";

export default function App() {
  const me = useQuery({ queryKey: ["me"], queryFn: () => api.get<Me>("/me") });

  // Only the first check shows the loader. A later one (on tab focus) must keep the sign-in form
  // on screen, or what the user typed is lost.
  if (!me.isFetched) {
    return (
      <div className="flex h-full items-center justify-center gap-3 text-slate-500">
        <SunIcon className="h-5 w-5 animate-spin text-amber-500" /> Loading Golden Hour…
      </div>
    );
  }
  const user = me.data;

  if (!user) {
    return (
      <Routes>
        <Route path="/signup" element={<Signup />} />
        <Route path="*" element={<Login />} />
      </Routes>
    );
  }
  const active = user.role === "ADMIN" || (user.status === "APPROVED" && user.bank_status === "APPROVED");
  if (!active) return <Pending me={user} />;

  const isAdmin = user.role === "ADMIN";
  return (
    <Layout me={user}>
      <Routes>
        <Route path="/" element={<Navigate to={isAdmin ? "/admin" : "/dashboard"} replace />} />
        {isAdmin && <Route path="/admin" element={<AdminOverview />} />}
        {isAdmin && <Route path="/banks" element={<Banks />} />}
        {!isAdmin && <Route path="/dashboard" element={<Dashboard me={user} />} />}
        <Route path="/cases" element={<Cases me={user} />} />
        <Route path="/cases/:caseUid" element={<CasePage me={user} />} />
        <Route path="/freezes" element={<Freezes me={user} />} />
        <Route path="/notices" element={<Notices me={user} />} />
        <Route path="/documents" element={<Documents />} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </Layout>
  );
}
