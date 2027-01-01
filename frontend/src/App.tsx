import { useQuery } from "@tanstack/react-query";
import { Navigate, Route, Routes } from "react-router-dom";

import { api } from "./api/client";
import type { Me } from "./api/types";
import Layout from "./components/Layout";
import AdminOverview from "./pages/AdminOverview";
import Banks from "./pages/Banks";
import CasePage from "./pages/CasePage";
import Cases from "./pages/Cases";
import Documents from "./pages/Documents";
import Freezes from "./pages/Freezes";
import Login from "./pages/Login";
import Notices from "./pages/Notices";
import Pending from "./pages/Pending";
import Signup from "./pages/Signup";

export default function App() {
  const me = useQuery({ queryKey: ["me"], queryFn: () => api.get<Me>("/me") });

  if (me.isLoading) return <p className="p-8 text-slate-500">Loading…</p>;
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

  return (
    <Layout me={user}>
      <Routes>
        <Route path="/" element={<Navigate to={user.role === "ADMIN" ? "/admin" : "/cases"} replace />} />
        {user.role === "ADMIN" && <Route path="/admin" element={<AdminOverview />} />}
        {user.role === "ADMIN" && <Route path="/banks" element={<Banks />} />}
        <Route path="/cases" element={<Cases />} />
        <Route path="/cases/:caseUid" element={<CasePage />} />
        <Route path="/freezes" element={<Freezes />} />
        <Route path="/notices" element={<Notices me={user} />} />
        <Route path="/documents" element={<Documents />} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </Layout>
  );
}
