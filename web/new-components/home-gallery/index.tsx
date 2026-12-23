import type { SuiteItem } from '@/types/suite';
import { useEffect, useMemo, useRef, useState } from 'react';
import { createPortal } from 'react-dom';
import { useTranslation } from 'react-i18next';
import { CoverArt } from './Artwork';
import { createCatalog, describe, needsDatabase, type GallerySelection, type Shelf } from './catalog';
import { translator } from './content';
import styles from './Gallery.module.css';
import { GalleryDialog } from './GalleryDialog';
import { Icon, Query, Semantic, Spark, Suites, Tiger } from './Icons';
import { reduceMotion } from './motion';
import { useRail } from './useRail';

interface Props {
  suites: SuiteItem[];
  skills?: readonly { name: string }[];
  database?: string;
  query: string;
  hasFiles: boolean;
  onFocusComposer: () => void;
  onSelect: (selection: GallerySelection, signal: AbortSignal) => Promise<void>;
}

function switchButton(e: React.KeyboardEvent<HTMLDivElement>) {
  if (!['ArrowLeft', 'ArrowRight', 'Home', 'End'].includes(e.key)) return;
  const buttons = Array.from(e.currentTarget.querySelectorAll('button'));
  const index = buttons.indexOf(e.target as HTMLButtonElement);
  if (index < 0) return;
  e.preventDefault();
  const n = buttons.length;
  const next = e.key === 'Home' ? 0 : e.key === 'End' ? n - 1 : (index + (e.key === 'ArrowRight' ? 1 : -1) + n) % n;
  buttons[next].focus({ preventScroll: true });
  buttons[next].click();
}

