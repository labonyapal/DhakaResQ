import { Suspense, lazy } from "react";
import { BrowserRouter, Route, Routes } from "react-router-dom";
import Layout from "./components/Layout";
import { Spinner } from "./components/ui";
import { ScenarioProvider } from "./hooks/useScenario";
import A3Gate from "./mode/A3Gate";
import { ModeProvider } from "./mode/ModeContext";

// Route-level code splitting keeps the initial bundle small (map + charts load on demand).
const DashboardPage = lazy(() => import("./pages/DashboardPage"));
const MapPage = lazy(() => import("./pages/MapPage"));
const IncidentsPage = lazy(() => import("./pages/IncidentsPage"));
const ResourcesPage = lazy(() => import("./pages/ResourcesPage"));
const AllocationPage = lazy(() => import("./pages/AllocationPage"));
const DispatchPage = lazy(() => import("./pages/DispatchPage"));
const ComparisonPage = lazy(() => import("./pages/ComparisonPage"));
// Assignment 3 (optional mode, gated; loaded only when visited)
const A3GamePage = lazy(() => import("./features/assignment3/A3GamePage"));
const A3SearchLabPage = lazy(() => import("./features/assignment3/A3SearchLabPage"));
const A3BenchmarksPage = lazy(() => import("./features/assignment3/A3BenchmarksPage"));

const page = (el: React.ReactNode) => (
  <Suspense fallback={<div className="grid h-full place-items-center"><Spinner /></div>}>{el}</Suspense>
);

export default function App() {
  return (
    <ModeProvider initial="a2">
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
            <Route path="a3" element={<A3Gate>{page(<A3GamePage />)}</A3Gate>} />
            <Route path="a3/search" element={<A3Gate>{page(<A3SearchLabPage />)}</A3Gate>} />
            <Route path="a3/benchmarks" element={<A3Gate>{page(<A3BenchmarksPage />)}</A3Gate>} />
          </Route>
        </Routes>
      </BrowserRouter>
    </ScenarioProvider>
    </ModeProvider>
  );
}
