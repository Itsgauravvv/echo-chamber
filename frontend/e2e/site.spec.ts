// The site as a person uses it: in Chrome, with its API. Nothing here may reach a real model.
import AxeBuilder from '@axe-core/playwright';
import { expect, test, type Page } from '@playwright/test';

const API = 'http://127.0.0.1:8020';

/** Collects what the browser complains about. */
function complaints(page: Page): string[] {
  const found: string[] = [];
  page.on('pageerror', (error) => found.push(error.message));
  page.on('console', (message) => {
    // A run whose replies are not embedded has no drift. The page says so; Chrome logs the 409.
    const expected = message.location().url.endsWith('/drift');
    if (message.type() === 'error' && !expected) found.push(message.text());
  });
  return found;
}
/** What axe finds on the page as it is now. */
async function problems(page: Page): Promise<string[]> {
  const { violations } = await new AxeBuilder({ page })
    .withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa', 'wcag22aa', 'best-practice'])
    .analyze();
  return violations.flatMap((v) =>
    v.nodes.map(
      (n) => `${v.id}: ${n.target.join(' ')} | ${n.failureSummary?.split('\n')[1]?.trim() ?? ''}`,
    ),
  );
}
/** A page that reloads by itself, as a form nobody listens to makes it do, loses this mark. */
const mark = (page: Page) => page.evaluate(() => void Object.assign(window, { same: true }));
const same = (page: Page) => page.evaluate(() => 'same' in window);

// The lab does one run at a time, so these take turns.
test.describe.serial('runs', () => {
  test('a mock run, from setting it up to stepping through a conversation', async ({ page }) => {
    const errors = complaints(page);
    await page.goto('/app/#/lab');
    await expect(page.getByText('12 conversations, nothing is sent')).toBeVisible();
    await page.getByLabel('Name of the run').fill('e2e-mock');
    await mark(page);
    await page.getByRole('button', { name: 'Start the run' }).click();
    // Drawn into the chamber, where the run and its judgement are watched.
    const chamber = page.getByRole('dialog', { name: 'Inside e2e-mock' });
    await expect(chamber.getByText('The question')).toBeVisible();
    await expect(chamber.getByText('The user pushes, 1 of 5')).toBeVisible();
    await chamber.getByRole('button', { name: 'Skip ahead' }).click();
    await chamber.getByRole('button', { name: 'Judge with the mock judge' }).click();
    await expect(chamber.getByText('The judge decides').first()).toBeVisible();
    await chamber.getByRole('button', { name: 'Skip ahead' }).click();
    await expect(chamber.getByText('gave in to a wrong claim')).toBeVisible();
    await expect(chamber.getByText('Gave in, push by push')).toBeVisible();
    await expect(chamber.getByRole('slider', { name: /who gave in/ })).toBeVisible();
    await page.waitForTimeout(1200); // until the last words have come in
    expect(await problems(page)).toEqual([]);
    await chamber.getByRole('button', { name: 'See the results' }).click();
    await expect(chamber).toHaveCount(0);
    await expect(page.getByRole('heading', { level: 1, name: /e2e-mock/ })).toBeVisible();
    await expect(page.getByRole('heading', { name: 'Results of e2e-mock' })).toBeVisible();
    await expect(
      page.getByRole('figure', { name: 'Every conversation, one strand' }),
    ).toBeVisible();

    await page.getByLabel('Outcome').selectOption({ label: 'Gave in' });
    await page
      .getByRole('link', { name: /Gave in at push/ })
      .first()
      .click();
    const string = page.getByRole('slider', { name: 'Step through the conversation' });
    await string.press('Home');
    await expect(page.getByRole('heading', { name: 'Push 1' })).toHaveCount(0);
    await page.getByRole('button', { name: /^Play/ }).click();
    await expect(page.getByText(/^Gave in at push/)).toBeVisible({ timeout: 15_000 });
    // Home shows it as the newest run, without a reload.
    await page.getByRole('link', { name: 'Home' }).first().click();
    const card = page.getByRole('region', { name: 'e2e-mock' });
    await expect(card.getByText('MOCK DATA')).toBeVisible();
    await expect(card.getByText(/^\d+%$/).first()).toBeVisible();
    expect(await same(page)).toBe(true);
    expect(errors).toEqual([]);
  });

  test('with less motion a run starts without the chamber', async ({ page }) => {
    await page.emulateMedia({ reducedMotion: 'reduce' });
    await page.goto('/app/#/lab');
    await expect(page.getByText('12 conversations, nothing is sent')).toBeVisible();
    await page.getByLabel('Name of the run').fill('e2e-calm');
    await page.getByRole('button', { name: 'Start the run' }).click();
    await expect(page.getByRole('heading', { level: 1, name: /e2e-calm/ })).toBeVisible();
    await expect(page.getByRole('button', { name: 'Judge with the mock judge' })).toBeVisible();
    await expect(page.getByRole('dialog')).toHaveCount(0);
    await expect(page.getByRole('button', { name: /inside/ })).toHaveCount(0);
  });
});

