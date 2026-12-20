import type { SuiteCommand, SuiteItem, SuiteRecommendedQuestion } from '@/types/suite';
import type { IconName } from './Icons';
import { collections, examples, shelves, type ExampleSpec, type Translate } from './content';
import { bundledFiles } from './resources';

export type Shelf = Exclude<keyof typeof shelves, 'semantic'> | 'experts';
interface Cover {
  id: string;
  title: string;
  hint: string;
  tint: string;
  icon: IconName;
  cover: string;
  back: string;
}

export interface Example extends Cover {
  suite?: SuiteItem;
  command?: SuiteCommand;
  skill?: string;
  db?: string;
  knowledge?: string;
  need?: string;
  origin: string;
  prompts: string[];
  periods: string[];
  defaultPeriod: number;
}

export interface Task {
  command: SuiteCommand;
  label: string;
  tip: string;
  icon: IconName;
  samples: Example[];
}

export interface Expert extends Cover {
  suite: SuiteItem;
  guide: string;
  tasks: Task[];
}

export type Card = Example | Expert;
export type GallerySelection = {
  suite?: SuiteItem;
  command?: SuiteCommand;
  skill?: string;
  draft?: { example: Example; prompt: string; files: File[] };
};

export const needsDatabase = (example: Example) =>
  !!example.db || (!!example.suite && example.suite.manifest_snapshot?.context_defaults?.datasource !== 'optional');

export function describe(example: Example, tr: Translate) {
  if (example.skill) return 'Skill · ' + example.skill;
  if (!example.suite) return 'DB-GPT · ' + example.origin;
  const suite = example.suite;
  const name = suite.name === 'db-analysis' ? tr('智能数据分析', 'Smart Data Analysis') : suite.display || suite.name;
  return [tr('专家套件', 'Expert suite') + ' · ' + name, example.command?.display || example.command?.name]
    .filter(Boolean)
    .join(' ');
}

// The registry has no question IDs. Use command, named database and the
// distinguishing subject of each shared command, never a translated list index.
const subjects: Record<string, RegExp> = {
  customers: /客户|customers/i,
  ticket: /客单价|average order value/i,
  sem0: /获客来源|acquisition channel|acquisition source/i,
  sem1: /口径与血缘|definitions and lineage|^compare january/i,
  sem2: /订单汇总防放大|prevent join fanout|^query order 1/i,
  sem3: /跨月收支|cross-month|^check january/i,
  weekly: /周报|weekly report/i,
  decline: /下滑|decline/i,
};

function findQuestion(spec: ExampleSpec, suite: SuiteItem) {
  return suite.manifest_snapshot?.recommended_questions?.find(
    q =>
      q.command === spec.command &&
      (q.database_name || '') === (spec.db || '') &&
      (!subjects[spec.id] ||
        subjects[spec.id].test([q.title, q.text, q.title_en, q.text_en].filter(Boolean).join(' '))),
  );
}

function illustration(spec: ExampleSpec): IconName {
  if (spec.suite === 'db-query') return 'searchDb';
  if (spec.suite === 'legal-expert-suite') return 'scales';
  if (spec.template || spec.command === '/dashboard' || spec.skill === 'dashboard-builder') return 'grid';
  return spec.id === 'create_sql_skill' ? 'bolt' : 'report';
}

function templatePeriods(retail: boolean, tr: Translate) {
  return retail
    ? [tr('第一季度', 'Q1'), tr('第二季度', 'Q2'), tr('第三季度', 'Q3')]
    : [tr('1–8 月', 'Jan–Aug'), tr('1–4 月', 'Jan–Apr'), tr('5–8 月', 'May–Aug')];
}

function buildExample(
  spec: ExampleSpec,
  suites: SuiteItem[],
  tr: Translate,
  translate: (key: string) => string,
): Example | undefined {
  const suite = suites.find(s => s.name === spec.suite);
  const command = suite?.manifest_snapshot?.commands?.find(cmd => cmd.name === spec.command);
  if (spec.suite && (!suite || !command)) return;
  const retail = spec.db === 'Walmart_Sales';
  const periods = spec.template ? templatePeriods(retail, tr) : [];
  // A bundled example keeps its file-specific question even when it runs a suite command.
  const homePrompt = !suite || !!bundledFiles[spec.id];
  const question = suite && !homePrompt && !spec.template ? findQuestion(spec, suite) : undefined;
  const prompts = spec.template
    ? periods.map(period => {
        const date = retail ? tr('2012 年' + period, period + ' 2012') : tr('2018 年 ' + period, period + ' 2018');
        return tr(...spec.template!).replace('PERIOD', date);
      })
    : [homePrompt ? translate('example_' + spec.id + '_query') : question?.text || (spec.prompt && tr(...spec.prompt))];
  if (!prompts[0]) return;
  return {
    id: spec.id,
    title: tr(...spec.title),
    hint: tr(...spec.hint),
    tint: spec.tint,
    icon: illustration(spec),
    cover: spec.id,
    back: spec.back,
    skill: spec.skill,
    db: question?.database_name || spec.db,
    knowledge: spec.knowledge,
    suite,
    command,
    periods,
    defaultPeriod: spec.template && retail ? 2 : 0,
    prompts: prompts.filter((p): p is string => !!p),
    origin: homePrompt
      ? tr('v0.8.3 首页', 'v0.8.3 home')
      : spec.template
        ? tr('自定义模板 · 样本库', 'Demo template')
        : !question && spec.suite === 'db-query'
          ? tr('main 技能参数示例', 'Skill arguments')
          : tr('main 推荐问题', 'Recommended question'),
  };
}

