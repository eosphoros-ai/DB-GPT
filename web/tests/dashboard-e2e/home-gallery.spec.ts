import { expect, test, type Page } from '@playwright/test';
import { readFileSync } from 'node:fs';
import path from 'node:path';

const skills = ['csv-data-analysis', 'dashboard-builder', 'financial-report-analyzer', 'skill-creator'];
const databaseNames = ['Olist_Ecommerce', 'Walmart_Sales', 'Semantic_Commerce_Case'];
const suiteNames = [
  'db-query',
  'db-analysis',
  'financial-analysis',
  'legal-expert-suite',
  'sql-optimization-expert',
  'metadata-architecture-expert',
  'mysql-ops-expert',
];

// Use the shipped questions and skill names so a renamed command or a
// reordered manifest cannot silently attach the wrong task to a card.
function suiteFixture(name: string, id: number) {
  const dir = path.resolve(process.cwd(), '../assets/suites', name);
  const plugin = JSON.parse(readFileSync(path.join(dir, '.dbgpt-plugin/plugin.json'), 'utf8'));
  const commands = plugin.skills.flatMap((folder: string) => {
    const header = readFileSync(path.join(dir, folder, 'SKILL.md'), 'utf8').split('---')[1];
    const field = (key: string) => header.match(new RegExp('^' + key + ': (.+)$', 'm'))?.[1]?.trim();
    if (field('user-invocable') !== 'true') return [];
    const skill = field('name');
    return [
      {
        skill,
        name: field('command') || '/' + field('name_zh'),
        display_en: field('command-en'),
        description_en: field('description_en'),
        input_files:
          name === 'financial-analysis'
            ? {
                min: skill === 'annual-report' ? 1 : 2,
                max: skill === 'annual-report' ? 1 : 5,
                types: ['application/pdf'],
              }
            : undefined,
      },
    ];
  });
  return {
    id,
    name,
    version: plugin.version,
    display: plugin.displayNameCn,
    source: 'official',
    status: 'enabled',
    manifest_snapshot: { ...plugin.dbgpt, commands, display_en: plugin.displayNameEn || plugin.displayName },
  };
}

async function setup(page: Page, locale = 'zh', databases = databaseNames) {
  await page.emulateMedia({ reducedMotion: 'reduce' });
  await page.addInitScript(lang => {
    localStorage.setItem('__db_gpt_lng_key', lang);
    localStorage.setItem('__db_gpt_theme_key', 'light');
  }, locale);
  const sent: Array<{ user_input: string; ext_info: Record<string, unknown> }> = [];
  const requests: string[] = [];
  const errors: string[] = [];
  page.on('pageerror', err => errors.push(err.message));
  const registry = suiteNames.map(suiteFixture);
  let uploads = 0;
  await page.route('**/api/**', route => {
    const req = route.request();
    const url = new URL(req.url()).pathname;
    requests.push(url);
    let data: unknown = [];
    if (url === '/api/v1/model/types') data = ['test-model'];
    if (url === '/api/v1/suites') data = registry;
    if (url === '/api/v1/skills/list') data = skills.map(name => ({ id: name, name, type: 'official' }));
    if (url === '/api/v2/serve/datasources')
      data = databases.map((db_name, id) => ({ id: id + 1, db_name, type: 'sqlite' }));
    if (url === '/api/v1/examples/use')
      data = req.postDataJSON().example_id === 'fin_report' ? '/uploads/Haixiang.pdf' : '/uploads/Walmart_Sales.csv';
    if (url === '/api/v1/examples/prepare') data = { name: 'Olist_Analytics_Governance_Demo_v2', id: 42 };
    if (url === '/api/v1/agent/files' && req.method() === 'POST') {
      uploads++;
      data = [
        {
          file_id: 'file-' + uploads,
          media_type: 'application/pdf',
          size: 7,
          name: uploads + '.pdf',
          kind: 'pdf',
          ordinal: uploads,
          status: 'ready',
        },
      ];
    }
    if (url === '/api/v1/chat/react-agent') {
      sent.push(req.postDataJSON());
      return route.fulfill({ contentType: 'text/event-stream', body: 'data: [DONE]\n\n' });
    }
    return route.fulfill({ json: { data, success: true, err_code: null, err_msg: null } });
  });
  await page.goto('/');
  const rail = page.locator('#caseRail');
  await expect(rail.locator('[data-card]')).toHaveCount(8);
  const input = page.locator('.suite-composer textarea').first();
  const dialog = page.locator('#livePreview');
  const open = async (id: string) => {
    await rail.locator('[data-card="' + id + '"]').click();
    await expect(dialog).toBeVisible();
  };
  const tab = (name: string) => page.locator('[data-filter="' + name + '"]').click();
  const apply = async (selector = '.live-apply') => {
    await dialog.locator(selector).click();
    await expect(dialog).not.toBeVisible();
    expect(sent).toHaveLength(0);
  };
  const send = async () => {
    await input.press('Enter');
    await expect.poll(() => sent.length).toBe(1);
    expect(errors).toEqual([]);
    return sent[0].ext_info;
  };
  return { rail, input, dialog, open, tab, apply, send, requests, sent, errors };
}

