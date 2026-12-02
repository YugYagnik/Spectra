import { useEffect, useRef, useState } from "react";
import { Link, NavLink, Outlet, useLocation } from "react-router";

import { NAV_SECTIONS, ROUTES } from "../../routes";
import { ErrorBoundary } from "../ui/ErrorBoundary";
import { Icon } from "../ui/Icon";
import { ApiStatus } from "./ApiStatus";
import { BrandMark } from "./BrandMark";

/**
 * Persistent layout: sidebar navigation (a drawer on narrow screens), the
 * routed page, and the attribution footer.
 */
export function AppShell() {
  const location = useLocation();
  const [menuOpen, setMenuOpen] = useState(false);
  const menuButton = useRef<HTMLButtonElement>(null);
  const firstLink = useRef<HTMLAnchorElement>(null);
  const isHome = location.pathname === ROUTES.home;

  // Close the drawer after navigating.
  useEffect(() => {
    setMenuOpen(false);
  }, [location.pathname]);

  // Escape closes the drawer and returns focus to the menu button.
  useEffect(() => {
    if (!menuOpen) return;
    firstLink.current?.focus();
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        setMenuOpen(false);
        menuButton.current?.focus();
      }
    };
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [menuOpen]);

  // Move focus to the main region and scroll to top on page change.
  const main = useRef<HTMLElement>(null);
  const first = useRef(true);
  useEffect(() => {
    if (first.current) {
      first.current = false;
      return;
    }
    window.scrollTo?.({ top: 0 });
    main.current?.focus({ preventScroll: true });
  }, [location.pathname]);

  let linkIndex = 0;
  return (
    <div className="shell">
      <a className="skip-link" href="#main">Skip to content</a>

      <header className="topbar">
        <Link to={ROUTES.home} className="brand" aria-label="Spectra home">
          <BrandMark size={30} /> Spectra
        </Link>
        <button
          ref={menuButton}
          type="button"
          className="icon-btn"
          aria-label={menuOpen ? "Close navigation menu" : "Open navigation menu"}
          aria-expanded={menuOpen}
          aria-controls="site-nav"
          onClick={() => setMenuOpen((o) => !o)}
        >
          <Icon name={menuOpen ? "close" : "menu"} />
        </button>
      </header>

      <div className="drawer-backdrop" data-open={menuOpen} onClick={() => setMenuOpen(false)}
           aria-hidden="true" />

      <aside className="sidebar" id="site-nav" data-open={menuOpen} aria-label="Site">
        <Link to={ROUTES.home} className="brand" aria-label="Spectra home">
          <BrandMark size={34} /> Spectra
        </Link>
        <nav className="nav" aria-label="Main navigation">
          {NAV_SECTIONS.map((section) => (
            <div key={section.title ?? "top"}>
              {section.title && <p className="nav-section-title">{section.title}</p>}
              <ul>
                {section.items.map((item) => {
                  const ref = linkIndex++ === 0 ? firstLink : undefined;
                  return (
                    <li key={item.to}>
                      <NavLink ref={ref} to={item.to} end={item.to === ROUTES.home} className="nav-link">
                        <Icon name={item.icon} /> {item.label}
                      </NavLink>
                    </li>
                  );
                })}
              </ul>
            </div>
          ))}
        </nav>
        <div className="sidebar-footer">
          <ApiStatus />
        </div>
      </aside>

      <div className="main">
        <main id="main" ref={main} tabIndex={-1} className={isHome ? "main-inner main-inner--wide" : "main-inner"}
              style={{ outline: "none" }}>
          <ErrorBoundary key={location.pathname}>
            <Outlet />
          </ErrorBoundary>
        </main>
        <footer className="site-footer">
          <p>
            Spectra · Explore planetary worlds through images and spectra. Experimental research software.
          </p>
          <p>
            Reference spectra: <a href="https://doi.org/10.3133/ds1035">USGS Spectral Library Version 7</a>{" "}
            (Kokaly et al., 2017), data release{" "}
            <a href="https://doi.org/10.5066/F7RR1WDJ">10.5066/F7RR1WDJ</a>. US public domain.
          </p>
        </footer>
      </div>
    </div>
  );
}
