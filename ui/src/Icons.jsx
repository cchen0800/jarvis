/* The OS icon set. Stroked, 24px grid, one weight. No emoji anywhere. */
const P = {
  home: 'M3 10.5 12 3l9 7.5|M5.5 9.5V20h13V9.5|M9.5 20v-5.5h5V20',
  rooms: 'M4 20V9.5L12 4l8 5.5V20|M9.5 20v-6h5v6',
  money: 'M4 18V9|M9.5 18V5|M15 18v-7|M20.5 18V7|M3 21h18',
  voice: 'M5.5 12a6.5 6.5 0 0 0 13 0|M12 18.5V21',
  auto: 'M4 7h9|M17 7h3|M4 17h4|M12 17h8',
  wifi: 'M2 8.5a15 15 0 0 1 20 0|M5 12a10.5 10.5 0 0 1 14 0|M8.5 15.5a5.5 5.5 0 0 1 7 0',
  gear: 'M12 2v3M12 19v3M2 12h3M19 12h3M4.9 4.9 7 7M17 17l2.1 2.1M19.1 4.9 17 7M7 17l-2.1 2.1',
  bulb: 'M9 18h6|M10 21h4|M12 3a6 6 0 0 1 3.6 10.8c-.6.5-.9 1-1 1.7H9.4c-.1-.7-.4-1.2-1-1.7A6 6 0 0 1 12 3z',
  tv: 'M8 21h8',
  clock: 'M12 7v5.2l3.2 2',
  moon: 'M20 14.5A8.5 8.5 0 0 1 9.5 4a8.5 8.5 0 1 0 10.5 10.5z',
  sun: 'M12 2v2.5M12 19.5V22M2 12h2.5M19.5 12H22M5 5l1.8 1.8M17.2 17.2 19 19M19 5l-1.8 1.8M6.8 17.2 5 19',
  play: 'M8 5.5v13l11-6.5z',
  pause: 'M9 5v14M15 5v14',
  next: 'M6 5.5v13l9-6.5z|M18 5v14',
  lock: 'M8 10V7a4 4 0 0 1 8 0v3',
  arw: 'M5 12h13|M12 6l6 6-6 6',
  spark: 'M12 3l1.8 5.2L19 10l-5.2 1.8L12 17l-1.8-5.2L5 10l5.2-1.8z',
  cpu: 'M11 2v3M15 2v3M11 19v3M15 19v3M2 11h3M2 15h3M19 11h3M19 15h3',
  cloud: 'M7 18a4 4 0 0 1-.4-8 5.5 5.5 0 0 1 10.6 1.3A3.5 3.5 0 0 1 17 18z',
  eye: 'M2 12s3.8-6 10-6 10 6 10 6-3.8 6-10 6-10-6-10-6z',
  wave: 'M3 12h2l2-6 3 12 3-9 2.5 5 2-2H21',
  film: 'M8 5v14M16 5v14M3 12h18',
  speaker: 'M12 7h.01',
  bell: 'M18 15V10a6 6 0 0 0-12 0v5l-2 3h16z|M10 21h4',
}

/* the few icons that need a shape a path cannot give cheaply */
const EXTRA = {
  media: <><circle cx="7" cy="18" r="3" /><circle cx="18" cy="16" r="3" /><path d="M10 18V6l11-2v12" /></>,
  systems: <><rect x="4" y="4" width="16" height="16" rx="2" /><rect x="9" y="9" width="6" height="6" rx="1" /></>,
  voice: <rect x="9" y="3" width="6" height="11" rx="3" />,
  auto: <><circle cx="15" cy="7" r="2" /><circle cx="10" cy="17" r="2" /></>,
  gear: <circle cx="12" cy="12" r="3" />,
  tv: <rect x="3" y="4" width="18" height="13" rx="2" />,
  clock: <circle cx="12" cy="12" r="9" />,
  lock: <rect x="4" y="10" width="16" height="11" rx="2" />,
  cpu: <rect x="7" y="7" width="10" height="10" rx="1.5" />,
  eye: <circle cx="12" cy="12" r="2.6" />,
  wifi: <circle cx="12" cy="19" r="1" />,
  film: <rect x="3" y="5" width="18" height="14" rx="2" />,
  speaker: <><rect x="6" y="3" width="12" height="18" rx="3" /><circle cx="12" cy="14" r="3" /></>,
  run: <><circle cx="13.5" cy="4.5" r="1.6" /><path d="M9 20l2.5-5-2-3 3-4 2.5 3.5H18" /><path d="M11.5 12 7 11l-2 4" /></>,
}

export default function Icon({ name, className }) {
  const paths = (P[name] || '').split('|').filter(Boolean)
  return (
    <svg className={className} viewBox="0 0 24 24" fill="none" stroke="currentColor"
      strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round">
      {EXTRA[name] || null}
      {paths.map((d, i) => <path key={i} d={d} />)}
    </svg>
  )
}
