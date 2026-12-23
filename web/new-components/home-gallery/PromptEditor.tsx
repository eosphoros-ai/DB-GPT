import { useEffect, useLayoutEffect, useRef, useState } from 'react';
import type { Example } from './catalog';
import type { Translate } from './content';
import { Icon } from './Icons';
import { refinements } from './refinements';

export interface Edit {
  text: string;
  additions: string[];
}
function lastAddition(text: string, line: string) {
  return (text + '\n').lastIndexOf('\n' + line + '\n');
}
function removeLine(text: string, line: string) {
  const at = lastAddition(text, line);
  return at < 0 ? text : text.slice(0, at) + text.slice(at + 1 + line.length);
}

// Only exact, still-selected supplements expire with the dialog. If the
// user rewrites a sentence it becomes part of their personal draft.
export function manualText({ text, additions }: Edit) {
  return additions.reduce(removeLine, text);
}
export function fitPrompt(input: HTMLTextAreaElement | null) {
  if (!input?.clientWidth) return;
  input.style.flex = 'none';
  input.style.height = '0px';
  const compact =
    input.closest('[data-expert]')?.querySelector('.context-binding') && window.matchMedia('(min-width:821px)').matches;
  const height = Math.max(compact ? 48 : 82, Math.min(input.scrollHeight + 2, 240)) + 'px';
  input.style.height = height;
  input.style.flex = '1 0 ' + height;
}

interface Props {
  example: Example;
  tr: Translate;
  initial: string;
  edit: Edit;
  onChange: (edit: Edit) => void;
}
export function PromptEditor({ example, tr, initial, edit, onChange }: Props) {
  const { text, additions } = edit;
  const ref = useRef<HTMLTextAreaElement>(null);
  const [copied, setCopied] = useState<boolean>();
  useLayoutEffect(() => {
    const input = ref.current;
    if (!input) return;
    fitPrompt(input);
    const resize = () => fitPrompt(input);
    window.addEventListener('resize', resize);
    return () => window.removeEventListener('resize', resize);
  }, [text]);
  useEffect(() => {
    if (copied === undefined) return;
    const timer = window.setTimeout(() => setCopied(undefined), 1900);
    return () => clearTimeout(timer);
  }, [copied]);

  const empty = !text.trim();
  const changed = text !== initial;
  const state = empty ? 'empty' : additions.length ? 'supplement' : changed ? 'changed' : 'initial';
  const options = refinements[example.id] || refinements[example.command?.name || ''] || [];
  const title = example.periods.length
    ? tr('模板提问', 'Template prompt')
    : example.suite?.name === 'legal-expert-suite'
      ? tr('任务描述', 'Task description')
      : ['schema', 'metric'].includes(example.id)
        ? tr('示例参数', 'Example arguments')
        : tr('示例问题', 'Example question');

  function toggle(line: string) {
    const selected = additions.includes(line);
    onChange(
      selected
        ? { text: removeLine(text, line), additions: additions.filter(l => l !== line) }
        : { text: text + '\n' + line, additions: [...additions, line] },
    );
    setCopied(undefined);
    if (!selected && ref.current) {
      const input = ref.current;
      requestAnimationFrame(() => {
        input.scrollTop = input.scrollHeight;
      });
    }
  }

  async function copy() {
    try {
      await navigator.clipboard.writeText(text);
      if (ref.current?.value === text) setCopied(true);
    } catch {
      if (ref.current?.value !== text) return;
      ref.current.select();
      setCopied(false);
    }
  }

  return (
    <div className='question-block'>
      <div className='prompt-tools'>
        <label className='live-question' htmlFor='exampleQuestion'>
          {title}
        </label>
        {changed && (
          <button
            className='reset-prompt'
            type='button'
            title={tr('恢复当前示例的原始内容', 'Restore the original question')}
            onClick={() => {
              onChange({ text: initial, additions: [] });
              setCopied(undefined);
              ref.current?.focus({ preventScroll: true });
              ref.current?.setSelectionRange(0, 0);
            }}
          >
            <span>
              <Icon name='undo' />
            </span>
            {tr('还原', 'Reset')}
          </button>
        )}
        <button className='copy-prompt' type='button' aria-live='polite' disabled={empty} onClick={copy}>
          <span>
            <Icon name={copied ? 'check' : 'copy'} />
          </span>
          {copied === undefined
            ? tr('复制', 'Copy')
            : copied
              ? tr('已复制', 'Copied')
              : tr('请手动复制', 'Copy manually')}
        </button>
      </div>
      <div className='edit-box' onClick={() => ref.current?.focus()}>
        <textarea
          className='live-prompt'
          rows={4}
          id='exampleQuestion'
          ref={ref}
          spellCheck={false}
          value={text}
          placeholder={tr('请输入你的问题', 'Enter a question')}
          onChange={e => {
            const value = e.currentTarget.value;
            setCopied(undefined);
            onChange({ text: value, additions: additions.filter(line => lastAddition(value, line) >= 0) });
          }}
        />
        <div className='edit-note' data-state={state}>
          {!empty && <Icon name={changed ? 'check' : 'pen'} />}
          <span>
            {empty
              ? tr('请输入内容后再使用', 'Enter a question to continue')
              : additions.length
                ? tr('补充要求仅本次生效', 'Extras apply this time only')
                : changed
                  ? tr('已修改，切换示例时保留', 'Edits kept while browsing')
                  : tr('可直接编辑', 'Editable')}
          </span>
        </div>
      </div>
      {!!options.length && (
        <div className='prompt-extras' role='group' aria-label={tr('补充要求', 'Additional instructions')}>
          <span>{tr('补充要求', 'Extras')}</span>
          {options.map(([label, content]) => {
            const line = tr(...content);
            return (
              <button
                type='button'
                title={line}
                key={line}
                disabled={empty}
                aria-pressed={additions.includes(line)}
                onClick={() => toggle(line)}
              >
                <Icon name='plus' />
                <Icon name='check' />
                {tr(...label)}
              </button>
            );
          })}
        </div>
      )}
    </div>
  );
}