test('featured order, keyboard browsing and dialog-only refinements', async ({ page }) => {
  const { rail, input, dialog, open, apply, send } = await setup(page);
  expect(await rail.locator('[data-card]').evaluateAll(nodes => nodes.map(n => n.getAttribute('data-card')))).toEqual([
    'walmart_sales',
    'ecommerce_dashboard',
    'customers',
    'sem2',
    'olist_ecommerce_report',
    'create_sql_skill',
    'db_profile_report',
    'fin_report',
  ]);
  await rail.press('ArrowRight');
  await expect.poll(() => rail.evaluate(node => node.scrollLeft)).toBeGreaterThan(0);
  await open('ecommerce_dashboard');
  await dialog.locator('.live-prompt').fill('自定义看板');
  await dialog.locator('.prompt-extras button').first().click();
  await expect(dialog.locator('.live-prompt')).toHaveValue(/增加月份/);
  await page.keyboard.press('Escape');
  await expect(input).toHaveValue('');
  await open('ecommerce_dashboard');
  await expect(dialog.locator('.live-prompt')).toHaveValue('自定义看板');
  await expect(dialog.locator('.prompt-extras [aria-pressed=true]')).toHaveCount(0);
  await apply();
  await expect(page.getByTestId('skill-composer-prefix')).toHaveText('dashboard-builder');
  await expect(page.getByTestId('suite-composer-prefix')).toHaveCount(0);
  expect(await send()).toMatchObject({
    database_name: 'Olist_Ecommerce',
    skill_name: 'dashboard-builder',
    creation_mode: 'dashboard',
  });
});

test('removing a skill keeps the edited question and the selected database', async ({ page }) => {
  const { open, apply, input, send } = await setup(page);
  const composer = page.locator('.suite-composer');
  const skill = composer.locator('button:has(.anticon-thunderbolt)');
  const database = composer.locator('button:has(.anticon-database)');
  await open('ecommerce_dashboard');
  await apply();
  for (const button of [skill, database]) {
    await expect(button).toHaveAttribute('aria-pressed', 'true');
    await expect(button).not.toHaveCSS('background-image', 'none');
  }
  await input.fill('查询订单总数');
  await composer.getByRole('button', { name: '取消技能 dashboard-builder' }).click();
  await expect(page.getByTestId('skill-composer-prefix')).toHaveCount(0);
  await expect(skill).toHaveAttribute('aria-pressed', 'false');
  await expect(database).toHaveAttribute('aria-pressed', 'true');
  await expect(input).toHaveValue('查询订单总数');
  const info = await send();
  expect(info.database_name).toBe('Olist_Ecommerce');
  expect(info.skill_id).toBeUndefined();
  expect(info.skill_name).toBeUndefined();
  expect(info.creation_mode).toBeUndefined();
});

