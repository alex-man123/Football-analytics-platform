import type { RouteObject } from "react-router";

import { Layout } from "./components/Layout";
import { CrashPage } from "./pages/CrashPage";
import { DashboardPage } from "./pages/DashboardPage";
import { FixturesPage } from "./pages/FixturesPage";
import { MatchPage } from "./pages/MatchPage";
import { NotFoundPage } from "./pages/NotFoundPage";
import { PredictionsPage } from "./pages/PredictionsPage";

/** The router only chooses the page. Data is read by the pages, through useApi. */
export const routes: RouteObject[] = [
  {
    element: <Layout />,
    children: [
      {
        // Inside the layout, so the menu still works when a page stops with an error.
        errorElement: <CrashPage />,
        children: [
          { path: "/", element: <DashboardPage /> },
          { path: "/fixtures", element: <FixturesPage /> },
          { path: "/matches/:id", element: <MatchPage /> },
          { path: "/predictions", element: <PredictionsPage /> },
          { path: "*", element: <NotFoundPage /> },
        ],
      },
    ],
  },
];
