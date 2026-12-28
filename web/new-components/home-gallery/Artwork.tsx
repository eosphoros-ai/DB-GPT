import { createElement, memo, useLayoutEffect, useRef, useState } from 'react';
import type { Card } from './catalog';
import type { Copy, Translate } from './content';
import { Icon } from './Icons';
import illustrations from './illustrations.json';
import { animate, drawMarks, reduceMotion } from './motion';

// The two sizes share the same authored vector marks, axes and hit targets.
// They contain example data only. No markup or props come from the registry.
type Label = string | Copy;
type Mark = [string, Record<string, string | number>, ...(Mark | Label)[]];
interface Page {
  marks: Mark[];
  notes: [x: number, y: number, text: Label][];
  browse: 'x' | 'y' | 'xy' | 'donut';
  insight: Label;
}
const pages = illustrations as unknown as Record<string, Page[]>;
const dashboard: Page = {
  ...pages.sales[2],
  insight: [
    'Walmart_Sales 周度预览 · 蓝柱表示周销售额，橙线表示当周销售额至少 100 万美元的门店数。 正式创建前需确认看板计划。',
    'Walmart_Sales · Weekly sales in blue and stores reaching $1M in orange. Confirm the plan before building.',
  ],
};
function pageFor(id: string, index?: number) {
  if (id === 'walldash') return dashboard;
  return pages[id][index ?? (['sales', 'ranking', 'trend', 'targets'].includes(id) ? 2 : 0)];
}

const label = (value: Label, tr: Translate) => (typeof value === 'string' ? value : tr(...value));

const Graphic = memo(function Graphic({ page, tr }: { page: Page; tr: Translate }) {
  const render = (node: Mark | Label, key: number): React.ReactNode => {
    if (typeof node === 'string') return node;
    if (typeof node[1] === 'string') return tr(node[0], node[1]);
    const [tag, props, ...children] = node;
    // Keep monospace code labels distinct from the chart's inherited type.
    const style = props.fontFamily ? { fontFamily: props.fontFamily } : undefined;
    return createElement(tag, { ...props, key, style }, ...children.map(render));
  };
  return (
    <svg className='live-graphic' viewBox='0 0 480 288' aria-hidden='true'>
      {page.marks.map(render)}
    </svg>
  );
});

function nearestPoint(e: React.PointerEvent, sheet: HTMLElement, page: Page) {
  const r = sheet.getBoundingClientRect();
  const x = ((e.clientX - r.left) / r.width) * 480;
  const y = ((e.clientY - r.top) / r.height) * 288;
  if (y < 53 || !page.notes.length) return -1;
  if (page.browse === 'donut' && x > 223) return Math.max(0, Math.min(3, Math.round((y - 101) / 43)));
  const distance = ([px, py]: Page['notes'][number]) =>
    page.browse === 'x' ? Math.abs(x - px) : page.browse === 'y' ? Math.abs(y - py) : Math.hypot(x - px, y - py);
  return page.notes.reduce((best, p, i) => (distance(p) < distance(page.notes[best]) ? i : best), 0);
}

function useReading(page: Page, tr: Translate) {
  const ref = useRef<HTMLDivElement>(null);
  const [index, setIndex] = useState(-1);
  useLayoutEffect(() => {
    ref.current
      ?.querySelectorAll<SVGElement>('[data-idx]')
      .forEach(mark => mark.classList.toggle('hot', Number(mark.dataset.idx) === index));
  }, [index, page]);
  const read = (event: React.PointerEvent) => {
    const sheet = ref.current;
    setIndex(sheet?.contains(event.target as Node) ? nearestPoint(event, sheet, page) : -1);
  };
  const note = page.notes[index]?.[2];
  return { ref, read, setIndex, index, text: note ? label(note, tr) : '' };
}

interface Props {
  card: Card;
  period?: number;
  tr: Translate;
}

