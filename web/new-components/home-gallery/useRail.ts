import type { KeyboardEvent, MouseEvent, PointerEvent } from 'react';
import { useLayoutEffect, useRef, useState } from 'react';
import type { Card, Shelf } from './catalog';
import { animate, drawMarks, scrollBehavior } from './motion';

const bound = (value: number, max: number) => Math.min(max, Math.max(0, value));
interface Drag {
  id: number;
  start: number;
  top: number;
  left: number;
  last: number;
  when: number;
  velocity: number;
  moved: boolean;
}
function positionTab(tabs: HTMLElement) {
  const active = tabs.querySelector<HTMLElement>('[aria-pressed=true]');
  const marker = tabs.querySelector<HTMLElement>('.live-indicator');
  if (!active || !marker) return;
  const { offsetLeft: left, offsetWidth: width } = active;
  marker.style.transform = 'translateX(' + left + 'px)';
  marker.style.width = width + 'px';
  if (
    tabs.scrollWidth > tabs.clientWidth &&
    (left < tabs.scrollLeft + 8 || left + width > tabs.scrollLeft + tabs.clientWidth - 8)
  ) {
    tabs.scrollTo({ left: left + (width - tabs.clientWidth) / 2, behavior: scrollBehavior() });
  }
  tabs.classList.add('ready');
}

