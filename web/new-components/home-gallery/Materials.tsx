import type { SuiteCommand } from '@/types/suite';
import { suiteCommandFileError, validateSuiteCommandFiles } from '@/utils/suite-command-inputs';
import { useEffect, useRef, useState } from 'react';
import type { Example } from './catalog';
import type { Translate } from './content';
import { Icon, type IconName } from './Icons';
import { bundledFiles, openExampleFile } from './resources';

function material(
  example: Example,
  db: string | undefined,
  tr: Translate,
): [string, IconName | 'csv' | 'pdf', string, string] {
  const choose = tr('选择业务数据库', 'Select a database');
  const sample = tr('示例数据库', 'Example database');
  if (example.need) {
    const title = tr('准备材料', 'Materials');
    if (example.suite?.manifest_snapshot?.context_defaults?.datasource !== 'optional')
      return [title, 'db', db || choose, example.need];
    if (example.suite.name === 'legal-expert-suite')
      return [title, 'scales', tr('案情与证据', 'Case and evidence'), example.need];
    return [
      title,
      'server',
      example.suite.name === 'mysql-ops-expert' ? tr('MySQL 实例信息', 'MySQL instance') : example.title,
      example.need,
    ];
  }
  const legal = tr('参考材料', 'Reference');
  switch (example.id) {
    case 'contract':
      return [
        legal,
        'scales',
        tr('采购合同', 'Purchase contract'),
        tr('准备合同文本，并说明我方是买方还是卖方', 'Provide the contract and specify buyer or seller.'),
      ];
    case 'dispute':
      return [
        legal,
        'scales',
        tr('货款纠纷材料', 'Payment dispute'),
        tr('准备欠款凭证和履约时间线', 'Include proof of debt and a timeline.'),
      ];
    case 'draft':
      return [
        legal,
        'scales',
        tr('履约凭证', 'Evidence of delivery'),
        tr('准备聊天记录和送货单', 'Include messages and delivery receipts.'),
      ];
    case 'research':
      return [
        legal,
        'scales',
        tr('《中华人民共和国民法典》', 'Civil Code of China'),
        tr('检索现行条文，核对法规出处', 'Check current provisions and citations.'),
      ];
    case 'walmart_sales':
      return [
        tr('示例数据', 'Sample data'),
        'csv',
        bundledFiles.walmart_sales.name,
        tr('内置 CSV · 6,435 行，8 列', 'Built-in CSV · 6,435 rows, 8 columns'),
      ];
    case 'fin_report':
      return [
        tr('年报原文', 'Annual report'),
        'pdf',
        tr('海翔药业 2019 年年度报告.pdf', 'Haixiang 2019 annual report.pdf'),
        tr('内置 PDF 文件 · 从第 7 页开始', 'Built-in PDF · starting on page 7'),
      ];
    case 'create_sql_skill':
      return [
        tr('使用技能', 'Skill'),
        'bolt',
        'skill-creator',
        tr('创建自定义技能，无需连接数据库', 'Create a custom skill without a database.'),
      ];
  }
  if (example.db) {
    if (example.periods.length)
      return [
        sample,
        'db',
        example.db,
        example.db === 'Walmart_Sales'
          ? tr('2012 年示例数据', '2012 demo data')
          : tr('2018 年示例数据', '2018 demo data'),
      ];
    if (example.knowledge)
      return [
        sample,
        'db',
        example.db,
        tr('需同时加载 Olist 指标知识库', 'Also loads the Olist metrics knowledge base.'),
      ];
    if (example.db === 'Semantic_Commerce_Case')
      return [
        tr('语义专题', 'Semantic Center'),
        'db',
        example.db,
        tr('运行前请先导入语义中心案例库', 'Import the Semantic Center demo before running.'),
      ];
    return [sample, 'db', example.db, tr('使用示例时将选中此数据库', 'This database will be selected automatically.')];
  }
  return [
    tr('数据来源', 'Data source'),
    'db',
    db || choose,
    db
      ? tr('将沿用当前数据库，可在发送前切换', 'Keep this database or switch before sending.')
      : tr('使用后选择包含相关业务表的数据库', 'Select a database with the relevant tables.'),
  ];
}

interface Props {
  example: Example;
  tr: Translate;
  database?: string;
  inTask: boolean;
  files: File[];
  onFiles: (value: File[]) => void;
}

