import { expect, test, type Page } from '@playwright/test';

// Runs against a local backend with a synced semantic space. Only records
// created by these tests are modified or deleted.
const dsId = process.env.SEMANTIC_E2E_SPACE_ID || '3';

test.beforeEach(async ({ page }, testInfo) => {
  await page.addInitScript(
    language => localStorage.setItem('__db_gpt_lng_key', language),
    testInfo.title.includes('Chinese') ? 'zh' : 'en',
  );
});

async function choose(page: Page, label: string, option: string) {
  await page.getByRole('combobox', { name: label }).click();
  await page.locator('.ant-select-dropdown:visible').getByText(option, { exact: true }).click();
}

async function save(page: Page, kind: string, method: string) {
  const response = page.waitForResponse(
    r => r.request().method() === method && r.url().includes(`/semantic/spaces/${dsId}/${kind}`),
  );
  await page.getByRole('dialog').getByRole('button', { name: /Save$/ }).click();
  const result = await response;
  expect(result.status(), await result.text()).toBe(200);
  await expect(page.getByRole('dialog')).not.toBeVisible();
  return result.request().postDataJSON();
}

for (const kind of ['entries', 'metrics', 'examples', 'relations', 'rules']) {
  test(`${kind}: create, edit, reload and delete using the UI`, async ({ page }) => {
    const name = `Maintenance E2E ${kind} ${Date.now()}`;
    const formula =
      kind === 'relations' ? `orders.order_id = v_cash_events.order_id AND 1 = ${Date.now()}` : 'SUM(amount_cents)';
    await page.goto(`/construct/semantic/?ds=${dsId}&tab=${kind}`);
    await page.getByRole('button', { name: /Create$/ }).click();
    const dialog = page.getByRole('dialog');
    await expect(dialog).toBeVisible();
    if (kind === 'entries') {
      await choose(page, 'Table / view', 'orders');
      await dialog.getByRole('textbox', { name: /Name$/ }).fill(name);
      await dialog.getByRole('textbox', { name: 'Description' }).fill('Manual business meaning');
      const aliases = dialog.getByRole('combobox', { name: 'Aliases' });
      await aliases.fill('manual revenue');
      await aliases.press('Enter');
    } else if (kind === 'metrics') {
      await dialog.getByRole('textbox', { name: /Name$/ }).fill(name);
      await dialog.getByRole('textbox', { name: 'Formula' }).fill(formula);
      const dimensions = dialog.getByRole('combobox', { name: 'Dimensions' });
      await dimensions.fill('channel_id');
      await dimensions.press('Enter');
    } else if (kind === 'examples') {
      await dialog.getByRole('textbox', { name: 'Question' }).fill(name);
      await dialog.getByRole('textbox', { name: 'SQL' }).fill('SELECT 1');
    } else if (kind === 'relations') {
      await choose(page, 'Source table', 'orders');
      await choose(page, 'Source field', 'order_id');
      await choose(page, 'Target table', 'v_cash_events');
      await choose(page, 'Target field', 'order_id');
      await dialog.getByRole('button', { name: /Fill equality condition from selected fields$/ }).click();
      await expect(dialog.getByRole('textbox', { name: 'Join condition' })).toHaveValue(
        'orders.order_id = v_cash_events.order_id',
      );
      await dialog.getByRole('textbox', { name: 'Join condition' }).fill(formula);
    } else {
      await dialog.getByRole('textbox', { name: /Name$/ }).fill(name);
      await dialog.getByRole('textbox', { name: 'Type' }).fill('soft_delete');
      await dialog.getByRole('textbox', { name: 'Definition' }).fill('is_deleted = 0');
    }
    await page.screenshot({
      path: test.info().outputPath(`${kind}-editor.png`),
      fullPage: true,
      animations: 'disabled',
    });
    const created = await save(page, kind, 'POST');
    if (kind === 'entries') expect(created.synonyms).toEqual(['manual revenue']);
    if (kind === 'metrics') expect(created.dimensions).toEqual(['channel_id']);
    const search = page.locator('input[placeholder^="Search"]');
    await search.fill(kind === 'relations' ? formula : name);
    let row = page.getByRole('row').filter({ hasText: kind === 'relations' ? formula : name });
    await expect(row).toHaveCount(1);
    await row.getByRole('button', { name: 'Edit', exact: true }).click();
    await expect(dialog).toBeVisible();
    const editLabel =
      kind === 'relations'
        ? 'Join condition'
        : kind === 'metrics'
          ? 'Formula'
          : kind === 'examples'
            ? 'SQL'
            : kind === 'rules'
              ? 'Definition'
              : 'Description';
    const changed =
      kind === 'relations'
        ? `${formula} AND orders.is_deleted = 0`
        : kind === 'metrics'
          ? 'SUM(amount_cents) / 100'
          : kind === 'examples'
            ? 'SELECT 2'
            : kind === 'rules'
              ? 'is_deleted = 0 AND is_test = 0'
              : 'Updated business meaning';
    await dialog.getByRole('textbox', { name: editLabel }).fill(changed);
    const updated = await save(page, kind, 'PATCH');
    if (kind === 'entries') expect(updated.synonyms).toEqual(['manual revenue']);
    if (kind === 'metrics') expect(updated.dimensions).toEqual(['channel_id']);
    await page.reload();
    await search.fill(kind === 'relations' ? formula : name);
    row = page.getByRole('row').filter({ hasText: kind === 'relations' ? formula : name });
    await expect(row).toHaveCount(1);
    if (kind !== 'rules') await expect(row).toContainText(changed);
    else {
      await row.getByRole('button', { name: 'Expand row' }).click();
      await expect(page.getByText(changed, { exact: true })).toBeVisible();
    }
    await page.screenshot({
      path: test.info().outputPath(`${kind}-verified.png`),
      fullPage: true,
      animations: 'disabled',
    });
    await row.getByRole('button', { name: 'Delete', exact: true }).click();
    const removed = page.waitForResponse(
      r => r.request().method() === 'DELETE' && r.url().includes(`/semantic/spaces/${dsId}/${kind}/`),
    );
    await page.getByRole('dialog').getByRole('button', { name: 'Delete', exact: true }).click();
    expect((await removed).status()).toBe(200);
    await expect(row).toHaveCount(0);
  });
}

