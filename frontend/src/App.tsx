import { Suspense, lazy } from "react";
import { BrowserRouter, Route, Routes } from "react-router-dom";
import Layout from "./components/Layout";
import { Spinner } from "./components/ui";
import { ScenarioProvider } from "./hooks/useScenario";

// Route-level code splitting keeps the initial bundle small (map + charts load on demand).
const DashboardPage = lazy(() => import("./pages/DashboardPage"));
const MapPage = lazy(() => import("./pages/MapPage"));
const IncidentsPage = lazy(() => import("./pages/IncidentsPage"));
const ResourcesPage = lazy(() => import("./pages/ResourcesPage"));
const AllocationPage = lazy(() => import("./pages/AllocationPage"));
const DispatchPage = lazy(() => import("./pages/DispatchPage"));
const ComparisonPage = lazy(() => import("./pages/ComparisonPage"));

const page = (el: React.ReactNode) => (
  <Suspense fallback={<div className="grid h-full place-items-center"><Spinner /></div>}>{el}</Suspense>
);

export default function App() {
  return (
    <ScenarioProvider>
      <BrowserRouter>
        <Routes>
          <Route element={<Layout />}>
            <Route index element={page(<DashboardPage />)} />
            <Route path="map" element={page(<MapPage />)} />
            <Route path="incidents" element={page(<IncidentsPage />)} />
            <Route path="resources" element={page(<ResourcesPage />)} />
            <Route path="allocation" element={page(<AllocationPage />)} />
            <Route path="dispatch" element={page(<DispatchPage />)} />
            <Route path="comparison" element={page(<ComparisonPage />)} />
          </Route>
        </Routes>
      </BrowserRouter>
    </ScenarioProvider>
  );
}