test('a skill can be removed at the start of the prompt without discarding the file', async ({ page }) => {
  const { open, apply, input, send } = await setup(page, 'en');
  await open('walmart_sales');
  await apply();
  const remove = page.getByRole('button', { name: 'Remove skill csv-data-analysis' });
  await expect(remove).toBeVisible();
  await input.fill('Compare stores');
  await input.press('Home');
  await input.press('Backspace');
  await expect(remove).toHaveCount(0);
  await expect(input).toHaveValue('Compare stores');
  const info = await send();
  expect(info.file_path).toBe('/uploads/Walmart_Sales.csv');
  expect(info.skill_name).toBeUndefined();
});

test('the picker shortcut is removed with the skill and a suite replaces the skill label', async ({ page }) => {
  const { open, input, apply, tab } = await setup(page);
  await page.locator('.suite-composer button:has(.anticon-thunderbolt)').click();
  await page.locator('.manus-skill-menu:visible').getByText('dashboard-builder', { exact: true }).click();
  await expect(input).toHaveValue('/dashboard-builder ');
  await input.fill('/dashboard-builder 月度订单变化');
  await page.getByTestId('skill-composer-remove').click();
  await expect(input).toHaveValue('月度订单变化');
  await tab('dashboard');
  await open('ecommerce_dashboard');
  await apply();
  await expect(page.getByTestId('skill-composer-prefix')).toBeVisible();
  await open('walldash');
  await apply();
  await expect(page.getByTestId('skill-composer-prefix')).toHaveCount(0);
  await expect(page.getByTestId('suite-composer-prefix')).toContainText('/dashboard');
});

test('suite binding is plain text in both locations, shortcuts retain drafts and periods update questions', async ({
  page,
}) => {
  const { tab, open, dialog, input, apply, send } = await setup(page);
  await input.fill('保留这份草稿');
  await tab('dashboard');
  await open('walldash');
  await expect(dialog.locator('.origin-note-text')).toHaveText('专家套件 · 智能数据分析 /dashboard');
  await expect(dialog.locator('.context-binding')).toContainText('/dashboard');
  await expect(dialog.locator('a')).toHaveCount(0);
  await apply('.scene-only');
  await expect(input).toHaveValue('保留这份草稿');
  await page.locator('.live-topic').click();
  await open('sales');
  await dialog.locator('.live-periods button').first().click();
  await expect(dialog.locator('.live-prompt')).toHaveValue(/第一季度/);
  await apply();
  const info = await send();
  expect(info).toMatchObject({ database_name: 'Walmart_Sales', suite: 'db-analysis', suite_command: '/dashboard' });
  expect(info.skill_name).toBeUndefined();
});

test('both query groups share the rail, English text retains canonical identifiers', async ({ page }) => {
  const { tab, open, dialog, apply, send } = await setup(page, 'en');
  await tab('query');
  await expect(page.locator('.query-count')).toHaveText(['5', '4']);
  await page.locator('[data-query-group=semantic]').click();
  await expect(page.locator('[data-query-group=semantic]')).toHaveAttribute('aria-pressed', 'true');
  await open('sem2');
  await expect(dialog.locator('.live-prompt')).toHaveValue(/order 1/i);
  await apply();
  expect(await send()).toMatchObject({
    suite: 'db-query',
    suite_command: '/nl2sql',
    database_name: 'Semantic_Commerce_Case',
  });
});

test('English legal tasks have guidance even when the suite lacks English descriptions', async ({ page }) => {
  const { tab, open, dialog } = await setup(page, 'en');
  await tab('experts');
  await open('legal-expert-suite');
  await dialog.locator('[data-skill=contract-review]').click();
  await expect(dialog.locator('.expert-task-guide')).toHaveText(/flag.*risks/i);
});

