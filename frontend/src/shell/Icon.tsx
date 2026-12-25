// The few icons of the app, drawn as lines on a 24 by 24 grid. They take the colour of the text around
// them. Each stands next to a word, so screen readers skip them.

const PATHS = {
  home: "M4 11.5 12 5l8 6.5V19a1 1 0 0 1-1 1h-4.5v-5h-5v5H5a1 1 0 0 1-1-1z",
  phone:
    "M7 4h2.5l1.5 4.5-2 1.5a11 11 0 0 0 5 5l1.5-2 4.5 1.5V17a3 3 0 0 1-3 3A13 13 0 0 1 4 7a3 3 0 0 1 3-3z",
  calls: "M12 7.5V12l3 2M4.5 12a7.5 7.5 0 1 0 2.5-5.6M4.5 4.5v3.5H8",
  customers:
    "M9 11.5a3.25 3.25 0 1 0 0-6.5 3.25 3.25 0 0 0 0 6.5zM3 19c.4-3 2.8-5 6-5s5.6 2 6 5M15.5 5.300a3.25 3.25 0 0 1 0 6M17.5 14.400c1.9.7 3.2 2.4 3.5 4.6",
  team: "M12 4l7 2.500V12c0 4-2.8 6.8-7 8-4.2-1.2-7-4-7-8V6.500zM9 12l2.2 2.200L15.2 10",
  settings:
    "M4 7h9M17 7h3M4 17h3M11 17h9M15 9.250a2.25 2.25 0 1 0 0-4.5 2.25 2.25 0 0 0 0 4.5zM9 19.250a2.250 2.25 0 1 0 0-4.5 2.25 2.25 0 0 0 0 4.5z",
  plug: "M9 3.5V8M15 3.5V8M6.5 8h11v3.5a5.5 5.5 0 0 1-11 0zM12 17v3.5",
  search: "M10.5 17a6.5 6.5 0 1 0 0-13 6.5 6.5 0 0 0 0 13zM15.5 15.5 20 20",
  person: "M12 12a4 4 0 1 0 0-8 4 4 0 0 0 0 8zM4.5 20c.7-3.5 3.6-5.5 7.5-5.500s6.8 2 7.5 5.5",
  close: "M6 6l12 12M18 6 6 18",
  check: "M5 12.5 10 17.5 19 7",
  play: "M8 5v14l11-7z",
  pause: "M8 5v14M16 5v14",
  arrow: "M5 12h14M13 6l6 6-6 6",
} as const;

export type IconName = keyof typeof PATHS;

export function Icon({ name }: { name: IconName }) {
  return (
    <svg className="icon" viewBox="0 0 24 24" aria-hidden="true">
      <path d={PATHS[name]} />
    </svg>
  );
}
