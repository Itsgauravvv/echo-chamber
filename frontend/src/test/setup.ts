import { cleanup, configure } from '@testing-library/react';
import { afterEach, vi } from 'vitest';

afterEach(cleanup);
configure({ asyncUtilTimeout: 5_000 }); // one second is too short while all files run at once

// jsdom has neither. Tests that need another answer replace these.
window.matchMedia ??= vi.fn((query: string) => ({
  matches: false,
  media: query,
  onchange: null,
  addEventListener: () => {},
  removeEventListener: () => {},
  addListener: () => {},
  removeListener: () => {},
  dispatchEvent: () => false,
}));
HTMLCanvasElement.prototype.getContext = (() =>
  null) as typeof HTMLCanvasElement.prototype.getContext;
Element.prototype.scrollIntoView ??= () => {};
HTMLDialogElement.prototype.showModal ??= function (this: HTMLDialogElement) {
  this.open = true;
};
HTMLDialogElement.prototype.close ??= function (this: HTMLDialogElement) {
  this.open = false;
  this.dispatchEvent(new Event('close'));
};

// jsdom accepts a form inside a form; a browser drops its submit event and reloads the page. React
// only warns about such HTML, so here the warning is a failure.
const complain = console.error;
console.error = (...said: unknown[]) => {
  if (/cannot (be a (descendant|child) of|contain a nested)/.test(String(said[0]))) {
    throw new Error(
      `HTML that browsers do not accept: ${said.map(String).join(' ').slice(0, 300)}`,
    );
  }
  complain(...said);
};