test('all installed suite commands open and the expert task can switch between examples', async ({ page }) => {
  const { tab, rail, open, dialog, apply, send } = await setup(page);
  await tab('experts');
  await expect(rail.locator('[data-card]')).toHaveCount(7);
  for (const name of suiteNames) {
    await open(name);
    const rows = dialog.locator('[data-skill]:not([data-skill=suite])');
    await expect(rows).toHaveCount(suiteFixture(name, 1).manifest_snapshot.commands.length);
    for (const row of await rows.all()) {
      await row.click();
      await expect(dialog.locator('.live-prompt')).not.toHaveValue('');
    }
    await dialog.locator('.dialog-close').click();
  }
  await open('db-analysis');
  await dialog.locator('[data-skill=multi-step-analysis]').click();
  await expect(dialog.locator('.expert-pick option')).toHaveCount(3);
  await dialog.locator('.expert-pick').selectOption({ index: 1 });
  await expect(dialog.locator('.live-prompt')).toHaveValue(/华东/);
  await dialog.locator('.expert-view').click();
  await page.keyboard.press('Escape');
  await expect(dialog.locator('.live-prompt')).toBeVisible();
  await dialog.locator('.expert-pick').selectOption({ index: 0 });
  await apply();
  expect(await send()).toMatchObject({
    suite: 'db-analysis',
    suite_command: '/analyze',
    database_name: 'Walmart_Sales',
  });
});

test('Olist knowledge preparation replaces the staged CSV and its skill', async ({ page }) => {
  const { open, apply, send, requests } = await setup(page);
  await open('walmart_sales');
  await apply();
  expect(requests).toContain('/api/v1/examples/use');
  await open('olist_ecommerce_report');
  await apply();
  const info = await send();
  expect(info).toMatchObject({
    knowledge_space_id: 42,
    knowledge_space_name: 'Olist_Analytics_Governance_Demo_v2',
    database_name: 'Olist_Ecommerce',
  });
  expect(info.file_path).toBeUndefined();
  expect(info.skill_name).toBeUndefined();
});

test('closing a pending file import leaves the current draft intact', async ({ page }) => {
  const { open, input, dialog, sent } = await setup(page);
  let release!: () => void;
  const wait = new Promise<void>(resolve => {
    release = resolve;
  });
  await page.route('**/api/v1/examples/use', async route => {
    await wait;
    await route.fulfill({ json: { data: '/uploads/Walmart_Sales.csv', success: true } });
  });
  await input.fill('保留我的草稿');
  await open('walmart_sales');
  const pending = page.waitForRequest('**/api/v1/examples/use');
  await dialog.locator('.live-apply').click();
  await pending;
  await expect(dialog).toHaveAttribute('aria-busy', 'true');
  await page.keyboard.press('Escape');
  await expect(dialog).toBeHidden();
  release();
  await open('ecommerce_dashboard');
  await expect(input).toHaveValue('保留我的草稿');
  expect(sent).toHaveLength(0);
});

test('a narrow rail can be dragged without opening a card, and the dialog fits the screen', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  const { rail, dialog, errors } = await setup(page);
  await rail.scrollIntoViewIfNeeded();
  const rect = await rail.boundingBox();
  if (!rect) throw new Error('Expected the rail to be visible');
  const y = rect.y + rect.height / 2;
  await page.mouse.move(rect.x + rect.width * 0.7, y);
  await page.mouse.down();
  await page.mouse.move(rect.x + rect.width * 0.1, y, { steps: 12 });
  await page.mouse.up();
  await expect.poll(() => rail.evaluate(el => el.scrollLeft)).toBeGreaterThan(100);
  await expect(dialog).toBeHidden();
  await rail.locator('[data-card=ecommerce_dashboard]').focus();
  await page.keyboard.press('Enter');
  await expect(dialog).toBeVisible();
  expect(await dialog.evaluate(el => el.scrollWidth <= el.clientWidth && el.clientWidth <= innerWidth)).toBe(true);
  expect(errors).toEqual([]);
});