test('Chinese relationship editor: responsive layout, fixed actions and discard protection', async ({ page }) => {
  await page.goto(`/construct/semantic/?ds=${dsId}&tab=relations`);
  await page.getByRole('button', { name: /新增$/ }).click();
  const dialog = page.getByRole('dialog');
  await expect(dialog.getByRole('heading', { name: '新增 · 关系与血缘' })).toBeVisible();
  await expect(dialog.getByText('来源对象', { exact: true })).toBeVisible();
  await expect(dialog.getByText('目标对象', { exact: true })).toBeVisible();
  const saveButton = dialog.getByRole('button', { name: /保存$/ });
  const generate = dialog.getByRole('button', { name: /按所选字段填入等值关联条件$/ });
  await expect(generate).toBeDisabled();
  await expect(saveButton).toBeInViewport();
  await page.screenshot({ path: test.info().outputPath('relationship-desktop.png'), animations: 'disabled' });
  await page.setViewportSize({ width: 390, height: 844 });
  await expect(saveButton).toBeInViewport();
  await expect(dialog).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390);
  await page.screenshot({ path: test.info().outputPath('relationship-mobile.png'), animations: 'disabled' });
  await page.evaluate(() => document.documentElement.classList.add('dark'));
  const placeholder = page.locator('.ant-modal .ant-select-selection-placeholder').first();
  await expect(placeholder).toHaveCSS('color', 'rgb(153, 165, 182)');
  await page.screenshot({ path: test.info().outputPath('relationship-dark.png'), animations: 'disabled' });
  await dialog.getByRole('textbox', { name: '关联条件' }).fill('orders.order_id = customers.id');
  await dialog.getByRole('button', { name: /取\s*消/ }).click();
  await expect(page.getByText('放弃未保存的修改？', { exact: true })).toBeVisible();
  await page.getByRole('button', { name: '继续编辑', exact: true }).click();
  await expect(dialog.getByRole('textbox', { name: '关联条件' })).toHaveValue('orders.order_id = customers.id');
  await dialog.getByRole('button', { name: /取\s*消/ }).click();
  await page.getByRole('button', { name: '放弃修改', exact: true }).click();
  await expect(dialog).not.toBeVisible();
});

test('Editing a metric preserves structured references and pinned versions', async ({ page, request }) => {
  const endpoint = `http://127.0.0.1:5670/api/v1/semantic/spaces/${dsId}/metrics`;
  const catalog = (await (await request.get(endpoint)).json()).data;
  const published = catalog.find((metric: { publish_version?: number }) => metric.publish_version);
  expect(published).toBeTruthy();
  const reference = { metric_id: published.id, metric_name: published.metric_name, version: published.publish_version };
  const name = `Maintenance E2E reference ${Date.now()}`;
  const seeded = await request.post(endpoint, {
    data: {
      metric_name: name,
      formula: 'SUM(amount_cents)',
      base_metrics: [reference, 'paid_sales'],
    },
  });
  expect(seeded.status()).toBe(200);
  const id = (await seeded.json()).data.id;
  try {
    await page.goto(`/construct/semantic/?ds=${dsId}&tab=metrics`);
    await page.locator('input[placeholder^="Search"]').fill(name);
    await page.getByRole('row').filter({ hasText: name }).getByRole('button', { name: 'Edit', exact: true }).click();
    const dialog = page.getByRole('dialog');
    await expect(
      dialog.getByText(`${published.metric_name} · v${published.publish_version}`, { exact: true }),
    ).toBeVisible();
    await dialog.getByRole('textbox', { name: 'Description' }).fill('Updated description');
    const updated = await save(page, 'metrics', 'PATCH');
    expect(updated.base_metrics).toEqual([reference, 'paid_sales']);
  } finally {
    await request.delete(`${endpoint}/${id}`);
  }
});
