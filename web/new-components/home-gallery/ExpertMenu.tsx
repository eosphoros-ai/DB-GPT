import type { Expert, Task } from './catalog';
import type { Translate } from './content';
import { Icon } from './Icons';
import { scrollBehavior } from './motion';

interface MenuProps {
  expert: Expert;
  current?: Task;
  tr: Translate;
  onChange: (task?: Task) => void;
}

export function ExpertMenu({ expert, current, tr, onChange }: MenuProps) {
  function row(task?: Task) {
    const cmd = task?.command;
    const code = cmd?.display || cmd?.name || '';
    return (
      <button
        type='button'
        key={cmd?.name || 'suite'}
        className='expert-row'
        aria-controls='expertContent'
        data-skill={cmd?.skill || cmd?.name || 'suite'}
        aria-pressed={current === task}
        title={cmd ? code + ' · ' + (cmd.skill || task?.label) : tr('直接使用整个套件', 'Use the entire suite')}
        onClick={e => {
          onChange(task);
          const button = e.currentTarget;
          const menu = button.parentElement;
          if (menu && menu.scrollWidth > menu.clientWidth)
            menu.scrollTo({
              left: button.offsetLeft + (button.offsetWidth - menu.clientWidth) / 2,
              behavior: scrollBehavior(),
            });
        }}
      >
        <Icon name={task?.icon || 'layers'} />
        <span>{task?.label || tr('整个套件', 'Full suite')}</span>
        {!task ? (
          <small>{tr('按问题匹配技能', 'Automatic skill selection')}</small>
        ) : (
          /^\/[a-z0-9-]+$/.test(code) && <code>{code}</code>
        )}
        <Icon name='right' />
      </button>
    );
  }
  return (
    <nav
      className='expert-menu'
      aria-label={tr('套件与单项技能', 'Suite and skills')}
      onKeyDown={e => {
        if (!['ArrowUp', 'ArrowDown', 'Home', 'End'].includes(e.key)) return;
        e.preventDefault();
        const items = Array.from(e.currentTarget.querySelectorAll('button'));
        const i = items.indexOf(e.target as HTMLButtonElement);
        const next =
          e.key === 'Home'
            ? 0
            : e.key === 'End'
              ? items.length - 1
              : (i + (e.key === 'ArrowUp' ? -1 : 1) + items.length) % items.length;
        items[next].focus();
        items[next].click();
      }}
    >
      {row()}
      {!!expert.tasks.length && (
        <div className='expert-caption'>
          {tr('单项技能', 'Skills')}
          <span>{expert.tasks.length}</span>
        </div>
      )}
      {expert.tasks.map(row)}
    </nav>
  );
}

interface HeaderProps {
  task: Task;
  tr: Translate;
  sample: number;
  onSample: (index: number) => void;
  onShow: () => void;
}
export function TaskHeader({ task, tr, sample, onSample, onShow }: HeaderProps) {
  const { samples, command } = task;
  const example = samples[sample];
  return (
    <div className='expert-task'>
      <div className='expert-task-head'>
        <strong className='expert-task-name' aria-live='polite'>
          {task.label}
        </strong>
        {!example.db && (
          <code className='expert-command' title={command.skill}>
            {command.display || command.name}
          </code>
        )}
        {example.cover && (
          <button type='button' className='expert-view' onClick={onShow}>
            <span>
              <Icon name='eye' />
            </span>
            {tr('查看图示', 'View chart')}
          </button>
        )}
      </div>
      <p className='expert-task-guide'>{task.tip}</p>
      {samples.length > 1 && (
        <label className='expert-example-switch'>
          <span>{tr('切换示例', 'Example')}</span>
          <select
            className='expert-pick'
            aria-label={tr('切换技能示例', 'Change skill example')}
            value={sample}
            onChange={e => onSample(Number(e.target.value))}
          >
            {samples.map((c, i) => (
              <option key={c.id} value={i}>
                {c.id === 'customers'
                  ? tr('Top 10 客户 GMV 及环比', 'Top 10 by GMV and growth')
                  : (c.id.startsWith('sem') ? tr('语义中心 · ', 'Semantic Center · ') : '') + c.title}
              </option>
            ))}
          </select>
          <span className='expert-count'>
            {sample + 1} / {samples.length}
          </span>
        </label>
      )}
    </div>
  );
}
