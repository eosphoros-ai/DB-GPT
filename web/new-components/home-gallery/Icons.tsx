const paths = {
  report: 'M6 3h9l5 5v11a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2ZM14 3v6h6M8 17v-4m4 4v-7m4 7v-2',
  grid: 'M5 4h5v6H3V6a2 2 0 0 1 2-2Zm9 0h5a2 2 0 0 1 2 2v9h-7ZM3 14h7v6H5a2 2 0 0 1-2-2Zm11 5h7',
  table: 'M4 3.5h16q1 0 1 1v15q0 1-1 1H4q-1 0-1-1v-15q0-1 1-1ZM3 9h18M3 15h18M9 9v11m6-11v11',
  searchDb:
    'M3 6a7.5 3.3 0 1 0 15 0A7.5 3.3 0 1 0 3 6M3 6v11q0 3 6 3.3M18 6v3.5M3 11.5q0 2.5 5.7 3M12 15.5a3.8 3.8 0 1 0 7.6 0 3.8 3.8 0 1 0-7.6 0Zm6.6 2.9 3.2 3.2',
  external: 'M5.5 18.5 18 6M7 6h11v11',
  code: 'M7 7l-5 5 5 5M17 7l5 5-5 5M14 4l-4 16',
  upload: 'M12 16V3m-5 5 5-5 5 5M3 15v4a2 2 0 0 0 2 2h14a2 2 0 0 0 2-2v-4',
  download: 'M12 3v13m-5-5 5 5 5-5M3 15v4a2 2 0 0 0 2 2h14a2 2 0 0 0 2-2v-4',
  undo: 'M3 4v6h6M3.4 9.5a9 9 0 1 1 .9 7',
  bulb: 'M9 17c0-3-4-4.4-4-8a7 7 0 0 1 14 0c0 3.6-4 5-4 8ZM10 21h4',
  copy: 'M9 8h10q2 0 2 2v9q0 2-2 2h-9q-2 0-2-2v-9q0-2 1-2ZM4.5 16Q3 16 3 14.5V5q0-2 2-2h9q2 0 2 1.5',
  pen: 'M4 16 16 4a2.8 2.8 0 0 1 4 4L8 20l-5 1ZM14.5 5.5l4 4',
  check: 'M4 12l5 5L20 6',
  plus: 'M5 12h14M12 5v14',
  file: 'M14 2H5v20h14V7z M14 2v5h5M8 12h8m-8 4h6',
  scales: 'M12 3v17m-5 1h10M3 7l18-2M5 7l-3 8h6L5 7m14-2-3 8h6l-3-8M2 15q3 4 6 0m8-2q3 4 6 0',
  bolt: 'M13 2L3 14h8l-1 8L21 9h-9Z',
  left: 'M14.5 5.5 8 12l6.5 6.5',
  right: 'M9.5 5.5 16 12l-6.5 6.5',
  arrow: 'M4 12h16m-6-6 6 6-6 6',
  close: 'M6 6l12 12M18 6 6 18',
  shuffle: 'M3 6h2c6 0 6 12 13 12h3m-4-4 4 4-4 4M3 18h2c2 0 3-1 4.5-3.5m5-7C16 6 17 6 21 6m-4-4 4 4-4 4',
  bookmark: 'M6.5 3.2h11a1 1 0 0 1 1 1v16.6L12 16.4l-6.5 4.4V4.2a1 1 0 0 1 1-1Z',
  db: 'M4 6a8 3.5 0 1 0 16 0A8 3.5 0 1 0 4 6M4 6v12a8 3.5 0 0 0 16 0V6M4 12a8 3.5 0 0 0 16 0',
  speed:
    'M3 18a10 10 0 1 1 18 0H3ZM12 14l5-6M5 12h1.5M8 7l1 1.6M12 5.5v2M18 12h1.5M11 14a1.2 1.2 0 1 0 2.4 0 1.2 1.2 0 1 0-2.4 0',
  pulse: 'M2 12h5l3.5-9 4 18 3-9H22',
  index: 'M3 4h4v4H3zM11 6h10M3 10h4v4H3zM11 12h10M3 16h4v4H3zM11 18h10',
  shield: 'M12 2 4 5v6q0 7 8 11 8-4 8-11V5ZM8.5 11.6l2.4 2.5 4.8-5',
  layers: 'M2.5 7 12 2l9.5 5L12 12 2.5 7ZM2.5 12l9.5 5 9.5-5M2.5 17l9.5 5 9.5-5',
  book: 'M12 6Q9 3 2.5 4v15q6.5-1 9.5 2 3-3 9.5-2V4Q15 3 12 6v15',
  nodes: 'M8 3h8v5H8zM2 16h7v5H2zm13 0h7v5h-7zM12 8v4M5.5 16v-4h13v4',
  server:
    'M4 3h16q1 0 1 1v5q0 1-1 1H4q-1 0-1-1V4q0-1 1-1ZM4 14h16q1 0 1 1v5q0 1-1 1H4q-1 0-1-1v-5q0-1 1-1ZM6.5 6.5h.4m-.4 11h.4M11 6.5h6m-6 11h6',
  alert: 'M10 4q2-3 4 0l8 14q1 2-2 2H4q-3 0-2-2ZM12 9v4m0 3v.2',
  sliders: 'M3 6h6m4 0h8M3 18h9m4 0h5M3 12h3m4 0h11M9 4v4h4V4H9ZM6 10v4h4v-4H6ZM12 16v4h4v-4h-4Z',
  chart: 'M3 3v18h18M7 17v-6m5 6V6m5 11v-4M6 8l6-6 5 6 4-4',
  tiles: 'M3 5q0-2 2-2h4v6H3ZM3 14h6v7H5q-2 0-2-2ZM14 14h7v5q0 2-2 2h-5ZM17.5 2.5v8M13.5 6.5h8',
  eye: 'M2 12Q12-3 22 12 12 27 2 12ZM9 12a3 3 0 1 0 6 0 3 3 0 1 0-6 0',
} as const;
export type IconName = keyof typeof paths;
export function Icon({ name }: { name: IconName }) {
  return (
    <svg className='glyph' aria-hidden='true' viewBox='0 0 24 24'>
      <path d={paths[name]} />
    </svg>
  );
}
export function Tiger() {
  return (
    <svg
      className='tiger-mark'
      width='34'
      height='30'
      viewBox='0 0 80 72'
      xmlns='http://www.w3.org/2000/svg'
      aria-hidden='true'
      focusable='false'
    >
      <g className='tiger-head'>
        <g stroke='#75432D' strokeWidth='2.1'>
          <path fill='#F39A38' d='M11 32C4 28 3 17 9 12c6-5 15-2 18 5l-4 10Z' />
          <path fill='#F39A38' d='M53 17c3-7 12-10 18-5s5 16-2 20l-11-4Z' />
        </g>
        <path fill='#87422D' d='M10 22c0-5 4-9 9-6l4 4-9 8c-2-1-4-3-4-6ZM70 22c0-5-4-9-9-6l-4 4 9 8c2-1 4-3 4-6Z' />
        <path
          fill='#FFB33E'
          stroke='#75432D'
          strokeWidth='2.1'
          d='M40 11C23 11 11 19 9 34 6 50 16 61 40 61s34-11 31-27C69 19 57 11 40 11Z'
        />
        <path fill='#FFD064' d='M22 18c7-7 29-8 37 0-5-2-12-3-19-3s-13 1-18 3Z' />
        <path fill='#F79931' d='M10 35c0 14 11 20 30 20s30-6 30-20c3 15-6 25-30 25S7 50 10 35Z' />
        <path
          fill='#6B3A26'
          d='M26 14q4-1.7 8-2c-.2 6.4-1.1 10.2-2.8 10.2C29.4 22.2 27 18.3 26 14ZM36.3 11.5q3.7-.5 7.4 0C43.4 17.3 42.5 24 40 24s-3.4-6.7-3.7-12.5ZM46 12q3.8.3 8 2c-1 4.3-3.5 8.2-5.2 8.2S46.2 18.4 46 12ZM11.4 26.7c3.6 1.4 6.4 4.6 6.1 6.2-.5 1.7-4.8 1-8.1.5ZM9.1 38.4c4 0 7.6.8 7.7 2.2.2 1.8-3.8 3.9-7.1 4.6ZM68.6 26.7c-3.6 1.4-6.4 4.6-6.1 6.2.5 1.7 4.8 1 8.1.5ZM70.9 38.4c-4 0-7.6.8-7.7 2.2-.2 1.8 3.8 3.9 7.1 4.6Z'
        />
        <path
          fill='#FFF3D7'
          d='M40 39c-5-1-8.6 2.6-12.5 5.4C23 48 17 48 13 47c4 8 13 12.6 27 12.6S63 55 67 47c-4 1-10 1-14.5-2.6C48.6 41.6 45 38 40 39Z'
        />
        <g fill='#F28151' opacity='.75'>
          <ellipse cx='22.5' cy='44' rx='4.1' ry='2.2' />
          <ellipse cx='57.5' cy='44' rx='4.1' ry='2.2' />
        </g>
        <g className='tiger-gaze'>
          <g className='tiger-eyes' fill='#39261F'>
            <ellipse cx='27.4' cy='35.9' rx='4.2' ry='5.4' />
            <ellipse cx='52.6' cy='35.9' rx='4.2' ry='5.4' />
            <g fill='#FFFDF6'>
              <circle cx='26.3' cy='34' r='1.42' />
              <circle cx='51.5' cy='34' r='1.42' />
            </g>
          </g>
        </g>
        <path fill='#512E23' d='M35.6 41.7c.2-2.6 8.6-2.6 8.8 0 .2 1.5-2.8 4.2-4.4 4.2s-4.6-2.7-4.4-4.2Z' />
        <path
          fill='none'
          d='M40 45.1v2.1c-1.3 3.1-5 3.7-6.9.5m6.9-.5c1.3 3.1 5 3.7 6.9.5'
          stroke='#653927'
          strokeWidth='2'
          strokeLinecap='round'
        />
      </g>
      <path stroke='#A68D72' strokeWidth='1.8' strokeLinecap='round' opacity='.7' d='M3.5 59.6h73' />
      <g className='tiger-paw-left' stroke='#75432D' strokeLinecap='round' strokeLinejoin='round'>
        <path
          fill='#FFBC55'
          strokeWidth='2'
          d='M10.1 61.3c0-5.5 3.8-9 9.5-9 5.4 0 9.3 3.7 9.3 9 0 4.5-3.5 6.2-9.4 6.2s-9.4-1.7-9.4-6.2Z'
        />
        <path fill='none' strokeWidth='1.7' d='M16.4 66.8v-4.2m6 4.2v-4.2' />
      </g>
      <g className='tiger-paw-right' stroke='#75432D' strokeLinecap='round' strokeLinejoin='round'>
        <path
          fill='#FFBC55'
          strokeWidth='2'
          d='M51.1 61.3c0-5.5 3.9-9 9.3-9 5.7 0 9.5 3.5 9.5 9 0 4.5-3.5 6.2-9.4 6.2s-9.4-1.7-9.4-6.2Z'
        />
        <path fill='none' strokeWidth='1.7' d='M57.6 66.8v-4.2m6 4.2v-4.2' />
      </g>
    </svg>
  );
}
export function Spark() {
  return (
    <svg
      className='feature-spark'
      viewBox='0 0 24 24'
      width='19'
      height='19'
      fill='none'
      stroke='currentColor'
      strokeWidth='1.7'
      strokeLinejoin='round'
      strokeLinecap='round'
      aria-hidden='true'
      focusable='false'
    >
      <path d='M10.65 2.65a1.15 1.15 0 0 1 2.25 0l1.2 5.05a2.75 2.75 0 0 0 2.08 2.06l5.06 1.09a1.16 1.16 0 0 1 0 2.26l-5.06 1.12a2.75 2.75 0 0 0-2.08 2.06l-1.2 5.07a1.15 1.15 0 0 1-2.25 0l-1.11-5.07a2.75 2.75 0 0 0-2.09-2.06l-5-1.12a1.16 1.16 0 0 1 0-2.26l5-1.09A2.75 2.75 0 0 0 9.54 7.7Z' />
      <path d='M20 1.8v4.4m-2.2-2.2h4.4' />
      <circle cx='3.8' cy='20' r='1.85' />
    </svg>
  );
}
export function Suites() {
  return (
    <svg
      viewBox='0 0 24 24'
      width='17'
      height='17'
      fill='none'
      stroke='currentColor'
      strokeWidth='1.7'
      strokeLinecap='round'
      strokeLinejoin='round'
      aria-hidden='true'
    >
      <rect x='3' y='3' width='7' height='7' rx='1.8' />
      <rect x='3' y='14' width='7' height='7' rx='1.8' />
      <rect x='14' y='14' width='7' height='7' rx='1.8' />
      <path d='M17.5 3v7M14 6.5h7' />
    </svg>
  );
}
export function Query() {
  return (
    <svg className='glyph' viewBox='0 0 24 24' aria-hidden='true'>
      <path d='M11 19H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h13a2 2 0 0 1 2 2v5M3 8h17M9 8v11' />
      <circle cx='16.6' cy='15.8' r='3.9' />
      <path d='m19.5 18.7 3 3' />
    </svg>
  );
}
export function Semantic() {
  return (
    <svg className='glyph' viewBox='0 0 24 24' aria-hidden='true'>
      <circle cx='12' cy='4.5' r='2.7' />
      <circle cx='5' cy='18.5' r='2.7' />
      <circle cx='19' cy='18.5' r='2.7' />
      <path d='M12 7.3v4M5 15.7v-2.3c0-1.2.8-2.1 2-2.1h10c1.2 0 2 .9 2 2.1v2.3' />
    </svg>
  );
}