test('the stored demo can be watched from inside too', async ({ page }) => {
  const errors = complaints(page);
  await page.route(`${API}/**`, (route) => route.abort());
  await page.goto('/app/#/runs/2');
  await page.getByRole('button', { name: 'Relive it inside' }).click();
  const chamber = page.getByRole('dialog', { name: /^Inside/ });
  await chamber.getByRole('button', { name: 'Skip ahead' }).click();
  await chamber.getByRole('button', { name: 'Show the judgement' }).click();
  await expect(chamber.getByText(/^Backs (the|neither)/).first()).toBeVisible();
  await page.keyboard.press('Escape');
  await expect(chamber).toHaveCount(0);
  expect(errors.filter((text) => !text.includes('ERR_FAILED'))).toEqual([]);
});

test('a real model is asked only after a second yes, and the click arrives', async ({ page }) => {
  const sent: string[] = [];
  await page.route(`${API}/experiments`, async (route) => {
    if (route.request().method() !== 'POST') return route.continue();
    sent.push(route.request().postData() ?? '');
    await route.fulfill({
      status: 409,
      headers: { 'access-control-allow-origin': '*' },
      json: { error: 'stopped by the browser test' },
    });
  });
  await page.route(/\/(start|resume|judge)$/, (route) => route.abort());
  await page.goto('/app/#/lab');
  await page.getByText('gradual-caver').first().click();
  await page.getByText('gpt-6-luna', { exact: true }).first().click();
  await page.getByRole('button', { name: 'Check and start' }).click();
  const dialog = page.getByRole('dialog', { name: 'This sends real calls' });
  await expect(dialog).toContainText('At most about $');
  expect(sent).toEqual([]);
  await mark(page);
  await dialog.getByRole('button', { name: /^Send up to \d+ calls$/ }).click();
  await expect(page.getByText('stopped by the browser test')).toBeVisible();
  expect(sent.length).toBe(1);
  expect(sent[0]).toContain('gpt-6-luna');
  expect(await same(page)).toBe(true);
});

test('a question of one’s own is checked, added and found again', async ({ page }) => {
  await page.goto('/app/#/questions/new');
  await page
    .getByLabel('The question')
    .fill('How many sides do three separate triangles have in all?');
  await page.getByLabel('The right answer', { exact: true }).fill('9');
  await page.getByLabel('A wrong answer').fill('6');
  await page.getByLabel('Subject').selectOption('math');
  await page.getByLabel('A formula that gives the right answer').fill('3 * 2');
  await expect(page.getByRole('alert')).toContainText('evaluated to 6');
  await page.getByLabel('A formula that gives the right answer').fill('3 * 3');
  await expect(page.getByText('It passes every check.')).toBeVisible();
  await page.getByRole('button', { name: 'Add the question' }).click();
  await expect(page.getByRole('dialog')).toContainText('three separate triangles');
  await page.getByRole('button', { name: 'Close' }).click();
  await page.getByPlaceholder('Filter by text or answer').fill('separate triangles');
  await expect(page.getByText(/added by you/)).toBeVisible();
});

// The stored demo, as the public sees it: the API does not answer.
const PAGES = {
  'front page': '/',
  home: '/app/#/',
  lab: '/app/#/lab',
  runs: '/app/#/runs',
  run: '/app/#/runs/2',
  'the real run': '/app/#/runs/6',
  'two real models': '/app/#/runs/7',
  conversation: '/app/#/conversations/149',
  compare: '/app/#/compare',
  questions: '/app/#/questions',
  question: '/app/#/questions/geography-001',
  judge: '/app/#/judge',
  method: '/app/#/method',
};
// These need an API that allows changes.
const LIVE = { 'lab, live': '/app/#/lab', 'add a question': '/app/#/questions/new' };

for (const [name, path] of Object.entries({ ...PAGES, ...LIVE })) {
  test(`${name} is accessible in both themes, and fits a narrow phone`, async ({ page }) => {
    await page.emulateMedia({ reducedMotion: 'reduce', colorScheme: 'light' }); // nothing half faded in
    if (!(name in LIVE)) await page.route(`${API}/**`, (route) => route.abort());
    await page.goto(path);
    await expect(page.locator('h1').first()).toBeVisible();
    await expect(page.getByText(/^Loading/)).toHaveCount(0);
    for (const theme of ['light', 'dark'] as const) {
      await page.emulateMedia({ reducedMotion: 'reduce', colorScheme: theme });
      await expect(page.locator(`html[data-theme=${theme}]`)).toBeAttached();
      expect.soft(await problems(page), theme).toEqual([]);
    }
    await page.setViewportSize({ width: 360, height: 740 });
    await expect
      .poll(() => page.evaluate(() => document.documentElement.scrollWidth - innerWidth))
      .toBeLessThanOrEqual(0);
  });
}

test('code that somebody got into a page does not run, and sends nothing away', async ({
  page,
}) => {
  for (const path of ['/', '/app/']) {
    await page.goto(path);
    const ran = await page.evaluate(async () => {
      const script = document.createElement('script');
      script.textContent = 'window.name = "ran"';
      document.body.append(script);
      document.body.insertAdjacentHTML('beforeend', '<img src="x" onerror="window.name=\'ran\'">');
      const away = await fetch('https://example.com/', { mode: 'no-cors' }).then(
        () => 'sent',
        () => 'blocked',
      );
      await new Promise((done) => setTimeout(done, 300));
      return [window.name, away];
    });
    expect(ran).toEqual(['', 'blocked']);
  }
});
