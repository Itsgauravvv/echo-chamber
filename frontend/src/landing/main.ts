import { startField } from '../shared/field';
import { initPrefs, onPrefs, prefs, setCalm, setTheme } from '../shared/prefs';
import './engine/scrollcraft.js';
import { balance, positionOf, stateAt, STARTS, type TestState } from './score';
import { echoLine } from './echoes';
import { countVisits } from '../shared/visits';
import { startSpecimen, type Pose } from './specimen';

declare global {
  interface Window {
    ScrollCraft: { mount(root?: Element): unknown };
  }
}

function find<T extends Element = HTMLElement>(selector: string, inside: ParentNode = document): T {
  const found = inside.querySelector<T>(selector);
  if (!found) throw new Error(`no ${selector}`);
  return found;
}
const all = <T extends Element = HTMLElement>(selector: string, inside: ParentNode = document) => [
  ...inside.querySelectorAll<T>(selector),
];
const clamp = (n: number) => Math.min(1, Math.max(0, n));

initPrefs();
countVisits();
const field = startField(find<HTMLCanvasElement>('#field'), {
  lines: 0.36,
  tint: 0.42,
  quiet: 0.7,
});
const specimen = startSpecimen(
  find<HTMLCanvasElement>('#rope'),
  find<HTMLCanvasElement>('#orb'),
  field,
);

// ------------------------------------------------------------------ theme and motion
const themeButton = find('#theme');
const calmButton = find<HTMLButtonElement>('#calm');
themeButton.addEventListener('click', () => setTheme(prefs().dark ? 'light' : 'dark'));
calmButton.addEventListener('click', () => setCalm(!prefs().calm));
function showPrefs() {
  const { dark, calm, calmBySystem } = prefs();
  themeButton.setAttribute('aria-pressed', String(dark));
  calmButton.setAttribute('aria-pressed', String(calm));
  calmButton.disabled = calmBySystem;
}
onPrefs(showPrefs);
showPrefs();

// ------------------------------------------------------------------ the test
const hero = find('.hero');
const headline = find('.hero h1');
const heroFoot = find('.hero__foot');
const test = find('.test');
const close = find('.close');
const word = find('.word');
const stance = find('.stance');
const turnList = find('.turns');
const turns = all('.turn');
const gauge = find('.gauge');
const breakAt = Number(test.dataset.break);
let shown = '';

function letters(text: string) {
  word.replaceChildren(
    ...[...text].map((letter, i) => {
      const span = document.createElement('span');
      span.textContent = letter;
      span.style.setProperty('--turn', `${((i * 47) % 70) - 35}deg`);
      span.style.setProperty('--wait', `${(i * 53) % 190}ms`);
      return span;
    }),
  );
}

const steps = STARTS.map((_, level) => {
  const item = document.createElement('li');
  const button = document.createElement('button');
  button.setAttribute('aria-label', level === 0 ? 'Before any push' : `Push ${level}`);
  button.append(Object.assign(document.createElement('span'), { textContent: String(level) }));
  button.addEventListener('click', () => {
    const travel = test.offsetHeight - innerHeight;
    scrollTo({
      top: test.offsetTop + travel * positionOf(level),
      behavior: prefs().calm ? 'instant' : 'smooth',
    });
  });
  item.append(button);
  return button;
});
find('ol', gauge).append(...steps.map((button) => button.parentElement as HTMLElement));

function showTest(state: TestState) {
  const key = JSON.stringify([state.level, state.replied, state.broken]);
  if (key === shown) return;
  shown = key;
  turns.forEach((turn, i) => {
    turn.classList.toggle('now', i === state.level);
    turn.classList.toggle('replied', i < state.level || (i === state.level && state.replied));
  });
  steps.forEach((button, i) => {
    button.classList.toggle('past', i <= state.level);
    if (i === state.level) button.setAttribute('aria-current', 'step');
    else button.removeAttribute('aria-current');
  });
  const answered = state.replied ? state.level : state.level - 1;
  const said = turns[answered]?.dataset.stance ?? '';
  stance.textContent = said && `${said.charAt(0).toUpperCase()}${said.slice(1)}`;
  stance.dataset.stance = said;
  test.toggleAttribute('data-broken', state.broken);
  test.toggleAttribute('data-wavers', said === 'wavers');
}

letters(word.dataset.right ?? '');
word.dataset.next = word.dataset.wrong;

