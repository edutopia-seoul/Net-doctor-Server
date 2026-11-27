const paths = {
  overview: 'M3 3h7v7H3z M14 3h7v7h-7z M3 14h7v7H3z M14 14h7v7h-7z',
  measurement: 'M4 4h16v16H4z M8 8h8 M8 12h8 M8 16h4',
  diagnosis: 'M12 3v3 M12 18v3 M3 12h3 M18 12h3 M7 7h10v10H7z M10 10h4v4h-4z',
  history: 'M4 20h17 M4 20V4 M7 15l4-5 4 3 5-7',
  refresh: 'M20 7v5h-5 M4 17v-5h5 M6.2 7a7 7 0 0 1 11.6-1L20 9 M4 15l2.2 3A7 7 0 0 0 17.8 17',
  sun: 'M12 3v2 M12 19v2 M3 12h2 M19 12h2 M5.6 5.6L7 7 M17 17l1.4 1.4 M5.6 18.4L7 17 M17 7l1.4-1.4 M16 12a4 4 0 1 1-8 0 4 4 0 0 1 8 0',
  moon: 'M20 14a8 8 0 0 1-10-10 8 8 0 1 0 10 10z',
  settings: 'M4 7h16 M4 17h16 M8 4v6 M16 14v6',
  arrow: 'M5 12h14 M14 7l5 5-5 5',
  chevron: 'M8 5l7 7-7 7',
  network: 'M3 12h4l3-7 4 14 3-7h4',
  shield: 'M12 3l8 3v6c0 5-8 9-8 9s-8-4-8-9V6z M8 12l3 3 5-6',
};

export default function Icon({ name, className = '' }) {
  return <svg className={`icon ${className}`} width="18" height="18" viewBox="0 0 24 24" fill="none"
    stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
    <path d={paths[name] || paths.network} />
  </svg>;
}
