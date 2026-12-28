import { validateSuiteCommandFiles } from '@/utils/suite-command-inputs';
import { useLayoutEffect, useRef, useState } from 'react';
import { Showcase } from './Artwork';
import { describe, type Card, type GallerySelection, type Task } from './catalog';
import type { Translate } from './content';
import { ExpertMenu, TaskHeader } from './ExpertMenu';
import { Icon } from './Icons';
import { Materials } from './Materials';
import { animate, drawMarks, openPreview } from './motion';
import { fitPrompt, manualText, PromptEditor, type Edit } from './PromptEditor';
import { bundledFiles } from './resources';

interface Props {
  cards: Card[];
  index: number;
  from: DOMRect;
  tint: string;
  tr: Translate;
  database?: string;
  query: string;
  hasFiles: boolean;
  edits: Map<string, string>;
  periods: Record<string, number>;
  onPeriod: (id: string, index: number) => void;
  onStep: (index: number) => void;
  onSelect: (selection: GallerySelection, signal: AbortSignal) => Promise<void>;
  onClose: (applied: boolean) => void;
}

export function GalleryDialog({
  cards,
  index,
  from,
  tint,
  tr,
  database,
  query,
  hasFiles,
  edits,
  periods,
  onPeriod,
  onStep,
  onSelect,
  onClose,
}: Props) {
  const dialog = useRef<HTMLDialogElement>(null);
  const card = cards[index];
  const expert = 'tasks' in card ? card : undefined;
  const [command, setCommand] = useState('');
  const [positions, setPositions] = useState<Record<string, number>>({});
  const [drawing, setDrawing] = useState(false);
  const [uploads, setUploads] = useState<Record<string, File[]>>({});
  const [working, setWorking] = useState<Record<string, Edit>>({});
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const controller = useRef<AbortController>();
  const closing = useRef(false);
  const opening = useRef({ from, expert: !!expert });
  const last = useRef({ index, command, drawing });
  const task = expert?.tasks.find(item => item.command.name === command);
  const sample = task?.samples[positions[command]] ? positions[command] : 0;
  const example = 'tasks' in card ? task?.samples[sample] : card;
  const period = example ? (periods[example.id] ?? example.defaultPeriod) : 0;
  const initial = example?.prompts[period] || '';
  const key = tr('zh', 'en') + ':' + example?.id + ':' + period;
  const edit = working[key] || { text: edits.get(key) ?? initial, additions: [] };
  const files = example ? uploads[example.id] || [] : [];
  const bundled = example && bundledFiles[example.id];
  const needsFile = validateSuiteCommandFiles(example?.command, bundled ? [bundled] : files);
  const blank = !!example && !edit.text.trim();
  const binding = !expert && !!(example?.skill || example?.suite);
  const shortcut = !!task || binding;
  const source = expert ? 'DB-GPT · ' + (example?.origin || tr('套件源码', 'Suite source')) : describe(example!, tr);
  const keep = tr('保留当前草稿', 'Keep current draft');
  const label = task || example?.skill ? tr('仅选技能', 'Skill only') : tr('仅选套件', 'Suite only');
  const disabled = busy || blank || !!needsFile;
  const previewCard = example || card;
  const showArt = !task || drawing;
  const prev = expert ? tr('上一个套件', 'Previous suite') : tr('上一个示例', 'Previous example');
  const next = expert ? tr('下一个套件', 'Next suite') : tr('下一个示例', 'Next example');

  useLayoutEffect(() => {
    const node = dialog.current!;
    node.showModal();
    node.querySelector<HTMLButtonElement>('.dialog-close')?.focus({ preventScroll: true });
    fitPrompt(node.querySelector('.live-prompt'));
    const cleanup = openPreview(node, opening.current.from, opening.current.expert);
    return () => {
      controller.current?.abort();
      cleanup?.();
      node.close();
    };
  }, []);

  useLayoutEffect(() => {
    const node = dialog.current!;
    const before = last.current;
    last.current = { index, command, drawing };
    const delta = index - before.index;
    const chart = node.querySelector('.live-showcase');
    const options = node.querySelector('.live-options');
    if (delta || command !== before.command || drawing !== before.drawing) {
      const content = node.querySelector('.live-detail');
      if (content) content.scrollTop = 0;
      if (delta) {
        if (expert) {
          animate(
            node.querySelector('.expert-menu'),
            [
              { opacity: 0.25, transform: 'translateX(' + delta * 9 + 'px)' },
              { opacity: 1, transform: 'none' },
            ],
            195,
          );
          animate(
            chart,
            [
              { opacity: 0.25, transform: 'translateX(' + delta * 16 + 'px)' },
              { opacity: 1, transform: 'none' },
            ],
            250,
          );
          if (chart) drawMarks(chart);
        } else
          animate(
            node.querySelector('.live-sheet'),
            [
              { transform: 'translateX(' + delta * 14 + 'px)', opacity: 0.38 },
              { transform: 'none', opacity: 1 },
            ],
            270,
          );
      } else if (command !== before.command) {
        animate(
          task ? options : chart,
          [
            { opacity: 0.35, transform: 'translateY(5px)' },
            { opacity: 1, transform: 'none' },
          ],
          185,
        );
        if (!task && chart) drawMarks(chart);
      } else {
        node
          .querySelector<HTMLButtonElement>(drawing ? '.expert-return' : '.expert-view')
          ?.focus({ preventScroll: true });
        animate(drawing ? chart : options, [{ opacity: 0.3 }, { opacity: 1 }], 175);
        if (drawing && chart) drawMarks(chart);
      }
      fitPrompt(node.querySelector('.live-prompt'));
    }
  }, [index, command, drawing, task, expert]);

  function update(value: Edit) {
    setError('');
    setWorking(prev => ({ ...prev, [key]: value }));
    // Retain free edits between visits, never the dialog-only choices.
    edits.set(key, manualText(value));
  }
  function choose(task?: Task) {
    setCommand(task?.command.name || '');
    setDrawing(false);
    setError('');
  }
  function step(delta: number) {
    if (busy || closing.current || !cards[index + delta]) return;
    choose();
    setPositions({});
    onStep(index + delta);
  }
  async function finish(apply = false, only = false) {
    const node = dialog.current;
    if (!node || closing.current || (apply && (busy || (!only && disabled)))) return;
    if (apply) {
      const pending = new AbortController();
      controller.current = pending;
      setBusy(true);
      setError('');
      try {
        const draft = !only && example ? { example, prompt: edit.text, files } : undefined;
        await onSelect(
          { suite: card.suite, skill: example?.skill, command: task?.command || draft?.example.command, draft },
          pending.signal,
        );
        if (pending.signal.aborted) return;
      } catch (err) {
        if (!pending.signal.aborted) {
          setBusy(false);
          setError(
            err instanceof Error
              ? err.message
              : tr('加载示例失败，请重试', 'Could not load this example. Please retry.'),
          );
        }
        return;
      }
    } else controller.current?.abort();
    closing.current = true;
    const exit = only
      ? undefined
      : animate(
          node,
          [
            { opacity: 1, transform: 'none' },
            { opacity: 0, transform: 'translateY(5px) scale(.985)' },
          ],
          130,
          0,
          'ease-in',
        );
    if (exit) await exit.finished.catch(() => undefined);
    if (!node.isConnected) return;
    node.close();
    onClose(apply);
  }

  function hint() {
    if (error) return error;
    if (busy) return tr('正在准备示例…', 'Preparing…');
    const idle = tr('不会自动发送', 'Review before sending');
    if (!example) return query.trim() ? keep : idle;
    if (needsFile)
      return example.command?.input_files?.max === 1
        ? tr('请先选择一份年报', 'Choose a report')
        : tr('请选择 2–5 份年报', 'Choose 2–5 reports');
    if (blank) return tr('请先补充问题', 'Enter a question');
    if ((query.trim() && query !== edit.text) || hasFiles)
      return tr('将替换当前草稿，不会自动发送', 'Replaces your draft. Review before sending.');
    return idle;
  }

  return (
    <dialog
      id='livePreview'
      ref={dialog}
      aria-labelledby='liveTitle'
      aria-busy={busy}
      data-expert={expert ? (drawing ? 'drawing' : task ? 'task' : 'suite') : undefined}
      data-binding={binding ? '' : undefined}
      onCancel={e => {
        e.preventDefault();
        if (drawing) setDrawing(false);
        else void finish();
      }}
      onClick={e => {
        if (e.target !== e.currentTarget) return;
        const r = e.currentTarget.getBoundingClientRect();
        if (e.clientX < r.left || e.clientX > r.right || e.clientY < r.top || e.clientY > r.bottom) void finish();
      }}
      onKeyDown={e => {
        if (
          e.nativeEvent.isComposing ||
          e.ctrlKey ||
          e.metaKey ||
          e.altKey ||
          !['ArrowLeft', 'ArrowRight'].includes(e.key)
        )
          return;
        const target = e.target as HTMLElement;
        if (target.matches('textarea,select')) return;
        e.preventDefault();
        const delta = e.key === 'ArrowLeft' ? -1 : 1;
        const buttons = target.closest('.live-periods')?.querySelectorAll('button');
        if (buttons) {
          const button = buttons[(period + delta + buttons.length) % buttons.length];
          button.focus();
          button.click();
        } else step(delta);
      }}
    >
      <div className='live-dialog-body' data-tint={tint}>
        <header>
          <div className='preview-heading'>
            <div className='preview-emblem' aria-hidden='true'>
              <Icon name={card.icon} />
            </div>
            <div>
              <h2 id='liveTitle' aria-live='polite'>
                {card.title}
              </h2>
              <p className='preview-subtitle'>{card.hint}</p>
            </div>
          </div>
          <div className='live-dialog-tools'>
            <button
              type='button'
              className='dialog-back round'
              aria-label={prev}
              title={prev + ' (←)'}
              disabled={index === 0 || busy}
              onClick={() => step(-1)}
            >
              <Icon name='left' />
            </button>
            <span className='preview-page' aria-live='polite'>
              <b>{index + 1}</b>
              <span>/</span>
              <span>{cards.length}</span>
            </span>
            <button
              type='button'
              className='dialog-fwd round'
              aria-label={next}
              title={next + ' (→)'}
              disabled={index === cards.length - 1 || busy}
              onClick={() => step(1)}
            >
              <Icon name='right' />
            </button>
            <span className='preview-divider' />
            <button
              type='button'
              className='dialog-close round'
              aria-label={tr('关闭预览', 'Close preview')}
              title={tr('关闭预览', 'Close preview') + ' (Esc)'}
              onClick={() => finish()}
            >
              <Icon name='close' />
            </button>
          </div>
        </header>
        <div
          className='live-detail'
          id='expertContent'
          ref={el => {
            el?.toggleAttribute('inert', busy);
          }}
        >
          {expert && <ExpertMenu key={'menu:' + expert.id} expert={expert} current={task} tr={tr} onChange={choose} />}
          {showArt && (
            <Showcase
              key={previewCard.id}
              card={previewCard}
              period={example ? period : undefined}
              tr={tr}
              back={drawing ? () => setDrawing(false) : undefined}
              step={step}
            />
          )}
          {example && (
            <section className='live-options' hidden={drawing} aria-label={tr('配置示例', 'Configure example')}>
              {task && (
                <TaskHeader
                  task={task}
                  tr={tr}
                  sample={sample}
                  onShow={() => setDrawing(true)}
                  onSample={i => {
                    setPositions(prev => ({ ...prev, [command]: i }));
                    setError('');
                    animate(
                      dialog.current?.querySelector('.edit-box') || null,
                      [{ opacity: 0.48 }, { opacity: 1 }],
                      175,
                    );
                  }}
                />
              )}
              <Materials
                key={example.id}
                example={example}
                tr={tr}
                database={database}
                inTask={!!task}
                files={files}
                onFiles={value => {
                  setUploads(prev => ({ ...prev, [example.id]: value }));
                  setError('');
                }}
              />
              {!!example.periods.length && (
                <div className='period-block'>
                  <h3>{tr('统计周期', 'Period')}</h3>
                  <div className='live-periods' role='group' aria-label={tr('统计周期', 'Period')}>
                    {example.periods.map((name, i) => (
                      <button
                        type='button'
                        key={name}
                        aria-pressed={period === i}
                        onClick={() => onPeriod(example.id, i)}
                      >
                        {name}
                      </button>
                    ))}
                  </div>
                </div>
              )}
              <PromptEditor key={key} tr={tr} example={example} edit={edit} onChange={update} initial={initial} />
            </section>
          )}
        </div>
        <footer>
          <span className='origin-note'>
            <span>
              <Icon name='code' />
            </span>
            <span className='origin-note-text'>{source}</span>
          </span>
          <span id='applyHint' role={error ? 'alert' : 'status'}>
            {hint()}
          </span>
          <div className='apply-row'>
            {shortcut && (
              <button
                type='button'
                className={task ? 'expert-only' : 'scene-only'}
                disabled={busy}
                title={label + ' · ' + keep}
                onClick={() => finish(true, true)}
              >
                {label}
              </button>
            )}
            <button
              type='button'
              className='live-apply'
              disabled={disabled}
              aria-describedby='applyHint'
              onClick={() => finish(true, !example)}
            >
              {example ? tr('使用此示例', 'Use example') : tr('使用整个套件', 'Use full suite')}
              <span>
                <Icon name='arrow' />
              </span>
            </button>
          </div>
        </footer>
      </div>
    </dialog>
  );
}