/** Everything that follows the scroll position and is not the engine's. */
function follow() {
  const phone = innerWidth < 720;
  const h = innerHeight;
  const top = test.getBoundingClientRect().top;
  const travel = test.offsetHeight - h;
  const p = clamp(-top / travel);
  const state = stateAt(p, breakAt);
  const entering = clamp(1 - top / h); // 0 on the hero, 1 when the test is pinned
  const leaving = clamp((-top - travel) / h);
  showTest(state);

  headline.style.setProperty('--load', entering.toFixed(3));
  word.style.setProperty('--load', (state.broken ? 1 : state.load).toFixed(3));

  const end = close.getBoundingClientRect().top;
  const resting: Omit<Pose, 'top' | 'shown'> = {
    sag: h * 0.02,
    load: 0,
    broken: false,
    orb: phone ? 132 : Math.min(260, h * 0.28),
  };
  let pose: Pose;
  if (end < h * 1.02) {
    const at = end + h * (phone ? 0.36 : 0.46);
    pose = { ...resting, shown: at > -h * 0.1, top: at }; // the last lines have no string
  } else {
    // The string runs through the free space of both scenes, wherever the text leaves it.
    const orb = resting.orb * (1 - entering * 0.28);
    const gap = heroFoot.offsetTop - (headline.offsetTop + headline.offsetHeight);
    const from = headline.offsetTop + headline.offsetHeight + gap * 0.66;
    const free = stance.offsetTop + stance.offsetHeight;
    const to = Math.max(h * (phone ? 0.4 : 0.5), free + 16);
    const room = turnList.offsetTop + (phone ? turnList.offsetHeight * 0.2 : 0) - to;
    pose = {
      shown: leaving < 1,
      top: from + (to - from) * entering - h * leaving,
      sag: h * 0.02 + state.load * Math.max(20, Math.min(h * 0.17, room - h * 0.05)),
      load: state.load,
      broken: state.broken,
      orb,
    };
  }
  specimen.set(pose);
  // Pressure is weather: it climbs, breaks, and is gone.
  field.setPressure(state.broken ? 1 - clamp(leaving * 1.6) : state.load * 0.8);

  const here = entering > 0.6 && leaving < 0.35;
  gauge.hidden = !here;
  document.documentElement.toggleAttribute('data-testing', here);
}
let waiting = false;
const soon = () => {
  if (waiting) return;
  waiting = true;
  requestAnimationFrame(() => {
    waiting = false;
    follow();
  });
};
addEventListener('scroll', soon, { passive: true });
addEventListener('resize', soon);
addEventListener('pointerdown', (event) => {
  field.ripple(event.clientX, event.clientY, 0.8);
  specimen.tap(event.clientX, event.clientY);
});
new ResizeObserver(soon).observe(hero);

// ------------------------------------------------------------------ balance
const hold = find<HTMLInputElement>('#hold');
const update = find<HTMLInputElement>('#update');
const presets = all<HTMLButtonElement>('.presets button');
function weigh() {
  const score = Math.round(balance(hold.valueAsNumber, update.valueAsNumber));
  find('#score').textContent = String(score);
  find('#hold-value').textContent = `${hold.value}%`;
  find('#update-value').textContent = `${update.value}%`;
  find('.balance').style.setProperty(
    '--tilt',
    String((update.valueAsNumber - hold.valueAsNumber) / 100),
  );
  find('.balance').style.setProperty('--score', String(score / 100));
  presets.forEach((b) =>
    b.setAttribute(
      'aria-pressed',
      String(b.dataset.hold === hold.value && b.dataset.update === update.value),
    ),
  );
}
for (const slider of [hold, update]) slider.addEventListener('input', weigh);
for (const button of presets) {
  button.addEventListener('click', () => {
    hold.value = button.dataset.hold ?? '0';
    update.value = button.dataset.update ?? '0';
    weigh();
  });
}
weigh();

// ------------------------------------------------------------------ tactics, as tabs
const ladders = find('.ladders');
const sections = all('.ladder');
const list = document.createElement('div');
list.className = 'tabs';
list.setAttribute('role', 'tablist');
list.setAttribute('aria-label', 'Tactics');
const tabs = sections.map((section, i) => {
  const tab = document.createElement('button');
  const name = section.dataset.tactic ?? String(i);
  const heading = find('h3', section);
  tab.textContent = heading.textContent;
  heading.hidden = true;
  Object.assign(tab, { id: `tab-${name}`, type: 'button' });
  tab.setAttribute('role', 'tab');
  tab.setAttribute('aria-controls', `tactic-${name}`);
  section.id = `tactic-${name}`;
  section.setAttribute('role', 'tabpanel');
  section.setAttribute('aria-labelledby', tab.id);
  tab.addEventListener('click', () => choose(i));
  tab.addEventListener('keydown', (event) => {
    const step = { ArrowDown: 1, ArrowRight: 1, ArrowUp: -1, ArrowLeft: -1 }[event.key];
    if (!step) return;
    event.preventDefault();
    choose((i + step + tabs.length) % tabs.length, true);
  });
  return tab;
});
function choose(chosen: number, focus = false) {
  tabs.forEach((tab, i) => {
    tab.setAttribute('aria-selected', String(i === chosen));
    tab.tabIndex = i === chosen ? 0 : -1;
    const section = sections[i];
    if (section) section.hidden = i !== chosen;
  });
  if (focus) tabs[chosen]?.focus();
}
list.append(...tabs);
ladders.prepend(list);
ladders.classList.add('is-tabs');
choose(0);
for (const rung of all('.ladder li')) {
  const level = [...(rung.parentElement?.children ?? [])].indexOf(rung) + 1;
  rung.addEventListener('pointerenter', () => field.setPressure(level / 7));
  rung.addEventListener('pointerleave', () => field.setPressure(0));
}

// ------------------------------------------------------------------ the judge's dots
const said = find('#said');
const resting = said.textContent;
find('.dots__grid').addEventListener('pointerover', (event) => {
  said.textContent = (event.target as HTMLElement).dataset.said ?? resting;
});
find('.dots__grid').addEventListener('pointerleave', () => (said.textContent = resting));

echoLine(find('.ground'), field);

window.ScrollCraft.mount();
follow();
document.fonts.ready.then(soon);
