import { Route, Routes } from "react-router";

import { AppShell } from "./components/layout/AppShell";
import { ExplorePage } from "./pages/ExplorePage";
import { HomePage } from "./pages/HomePage";
import { LearnPage } from "./pages/LearnPage";
import { NotFoundPage } from "./pages/NotFoundPage";
import { PhotographPage } from "./pages/PhotographPage";
import { SpectrumPage } from "./pages/SpectrumPage";
import { ROUTES } from "./routes";

/** All routes inside the persistent shell. Wrapped in a router by main.tsx (or tests). */
export function AppRoutes() {
  return (
    <Routes>
      <Route element={<AppShell />}>
        <Route index element={<HomePage />} />
        <Route path={ROUTES.photograph} element={<PhotographPage />} />
        <Route path={ROUTES.spectrum} element={<SpectrumPage />} />
        <Route path={ROUTES.explore} element={<ExplorePage />} />
        <Route path={ROUTES.learn} element={<LearnPage />} />
        <Route path="*" element={<NotFoundPage />} />
      </Route>
    </Routes>
  );
}