test('missing example source never falls back to a different database', async ({ page }) => {
  const { open, input, dialog, sent, requests } = await setup(page, 'zh', ['Walmart_Sales']);
  await input.fill('原问题');
  await open('olist_ecommerce_report');
  await dialog.locator('.live-apply').click();
  await expect(dialog.locator('#applyHint')).toContainText('Olist_Ecommerce');
  expect(requests).not.toContain('/api/v1/examples/prepare');
  await page.keyboard.press('Escape');
  await expect(input).toHaveValue('原问题');
  expect(sent).toHaveLength(0);
});

test('database profile keeps its own question and routes through the analysis report command', async ({ page }) => {
  const { open, tab, apply, dialog, send } = await setup(page);
  await tab('analysis');
  await open('db_profile_report');
  await expect(dialog.locator('.live-prompt')).toHaveValue(/数据库画像.*表结构/);
  await expect(dialog.locator('.context-binding')).toContainText('/report');
  await apply();
  expect(await send()).toMatchObject({
    suite: 'db-analysis',
    suite_command: '/report',
    database_name: 'Walmart_Sales',
  });
});

test('bundled annual report uses the financial suite with the sample PDF and no extra upload', async ({ page }) => {
  const { open, tab, apply, dialog, input, send, requests } = await setup(page, 'en');
  await tab('finance');
  await open('fin_report');
  await expect(dialog.locator('.context-binding')).toContainText('/annual-report');
  await expect(dialog.locator('input[type=file]')).toHaveCount(0);
  await expect(dialog.locator('.live-prompt')).toHaveValue(/Haixiang.*2019/);
  await apply();
  await expect(input).toHaveValue(/Haixiang.*2019/);
  const info = await send();
  expect(info).toMatchObject({
    suite: 'financial-analysis',
    suite_command: '/读年报',
    harness_engine: 'dbgpt',
    file_path: '/uploads/Haixiang.pdf',
  });
  expect(info.skill_name).toBeUndefined();
  expect(info.file_ids).toBeUndefined();
  expect(requests.filter(url => url === '/api/v1/examples/use')).toHaveLength(1);
  expect(requests).not.toContain('/api/v1/agent/files');
});

test('a replacement example discards PDFs still waiting for upload capabilities', async ({ page }) => {
  const { open, tab, apply, send, dialog, requests } = await setup(page);
  const url = '**/api/v1/agent/files/capabilities';
  let release!: () => void;
  const wait = new Promise<void>(resolve => {
    release = resolve;
  });
  await page.route(url, async route => {
    await wait;
    await route.fallback();
  });
  await tab('finance');
  await open('annual');
  await dialog.locator('input[type=file]').setInputFiles({
    name: 'annual.pdf',
    mimeType: 'application/pdf',
    buffer: Buffer.from('%PDF-1'),
  });
  const pending = page.waitForRequest(url);
  await apply();
  await pending;
  await tab('all');
  await open('ecommerce_dashboard');
  await apply();
  const response = page.waitForResponse(url);
  release();
  await (await response).finished();
  const info = await send();
  expect(info.skill_name).toBe('dashboard-builder');
  expect(info.file_ids).toBeUndefined();
  expect(requests).not.toContain('/api/v1/agent/files');
});

test('PDF comparison validates locally then uploads files through the session rail', async ({ page }) => {
  const { open, tab, apply, send, dialog, requests } = await setup(page, 'en');
  await tab('finance');
  await open('compare');
  const upload = dialog.locator('input[type=file]');
  const reports = ['a.pdf', 'b.pdf'].map(name => ({
    name,
    mimeType: 'application/pdf',
    buffer: Buffer.from('%PDF-1'),
  }));
  await upload.setInputFiles(reports.slice(0, 1));
  await expect(dialog.locator('.live-apply')).toBeDisabled();
  await upload.setInputFiles(reports);
  expect(requests).not.toContain('/api/v1/agent/files');
  await apply();
  const info = await send();
  expect(info).toMatchObject({ suite: 'financial-analysis', suite_command: '/财报对比', harness_engine: 'dbgpt' });
  expect(info.file_ids).toHaveLength(2);
  expect(info.file_path).toBeUndefined();
});
