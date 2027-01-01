export const reduceMotion = () => window.matchMedia('(prefers-reduced-motion: reduce)').matches;
export const scrollBehavior = (instant = false): ScrollBehavior => (instant || reduceMotion() ? 'instant' : 'smooth');

export function animate(
  node: Element | null,
  frames: Keyframe[],
  duration: number,
  delay = 0,
  easing = 'cubic-bezier(.19,.8,.28,1)',
) {
  if (!reduceMotion()) return node?.animate?.(frames, { duration, easing, delay, fill: 'backwards' });
}

export function drawMarks(node: Element) {
  if (reduceMotion()) return;
  animate(
    node.querySelector('.data-line'),
    [
      { strokeDasharray: '1', strokeDashoffset: '1' },
      { strokeDasharray: '1', strokeDashoffset: '0' },
    ],
    460,
    70,
  );
  const marks = node.querySelectorAll<SVGElement>('.data-mark');
  marks.forEach((mark, i) => {
    if (!mark.querySelector('rect') || marks.length > 15)
      animate(mark, [{ opacity: 0.35 }, { opacity: 1 }], 300, Math.min(180, i * 11));
    else {
      mark.style.transformOrigin = 'center bottom';
      mark.style.transformBox = 'fill-box';
      animate(
        mark,
        [
          { transform: 'scaleY(.67)', opacity: 0.58 },
          { transform: 'none', opacity: 1 },
        ],
        315,
        i * 15,
      );
    }
  });
}

export function openPreview(dialog: HTMLDialogElement, from: DOMRect, expert: boolean) {
  const sheet = dialog.querySelector<HTMLElement>('.live-sheet');
  if (expert) {
    animate(
      dialog,
      [
        { opacity: 0, transform: 'translateY(6px) scale(.985)' },
        { opacity: 1, transform: 'none' },
      ],
      205,
    );
    animate(
      dialog.querySelector('.expert-menu'),
      [
        { opacity: 0, transform: 'translateX(-7px)' },
        { opacity: 1, transform: 'none' },
      ],
      225,
      40,
    );
    animate(
      dialog.querySelector('.live-showcase'),
      [
        { opacity: 0.15, transform: 'translateY(9px)' },
        { opacity: 1, transform: 'none' },
      ],
      260,
      60,
    );
    if (sheet) drawMarks(sheet);
    return;
  }
  animate(dialog, [{ opacity: 0.25 }, { opacity: 1 }], 190);
  animate(
    dialog.querySelector('.live-options'),
    [
      { opacity: 0, transform: 'translateX(10px)' },
      { opacity: 1, transform: 'none' },
    ],
    240,
    80,
  );
  if (!sheet || reduceMotion()) return;
  // Animate in the native dialog's top layer, outside the scrollable detail area.
  const to = sheet.getBoundingClientRect();
  const dx = from.left - to.left + (from.width - to.width) / 2;
  const dy = from.top - to.top + (from.height - to.height) / 2;
  const print = sheet.cloneNode(true) as HTMLElement;
  print.removeAttribute('tabindex');
  print.setAttribute('aria-hidden', 'true');
  Object.assign(print.style, {
    position: 'fixed',
    pointerEvents: 'none',
    zIndex: '3',
    left: to.left + 'px',
    top: to.top + 'px',
    width: to.width + 'px',
    height: to.height + 'px',
  });
  dialog.append(print);
  sheet.style.visibility = 'hidden';
  const cleanup = () => {
    print.remove();
    sheet.style.visibility = '';
  };
  const move = animate(
    print,
    [
      {
        transform:
          'translate(' + dx + 'px,' + dy + 'px) scale(' + from.width / to.width + ',' + from.height / to.height + ')',
      },
      { transform: 'none' },
    ],
    330,
  );
  if (move) void move.finished.then(cleanup, cleanup);
  else cleanup();
  return () => {
    move?.cancel();
    cleanup();
  };
}