export function CoverArt({ card, period, tr }: Props) {
  const page = pageFor(card.cover, period);
  const { ref, read, setIndex, text } = useReading(page, tr);
  const binding = 'tasks' in card ? null : card.skill ? 'skill' : card.suite ? 'suite' : null;
  const reset = (el: HTMLElement) => {
    el.style.removeProperty('--mx');
    el.style.removeProperty('--my');
    setIndex(-1);
  };
  return (
    <span
      className={'live-art' + (text ? ' reading' : '')}
      aria-hidden='true'
      onPointerMove={e => {
        if (e.buttons || e.pointerType !== 'mouse') return;
        if (!reduceMotion()) {
          const art = e.currentTarget,
            r = art.getBoundingClientRect();
          art.style.setProperty('--mx', ((e.clientX - r.left) / r.width - 0.5) * 6 + 'px');
          art.style.setProperty('--my', ((e.clientY - r.top) / r.height - 0.5) * 5 + 'px');
        }
        read(e);
      }}
      onPointerDown={e => reset(e.currentTarget)}
      onPointerLeave={e => reset(e.currentTarget)}
    >
      <span className='live-behind'>
        <Graphic tr={tr} page={pageFor(card.back)} />
      </span>
      <span className='live-sheet' ref={ref}>
        <Graphic tr={tr} page={page} />
      </span>
      <span className='micro-tip'>{text}</span>
      {binding && (
        <span className='scene-kind' data-kind={binding}>
          <Icon name={binding === 'skill' ? 'bolt' : 'layers'} />
          {binding === 'skill' ? 'Skill' : tr('专家套件', 'Expert suite')}
        </span>
      )}
    </span>
  );
}

export function Showcase({
  card,
  period,
  tr,
  back,
  step,
}: Props & { back?: () => void; step: (delta: number) => void }) {
  const page = pageFor(card.cover, period);
  const { ref, read, index, setIndex, text } = useReading(page, tr);
  const touch = useRef<{ x: number; y: number } | null>(null);
  const previous = useRef<{ page: Page; image: SVGElement }>();
  useLayoutEffect(() => {
    const sheet = ref.current;
    if (!sheet?.firstElementChild || !('periods' in card && card.periods.length) || previous.current?.page === page)
      return;
    const old = previous.current?.image;
    previous.current = { page, image: sheet.firstElementChild.cloneNode(true) as SVGElement };
    if (!old) return;
    setIndex(-1);
    if (reduceMotion()) return;
    old.style.cssText = 'position:absolute;inset:0;pointer-events:none';
    sheet.append(old);
    const move = animate(old, [{ opacity: 1 }, { opacity: 0 }], 230);
    const remove = () => old.remove();
    if (move) void move.finished.then(remove, remove);
    else remove();
    drawMarks(sheet.firstElementChild);
    return () => {
      move?.cancel();
      remove();
    };
  }, [card, page, ref, setIndex]);
  const count = page.notes.length;
  return (
    <section className='live-showcase' aria-label={tr('示例图表与说明', 'Chart and notes')}>
      {back && (
        <button type='button' className='expert-return' onClick={back}>
          <span>
            <Icon name='left' />
          </span>
          {tr('返回示例问题', 'Back to question')}
        </button>
      )}
      <div
        className='sheet-holder'
        onPointerDown={e => {
          touch.current = e.isPrimary && e.pointerType === 'touch' ? { x: e.clientX, y: e.clientY } : null;
        }}
        onPointerCancel={() => {
          touch.current = null;
        }}
        onPointerUp={e => {
          const start = touch.current;
          if (!start) return;
          touch.current = null;
          const dx = e.clientX - start.x;
          if (Math.abs(dx) >= 48 && Math.abs(dx) > 1.5 * Math.abs(e.clientY - start.y)) step(dx < 0 ? 1 : -1);
          else read(e);
        }}
      >
        <div
          ref={ref}
          className={'live-sheet' + (text ? ' reading' : '')}
          role='group'
          tabIndex={count ? 0 : -1}
          aria-label={card.title + tr('，使用左右方向键查看细节', ', use the arrow keys for details')}
          onPointerMove={e => {
            if (e.pointerType === 'mouse') read(e);
          }}
          onPointerLeave={e => {
            if (e.pointerType === 'mouse') setIndex(-1);
          }}
          onBlur={() => setIndex(-1)}
          onKeyDown={e => {
            if (!count || !['ArrowLeft', 'ArrowRight'].includes(e.key)) return;
            e.preventDefault();
            e.stopPropagation();
            const delta = e.key === 'ArrowRight' ? 1 : -1;
            setIndex(index < 0 ? (delta === 1 ? 0 : count - 1) : (index + delta + count) % count);
          }}
        >
          <Graphic page={page} tr={tr} />
        </div>
      </div>
      <div className='reading-row'>
        <span>
          <Icon name='bulb' />
        </span>
        <span className='live-reading' aria-live='polite'>
          {text || ('guide' in card ? card.guide : label(page.insight, tr))}
        </span>
      </div>
    </section>
  );
}