function buildExpert(suite: SuiteItem, byId: Map<string, Example>, tr: Translate): Expert {
  const spec = collections.find(item => item.id === suite.name);
  const manifest = suite.manifest_snapshot;
  const name = suite.display || suite.name;
  const header: Cover = {
    id: suite.name,
    title: spec ? tr(...spec.title) : name,
    hint: spec ? tr(...spec.hint) : manifest?.description || name,
    icon: spec?.icon || 'layers',
    tint: spec?.tint || 'blue',
    cover: spec?.cover || 'create_sql_skill',
    back: spec?.back || 'schema',
  };
  const order = Object.keys(spec?.tasks || {});
  const priority = (cmd: SuiteCommand) => {
    const index = order.indexOf(cmd.skill || '');
    return index < 0 ? order.length : index;
  };
  const tasks = [...(manifest?.commands ?? [])]
    .sort((a, b) => priority(a) - priority(b))
    .map(command => {
      const item = spec?.tasks[command.skill || ''];
      const label = item ? tr(...item.label) : command.display || command.name;
      const tip = item ? tr(item.tip, command.description || label) : command.description || '';
      const samples = (item?.examples || []).flatMap(id => {
        const example = byId.get(id);
        return example?.command?.name === command.name && example.suite === suite ? [example] : [];
      });
      if (!samples.length) {
        const questions = manifest?.recommended_questions?.filter(q => q.command === command.name && q.text) || [];
        const fallback = item?.prompt ? tr(...item.prompt) : command.prefill || command.example || tip;
        const suggestions: SuiteRecommendedQuestion[] = questions.length ? questions : [{ text: fallback }];
        suggestions.forEach((question, index) =>
          samples.push({
            ...header,
            id: [suite.name, command.name, index].join(':'),
            title: question.title || label,
            cover: '',
            need: item?.need ? tr(...item.need) : command.prefill || tip,
            origin: questions.length
              ? tr('套件推荐问题', 'Suite question')
              : item?.prompt && suite.name !== 'db-analysis'
                ? tr('套件用法改编', 'Adapted suite example')
                : tr('套件用法', 'Suite example'),
            command,
            suite,
            db: question.database_name,
            periods: [],
            defaultPeriod: 0,
            prompts: [question.text],
          }),
        );
      }
      return { command, icon: item?.icon || 'bolt', label, tip, samples };
    });
  return { ...header, suite, tasks, guide: spec ? tr(...spec.guide) : header.hint };
}

export function createCatalog(
  suites: SuiteItem[],
  skills: readonly { name: string }[],
  tr: Translate,
  translate: (key: string) => string,
) {
  const available = suites.filter(s => s.status === 'enabled');
  const byId = new Map<string, Example>();
  for (const spec of examples) {
    if (spec.skill && !skills.some(skill => skill.name === spec.skill)) continue;
    const example = buildExample(spec, available, tr, translate);
    if (example) byId.set(example.id, example);
  }
  const select = (ids: string[]) => ids.flatMap(id => byId.get(id) || []);
  const general = select(shelves.query);
  const order = (suite: SuiteItem) => {
    const index = collections.findIndex(spec => spec.id === suite.name);
    return index < 0 ? collections.length : index;
  };
  const experts = available.map(suite => buildExpert(suite, byId, tr)).sort((a, b) => order(a.suite) - order(b.suite));
  const groups: Record<Shelf, Card[]> = {
    all: select(shelves.all),
    query: [...general, ...select(shelves.semantic)],
    analysis: select(shelves.analysis),
    dashboard: select(shelves.dashboard),
    finance: select(shelves.finance),
    templates: select(shelves.templates),
    experts,
  };
  return { groups, boundary: general.length };
}