export default function HomeGallery({ suites, skills, database, query, hasFiles, onSelect, onFocusComposer }: Props) {
  const { i18n, t } = useTranslation();
  const tr = useMemo(() => translator(i18n.language), [i18n.language]);
  const { groups, boundary } = useMemo(
    () => createCatalog(suites, skills || [], tr, key => t(key)),
    [skills, suites, t, tr],
  );
  const [selected, setSelected] = useState<Shelf>('all');
  const shelf = groups[selected].length ? selected : 'all';
  const cards = groups[shelf];
  // Featured, analysis and dashboard shelves start with a right-leaning
  // paper. Keep that sequence even when other shelves are not mounted.
  const firstAngle = ['all', 'analysis', 'dashboard'].includes(shelf) ? 1 : 0;
  const tint = (card: (typeof cards)[number]) => (shelf === 'all' && card.id === 'customers' ? 'mint' : card.tint);
  const {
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
  } = useRail(shelf, cards, boundary);
  const [preview, setPreview] = useState<{ id: string; from: DOMRect } | null>(null);
  const [periods, setPeriods] = useState<Record<string, number>>({});
  const edits = useRef(new Map<string, string>());
  const [failure, setFailure] = useState('');
  const [notice, setNotice] = useState<{ text: string }>();
  useEffect(() => {
    if (!notice) return;
    const timer = window.setTimeout(() => setNotice(undefined), 2400);
    return () => window.clearTimeout(timer);
  }, [notice]);
  const filters = [
    ['all', tr('精选', 'Featured')],
    ['query', tr('智能取数', 'Query')],
    ['analysis', tr('数据分析', 'Analysis')],
    ['dashboard', tr('报表看板', 'Dashboards')],
    ['finance', tr('财报分析', 'Financials')],
    ['experts', tr('专家套件', 'Expert suites')],
  ] as const;
  const isTopic = (shelf === 'dashboard' || shelf === 'templates') && groups.templates.length > 0;
  const current = cards.findIndex(card => card.id === preview?.id);
  const start = Math.min(index, cards.length - columns);
  const heading = tr('分析示例', 'Examples');
  const showQuery = shelf === 'query' && boundary > 0 && boundary < cards.length;
  const swap = tr('换一组示例', 'Next set of examples');
  async function select(selection: GallerySelection, signal: AbortSignal) {
    await onSelect(selection, signal);
    if (signal.aborted) return;
    const { draft, suite, command, skill } = selection;
    if (draft) {
      const pick = needsDatabase(draft.example) && !draft.example.db && !database;
      setNotice({
        text: pick
          ? tr('请选择包含相关业务表的数据库', 'Choose a database with the relevant tables.')
          : tr('已使用示例，可继续编辑后发送', 'Example added. Review it before sending.'),
      });
    } else {
      const name = command?.display || command?.name || skill || suite?.display || suite?.name || '';
      setNotice({
        text: query.trim()
          ? tr('已选择' + name + '，保留了当前草稿', name + ' selected. Your draft was kept.')
          : tr('已选择' + name + '，请继续提问', name + ' selected. Ask a question.'),
      });
    }
  }
  function open(i: number) {
    const sheet = rail.current?.children[i]?.querySelector('.live-sheet');
    if (sheet) {
      setPreview({ id: cards[i].id, from: sheet.getBoundingClientRect() });
      reveal(i);
    }
  }
  function choose(tab: Shelf) {
    setFailure('');
    if (tab === shelf) go(0, true);
    setSelected(tab);
  }
  function close(applied: boolean) {
    setPreview(null);
    if (applied) onFocusComposer();
    else rail.current?.children[current]?.querySelector('button')?.focus({ preventScroll: true });
  }
  return (
    <div className={styles.root + ' mt-8 w-full'} lang={i18n.language}>
      <section
        className='live'
        aria-label={heading}
        data-topic={isTopic ? '' : undefined}
        data-shelf={shelf}
        onPointerMove={e => {
          const button = tiger.current;
          if (!button || button.hidden || e.pointerType !== 'mouse' || e.buttons || reduceMotion()) return;
          const r = button.getBoundingClientRect();
          button.style.setProperty('--look-x', Math.min(1.55, Math.max(-1.55, (e.clientX - r.left - 20) / 105)) + 'px');
          button.style.setProperty('--look-y', Math.min(1.1, Math.max(-1.1, (e.clientY - r.top - 15) / 86)) + 'px');
        }}
        onPointerLeave={() => {
          tiger.current?.style.removeProperty('--look-x');
          tiger.current?.style.removeProperty('--look-y');
        }}
      >
        <div className='live-toolbar' data-heading={heading}>
          <div
            className='live-tabs'
            ref={tabs}
            role='group'
            aria-label={tr('按功能筛选示例', 'Filter examples')}
            onKeyDown={switchButton}
          >
            <i className='live-indicator' aria-hidden='true' />
            {filters.map(
              ([key, title]) =>
                groups[key].length > 0 && (
                  <button
                    type='button'
                    key={key}
                    data-filter={key}
                    aria-pressed={key === (shelf === 'templates' ? 'dashboard' : shelf)}
                    onClick={() => choose(key)}
                  >
                    {key === 'all' ? <Spark /> : key === 'experts' ? <Suites /> : null}
                    {title}
                  </button>
                ),
            )}
          </div>
          {isTopic && (
            <button
              type='button'
              className='live-topic'
              onClick={() => choose(shelf === 'templates' ? 'dashboard' : 'templates')}
            >
              {shelf === 'dashboard' ? (
                <>
                  {tr('报表模板', 'Templates')}
                  <span>{groups.templates.length}</span>
                  <Icon name='right' />
                </>
              ) : (
                <>
                  <Icon name='left' />
                  {tr('返回报表看板', 'Back to dashboards')}
                </>
              )}
            </button>
          )}
          <div className='live-move'>
            <button
              type='button'
              ref={tiger}
              className='tiger-swap'
              aria-label={swap}
              title={swap}
              hidden={count <= 1}
              onClick={shuffle}
            >
              <Tiger />
              <span className='swap-label'>{tr('换一组', 'Shuffle')}</span>
            </button>
            <i hidden={count <= 1} />
            <button
              type='button'
              aria-label={tr('向左浏览', 'Scroll left')}
              className='live-prev round'
              disabled={!prev}
              hidden={count <= 1}
              onClick={() => go(index - 1)}
            >
              <Icon name='left' />
            </button>
            <button
              type='button'
              aria-label={tr('向右浏览', 'Scroll right')}
              className='live-next round'
              disabled={!next}
              hidden={count <= 1}
              onClick={() => go(index + 1)}
            >
              <Icon name='right' />
            </button>
          </div>
        </div>
        {showQuery && (
          <div className='query-nav'>
            <div
              className='query-switch'
              data-selected={group}
              role='group'
              aria-label={tr('智能取数分组', 'Query groups')}
              onKeyDown={switchButton}
            >
              <span className='query-active' aria-hidden='true' />
              {(['query', 'semantic'] as const).map(name => (
                <button
                  key={name}
                  type='button'
                  data-query-group={name}
                  aria-pressed={group === name}
                  aria-controls='caseRail'
                  onClick={() => switchGroup(name)}
                >
                  {name === 'query' ? (
                    <>
                      <Query />
                      {tr('常用取数', 'Common')}
                    </>
                  ) : (
                    <>
                      <Semantic />
                      {tr('语义中心', 'Semantic Center')}
                    </>
                  )}
                  <span className='query-count'>{name === 'query' ? boundary : cards.length - boundary}</span>
                </button>
              ))}
            </div>
            <div className='query-map' role='group' aria-label={tr('定位取数示例', 'Jump to a query')}>
              {cards.map((card, i) => (
                <button
                  key={card.id}
                  type='button'
                  aria-label={card.title}
                  aria-controls='caseRail'
                  data-begin={i === boundary ? '' : undefined}
                  data-shown={i >= start && i < start + columns ? '' : undefined}
                  onClick={() => locate(i, true)}
                />
              ))}
            </div>
          </div>
        )}
        <div
          className='live-rail'
          id='caseRail'
          ref={rail}
          role='region'
          tabIndex={0}
          aria-label={tr('左右滑动或用方向键浏览分析示例', 'Swipe or use the arrow keys to browse examples')}
          data-more={next ? '' : undefined}
          data-back={prev && !next ? '' : undefined}
          data-three={cards.length === 3 ? '' : undefined}
          {...handlers}
        >
          {cards.map((card, i) => {
            const expert = 'tasks' in card;
            const total = expert ? card.tasks.length : 0;
            const quantity = tr(total + ' 项技能', total + ' skills');
            const label = expert
              ? tr('查看', 'View ') + card.title + ' · ' + quantity
              : tr('预览', 'Preview ') + card.title + (card.suite || card.skill ? ' · ' + describe(card, tr) : '');
            return (
              <article
                key={card.id}
                className={expert ? 'live-item expert-tile' : 'live-item'}
                data-angle={['left', 'right', 'shallow'][(i + firstAngle) % 3]}
                data-tint={tint(card)}
              >
                <button
                  type='button'
                  className='live-cover'
                  data-card={card.id}
                  aria-haspopup='dialog'
                  aria-label={label}
                  onClick={() => open(i)}
                >
                  <CoverArt card={card} period={periods[card.id]} tr={tr} />
                  <span className='live-caption'>
                    <span className='live-title'>
                      {card.title}
                      {expert && <small>{quantity}</small>}
                    </span>
                    <span className='live-sub'>{card.hint}</span>
                  </span>
                </button>
                {expert && (
                  <button
                    type='button'
                    className='expert-quick'
                    aria-label={tr(
                      '直接使用' + card.title + '，保留草稿',
                      'Use ' + card.title + ' and keep your draft',
                    )}
                    title={tr('直接选择' + card.title + '，保留草稿', 'Use ' + card.title + ' and keep your draft')}
                    onClick={() => {
                      setFailure('');
                      void select({ suite: card.suite }, new AbortController().signal)
                        .then(onFocusComposer)
                        .catch(e => setFailure(e.message));
                    }}
                  >
                    {tr('使用套件', 'Use suite')}
                    <Icon name='arrow' />
                  </button>
                )}
              </article>
            );
          })}
        </div>
        <div
          className='live-progress'
          role='group'
          aria-label={tr('跳转到其他示例', 'Jump to an example')}
          hidden={count <= 1}
        >
          {Array.from({ length: count }, (_, i) => (
            <button
              key={i}
              type='button'
              aria-current={index === i}
              aria-label={tr('从第 ' + (i + 1) + ' 个示例开始查看', 'Start at example ' + (i + 1))}
              onClick={() => go(i)}
            />
          ))}
        </div>
        <span className='live-status' role='status'>
          {tr('共 ' + cards.length + ' 个示例', cards.length + ' examples')}
        </span>
        {failure && <div role='alert'>{failure}</div>}
      </section>
      {preview && current >= 0 && (
        <GalleryDialog
          key={i18n.language}
          cards={cards}
          index={current}
          from={preview.from}
          tint={tint(cards[current])}
          tr={tr}
          database={database}
          query={query}
          hasFiles={hasFiles}
          edits={edits.current}
          periods={periods}
          onPeriod={(id, value) => setPeriods(prev => ({ ...prev, [id]: value }))}
          onSelect={select}
          onClose={close}
          onStep={i => {
            reveal(i);
            setPreview({ ...preview, id: cards[i].id });
          }}
        />
      )}
      {notice &&
        createPortal(
          <div className={styles.notice} role='status'>
            {notice.text}
          </div>,
          document.body,
        )}
    </div>
  );
}
