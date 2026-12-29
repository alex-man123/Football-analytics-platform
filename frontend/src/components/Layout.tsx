import { useEffect, useRef, type MouseEvent } from "react";
import { Link, NavLink, Outlet, ScrollRestoration, useLocation } from "react-router";

import { useApi } from "../api/useApi";
import type { LeaguesState } from "../leagues";
import { FreshnessBanner } from "./FreshnessBanner";
import { SystemStatus } from "./SystemStatus";

const MENU = [
  { to: "/", text: "Dashboard" },
  { to: "/fixtures", text: "Fixtures" },
  { to: "/predictions", text: "Predictions" },
];

function menuClass({ isActive }: { isActive: boolean }) {
  // The line under the active page does not depend on seeing colours.
  const active = isActive ? "border-slate-900 font-medium" : "border-transparent text-slate-600";
  return `border-b-2 py-1 hover:text-slate-900 ${active}`;
}

/** The parts around every page. It stays in place while the pages change. */
export function Layout() {
  // Read once, here, because this part stays in place while the pages change.
  const leagues: LeaguesState = useApi("/api/v1/leagues", {});
  const main = useRef<HTMLElement>(null);
  const { pathname } = useLocation();
  const shownPath = useRef(pathname);

  // Moves the keyboard and the screen reader to the new page, as a real page load would.
  // Only the path counts: a filter in the address must not take the focus from its control.
  useEffect(() => {
    if (shownPath.current === pathname) return;
    shownPath.current = pathname;
    main.current?.querySelector("h1")?.focus({ preventScroll: true });
  }, [pathname]);

  function skipToContent(event: MouseEvent) {
    // Without "#content" in the address, which would need one more click on "Back".
    event.preventDefault();
    main.current?.focus();
  }

  return (
    <div className="flex min-h-screen flex-col bg-slate-50 text-slate-900">
      <a
        href="#content"
        onClick={skipToContent}
        className="sr-only focus:not-sr-only focus:absolute focus:left-4 focus:top-4 focus:bg-white focus:px-4 focus:py-2"
      >
        Skip to content
      </a>
      <header className="border-b border-slate-200 bg-white">
        <div className="mx-auto flex max-w-5xl flex-wrap items-center gap-x-8 gap-y-2 px-4 py-4">
          <Link to="/" className="text-lg font-semibold">AI Sports Predictor</Link>
          <nav aria-label="Main" className="flex flex-wrap gap-x-6">
            {MENU.map(({ to, text }) => (
              <NavLink key={to} to={to} className={menuClass}>{text}</NavLink>
            ))}
          </nav>
        </div>
      </header>
      <FreshnessBanner state={leagues} />
      <main id="content" ref={main} tabIndex={-1} className="mx-auto w-full max-w-5xl flex-1 px-4 py-8">
        <Outlet context={leagues} />
      </main>
      <footer className="border-t border-slate-200 bg-white">
        <div className="mx-auto max-w-5xl px-4 py-4">
          <div className="max-w-md">
            <SystemStatus />
          </div>
        </div>
      </footer>
      <ScrollRestoration />
    </div>
  );
}