export function useRail(shelf: Shelf, cards: Card[], boundary: number) {
  const rail = useRef<HTMLDivElement>(null);
  const tabs = useRef<HTMLDivElement>(null);
  const tiger = useRef<HTMLButtonElement>(null);
  const drag = useRef<Drag | null>(null);
  const suppressUntil = useRef(0);
  const stops = useRef([0]);
  const remembered = useRef({ last: 0, query: 0, semantic: boundary });
  const initialized = useRef(false);
  const turning = useRef<number>();
  const highlight = useRef<number>();
  const [state, setState] = useState({ index: 0, count: 1, columns: 3, prev: false, next: false });
  const { index, count, columns, prev, next } = state;
  const group = index >= boundary ? 'semantic' : 'query';
  const nearest = (left: number) =>
    stops.current.reduce(
      (best, target, i) => (Math.abs(left - target) < Math.abs(left - stops.current[best]) ? i : best),
      0,
    );
  function go(to: number, instant = false) {
    rail.current?.scrollTo({
      left: stops.current[bound(to, stops.current.length - 1)],
      behavior: scrollBehavior(instant),
    });
  }
  function reveal(i: number) {
    const node = rail.current;
    const item = node?.children[i];
    if (!item || !node) return;
    const box = item.getBoundingClientRect(),
      r = node.getBoundingClientRect();
    if (box.left < r.left - 1 || box.right > r.right + 1) go(i);
  }

  useLayoutEffect(() => {
    const node = rail.current;
    if (!node || !tabs.current) return;
    const button = tiger.current;
    let frame = 0;
    let size = 3;
    const sync = () => {
      frame = 0;
      const position = nearest(node.scrollLeft);
      if (shelf === 'query') {
        remembered.current.last = position;
        remembered.current[position >= boundary ? 'semantic' : 'query'] = position;
      }
      const prev = node.scrollLeft >= 3;
      const next = node.scrollLeft < node.scrollWidth - node.clientWidth - 3;
      const count = stops.current.length;
      setState(old =>
        old.index === position && old.count === count && old.columns === size && old.prev === prev && old.next === next
          ? old
          : { index: position, count, columns: size, prev, next },
      );
    };
    const layout = () => {
      size = Number(getComputedStyle(node).getPropertyValue('--columns')) || 1;
      const max = node.scrollWidth - node.clientWidth;
      const points = [0];
      for (const item of Array.from(node.children)) {
        const target = Math.min(max, (item as HTMLElement).offsetLeft);
        if (target - points[points.length - 1] > 3) points.push(target);
      }
      stops.current = points;
      if (tabs.current) positionTab(tabs.current);
    };
    const scroll = () => {
      if (!frame) frame = requestAnimationFrame(sync);
    };
    layout();
    if (remembered.current.semantic < boundary) remembered.current.semantic = boundary;
    const start = shelf === 'query' ? remembered.current.last : 0;
    go(start, true);
    sync();
    Array.from(node.children)
      .slice(start, start + size + 1)
      .forEach((item, i) => {
        animate(
          item,
          [
            { opacity: 0, transform: 'translateY(9px)' },
            { opacity: 1, transform: 'none' },
          ],
          initialized.current ? 280 : 420,
          i * 44,
        );
        drawMarks(item.querySelector('.live-sheet')!);
      });
    initialized.current = true;
    node.addEventListener('scroll', scroll, { passive: true });
    const observer = new ResizeObserver(() => {
      layout();
      scroll();
    });
    observer.observe(node);
    observer.observe(tabs.current);
    return () => {
      observer.disconnect();
      node.removeEventListener('scroll', scroll);
      cancelAnimationFrame(frame);
      clearTimeout(turning.current);
      clearTimeout(highlight.current);
      button?.classList.remove('is-turning');
      node.classList.remove('drag');
      drag.current = null;
    };
  }, [shelf, cards, boundary]);

  function shuffle() {
    const button = tiger.current;
    if (!button || !rail.current) return;
    clearTimeout(turning.current);
    button.classList.add('is-turning');
    turning.current = window.setTimeout(() => button.classList.remove('is-turning'), 460);
    let target = index === count - 1 ? 0 : Math.min(count - 1, index + columns);
    if (shelf === 'query' && index < boundary && target > boundary) target = boundary;
    go(target);
    Array.from(rail.current.children)
      .slice(target, target + columns)
      .forEach((item, i) => {
        const sheet = item.querySelector('.live-sheet')!;
        animate(
          sheet,
          [
            { opacity: 0.62, scale: '.95' },
            { opacity: 1, scale: '1' },
          ],
          390,
          75 + i * 46,
        );
        drawMarks(sheet);
      });
  }

  function locate(to: number, mark = false) {
    const node = rail.current;
    if (!node) return;
    go(to, true);
    node.querySelector('[data-located]')?.removeAttribute('data-located');
    clearTimeout(highlight.current);
    const target = node.children[to];
    if (mark && target) {
      target.toggleAttribute('data-located', true);
      highlight.current = window.setTimeout(() => target.removeAttribute('data-located'), 1350);
    }
    const start = bound(to, count - 1);
    if (index === start) return;
    Array.from(node.children)
      .slice(start, start + columns + 1)
      .forEach((item, i) => {
        animate(
          item,
          [
            { opacity: 0.48, transform: 'translateX(' + Math.sign(start - index) * 18 + 'px)' },
            { opacity: 1, transform: 'none' },
          ],
          225,
          i * 18,
        );
      });
  }
  function switchGroup(target: 'query' | 'semantic') {
    locate(target === group ? (target === 'query' ? 0 : boundary) : remembered.current[target]);
  }

  function onPointerDown(e: PointerEvent<HTMLDivElement>) {
    if (e.pointerType !== 'mouse' || e.button !== 0 || count === 1) return;
    drag.current = {
      id: e.pointerId,
      start: e.clientX,
      top: e.clientY,
      left: e.currentTarget.scrollLeft,
      when: e.timeStamp,
      last: e.clientX,
      velocity: 0,
      moved: false,
    };
  }
  function onPointerMove(e: PointerEvent<HTMLDivElement>) {
    const d = drag.current;
    if (!d || d.id !== e.pointerId) return;
    const dx = d.start - e.clientX;
    if (!d.moved) {
      if (Math.abs(dx) < 6 || Math.abs(dx) < Math.abs(e.clientY - d.top)) return;
      d.moved = true;
      e.currentTarget.classList.add('drag');
      e.currentTarget.setPointerCapture(e.pointerId);
    }
    e.preventDefault();
    const speed = (d.last - e.clientX) / Math.max(8, e.timeStamp - d.when);
    d.velocity = d.velocity * 0.6 + speed * 0.4;
    d.last = e.clientX;
    d.when = e.timeStamp;
    e.currentTarget.scrollLeft = d.left + dx;
  }
  function endDrag(e: PointerEvent<HTMLDivElement>) {
    const d = drag.current;
    if (!d || d.id !== e.pointerId) return;
    drag.current = null;
    if (!d.moved) return;
    suppressUntil.current = performance.now() + 180;
    const node = e.currentTarget;
    const max = (node.firstElementChild?.clientWidth || 0) * 0.48;
    const carry = e.timeStamp - d.when < 96 ? Math.max(-max, Math.min(max, d.velocity * 100)) : 0;
    let target = nearest(node.scrollLeft + carry);
    const distance = d.start - e.clientX;
    if (target === nearest(d.left) && Math.abs(distance) > 48) target += Math.sign(distance);
    node.classList.remove('drag');
    if (node.hasPointerCapture(e.pointerId)) node.releasePointerCapture(e.pointerId);
    go(target);
  }
  function onKeyDown(e: KeyboardEvent<HTMLDivElement>) {
    if (!['ArrowRight', 'ArrowLeft', 'Home', 'End'].includes(e.key)) return;
    e.preventDefault();
    const items = Array.from(e.currentTarget.children);
    const focused = items.findIndex(item => item.contains(e.target as Node));
    const offset = (focused < 0 ? index : focused) + (e.key === 'ArrowRight' ? 1 : -1);
    const to = bound(e.key === 'Home' ? 0 : e.key === 'End' ? items.length - 1 : offset, items.length - 1);
    if (focused >= 0) items[to]?.querySelector('button')?.focus({ preventScroll: true });
    go(to);
  }
  const handlers = {
    onPointerDown,
    onPointerMove,
    onPointerUp: endDrag,
    onPointerCancel: endDrag,
    onLostPointerCapture: endDrag,
    onKeyDown,
    onPointerLeave() {
      if (!drag.current?.moved) drag.current = null;
    },
    onClickCapture(e: MouseEvent) {
      if (e.detail && performance.now() < suppressUntil.current) {
        e.preventDefault();
        e.stopPropagation();
      }
    },
  };
  return {
    rail,
    tabs,
    tiger,
    index,
    columns,
    count,
    prev,
    next,
    go,
    group,
    switchGroup,
    shuffle,
    reveal,
    locate,
    handlers,
  };
}