function FilePicker({
  command,
  tr,
  files,
  onFiles,
}: Pick<Props, 'tr' | 'files' | 'onFiles'> & { command: SuiteCommand }) {
  const input = useRef<HTMLInputElement>(null);
  const [error, setError] = useState('');
  const [over, setOver] = useState(false);
  const rules = command.input_files!;
  const one = rules.max === 1;
  const range = rules.min === rules.max ? String(rules.min) : rules.min + '–' + rules.max;
  function change(list: FileList | null) {
    if (!list?.length) return;
    const next = Array.from(list);
    const problem = validateSuiteCommandFiles(command, next);
    setError(problem ? suiteCommandFileError(problem, command, tr('zh', 'en')) : '');
    if (!problem) onFiles(next);
  }
  return (
    <div
      className={'pdf-material' + (over ? ' over' : '')}
      onDragOver={e => {
        e.preventDefault();
        setOver(true);
      }}
      onDragLeave={() => setOver(false)}
      onDrop={e => {
        e.preventDefault();
        e.stopPropagation();
        setOver(false);
        change(e.dataTransfer.files);
      }}
    >
      <input
        ref={input}
        className='pdf-input'
        type='file'
        accept={rules.types.join(',')}
        multiple={!one}
        hidden
        onChange={e => {
          change(e.currentTarget.files);
          e.currentTarget.value = '';
        }}
      />
      <button type='button' className='choose-pdf' aria-describedby='pdfHelp' onClick={() => input.current?.click()}>
        <span>
          <Icon name='upload' />
        </span>
        <span>
          {files.length
            ? tr('重新选择 PDF', 'Choose again')
            : tr('选择 ' + range + ' 份 PDF 年报', 'Choose ' + range + ' PDF report' + (one ? '' : 's'))}
        </span>
      </button>
      <div className='file-names'>
        {files.map((file, i) => (
          <div key={i}>
            <Icon name='file' />
            <span>{file.name}</span>
            <button
              className='round'
              type='button'
              aria-label={tr('移除 ', 'Remove ') + file.name}
              onClick={() => {
                onFiles(files.filter((_, n) => i !== n));
                setError('');
              }}
            >
              <Icon name='close' />
            </button>
          </div>
        ))}
      </div>
      <p id='pdfHelp' className={'pdf-state' + (error ? ' error' : '')} role='status'>
        {error ||
          tr(
            '点击「使用此示例」后上传，发送前可移除。',
            'Files upload when you use this example. Remove them before sending if needed.',
          )}
      </p>
    </div>
  );
}

function FileButton({ id, tr }: { id: string; tr: Translate }) {
  const worker = useRef<AbortController>();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(false);
  useEffect(() => () => worker.current?.abort(), []);
  async function open() {
    const controller = new AbortController();
    worker.current = controller;
    setBusy(true);
    setError(false);
    try {
      await openExampleFile(id, controller.signal, tr);
    } catch {
      if (!controller.signal.aborted) setError(true);
    } finally {
      if (!controller.signal.aborted) setBusy(false);
    }
  }
  const pdf = id === 'fin_report';
  const title = pdf
    ? tr('打开年报原文（第 7 页）', 'Open the annual report at page 7')
    : tr('下载 ', 'Download ') + bundledFiles[id].name;
  return (
    <button type='button' className='sample-link' title={title} aria-label={title} disabled={busy} onClick={open}>
      {busy ? (
        '…'
      ) : error ? (
        tr('重试', 'Retry')
      ) : pdf ? (
        <>
          {tr('查看', 'Open')}
          <Icon name='external' />
        </>
      ) : (
        <>
          <Icon name='download' />
          {tr('下载', 'Download')}
        </>
      )}
    </button>
  );
}

export function Materials({ example, tr, database, inTask, files, onFiles }: Props) {
  const [title, icon, name, description] = material(example, database, tr);
  const { command, suite, skill, id } = example;
  const upload = command?.input_files && !bundledFiles[id];
  const showBinding = (suite || skill) && id !== 'create_sql_skill' && (!inTask || !!example.db);
  const bindingName =
    skill ||
    (suite?.name === 'db-analysis' ? tr('智能数据分析', 'Smart Data Analysis') : suite?.display || suite?.name);
  return (
    <div className='material-block'>
      <h3 className='material-title'>{upload ? tr('选择年报', 'Select reports') : title}</h3>
      {upload ? (
        <FilePicker command={command} tr={tr} files={files} onFiles={onFiles} />
      ) : (
        <div className='live-source'>
          <span className='source-kind' data-type={icon}>
            <Icon name={icon === 'csv' ? 'table' : icon === 'pdf' ? 'file' : icon} />
          </span>
          <div className='source-text'>
            <strong title={bundledFiles[id]?.name || name}>{name}</strong>
            <span className='live-binding' title={example.knowledge}>
              {description}
            </span>
          </div>
          {bundledFiles[id] && <FileButton id={id} tr={tr} />}
        </div>
      )}
      {showBinding && (
        <div className='context-binding' data-kind={skill ? 'skill' : 'suite'}>
          <span className='binding-icon' aria-hidden='true'>
            <Icon name={skill ? 'bolt' : 'layers'} />
          </span>
          <span className='binding-type'>{skill ? 'Skill' : tr('专家套件', 'Expert suite')} ·</span>
          <span className='binding-name'>{bindingName}</span>
          {command && <code className='binding-command'>{command.display || command.name}</code>}
        </div>
      )}
    </div>
  );
}
