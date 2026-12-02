import type { IconName } from "../../routes";

type Name = IconName | "menu" | "close" | "prev" | "next" | "pause" | "play" | "upload" | "download" | "arrow";

const PATHS: Record<Name, string> = {
  home: "M3 11.5 12 4l9 7.5M5.5 9.5V20h13V9.5",
  camera: "M4 8h3l1.6-2.4h6.8L17 8h3v11H4zM12 17a3.6 3.6 0 1 0 0-7.2 3.6 3.6 0 0 0 0 7.2Z",
  spectrum: "M3 18c2.5 0 3-10 5.5-10S11 16 13.5 16 16 6 18.5 6 21 12 21 12M3 21h18",
  library: "M5 4h4v16H5zM10 4h4v16h-4zM15.5 5l3.7-.9 3.3 15.5-3.7.9z",
  learn: "M2.5 9 12 4.5 21.5 9 12 13.5zM6 11v5c3.6 2.6 8.4 2.6 12 0v-5M21.5 9v6",
  menu: "M4 7h16M4 12h16M4 17h16",
  close: "M6 6l12 12M18 6 6 18",
  prev: "M15 5l-7 7 7 7",
  next: "M9 5l7 7-7 7",
  pause: "M8 5v14M16 5v14",
  play: "M7 5l12 7-12 7z",
  upload: "M12 16V4m0 0L7 9m5-5 5 5M4 16v4h16v-4",
  download: "M12 4v12m0 0-5-5m5 5 5-5M4 20h16",
  arrow: "M5 12h14m0 0-6-6m6 6-6 6",
};

export function Icon({ name, size = 20 }: { name: Name; size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor"
         strokeWidth={1.7} strokeLinecap="round" strokeLinejoin="round" aria-hidden="true" focusable="false">
      <path d={PATHS[name]} />
    </svg>
  );
}
