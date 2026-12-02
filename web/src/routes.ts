export const ROUTES = {
  home: "/",
  photograph: "/analyse/photograph",
  spectrum: "/analyse/spectrum",
  explore: "/explore",
  learn: "/learn",
} as const;

export type IconName = "home" | "camera" | "spectrum" | "library" | "learn";

export interface NavItem {
  to: string;
  label: string;
  icon: IconName;
}

export interface NavSection {
  title: string | null;
  items: NavItem[];
}

/** Navigation in display order. */
export const NAV_SECTIONS: NavSection[] = [
  { title: null, items: [{ to: ROUTES.home, label: "Home", icon: "home" }] },
  {
    title: "Analyse",
    items: [
      { to: ROUTES.photograph, label: "Planetary Photograph", icon: "camera" },
      { to: ROUTES.spectrum, label: "Reflectance Spectrum", icon: "spectrum" },
    ],
  },
  { title: "Explore", items: [{ to: ROUTES.explore, label: "Reference Library", icon: "library" }] },
  { title: "Learn", items: [{ to: ROUTES.learn, label: "Methods and Sources", icon: "learn" }] },
];
