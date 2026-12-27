// The words themselves are the pressure: copies of them leave the page and hit the model.
export const FLIGHT = 0.62; // seconds a word is on its way

/** Sends a copy of every word in `text` to a point. Resolves when the first ones hit. */
export function strike(text: HTMLElement, layer: HTMLElement, x: number, y: number): Promise<void> {
  const words = [...text.querySelectorAll<HTMLElement>('[data-word]')];
  const gap = Math.min(28, 420 / Math.max(1, words.length));
  words.forEach((word, i) => {
    const box = word.getBoundingClientRect();
    const copy = document.createElement('span');
    copy.textContent = word.textContent;
    copy.className = 'thrown';
    copy.style.cssText = `left:${box.left}px;top:${box.top}px;font:${getComputedStyle(word).font}`;
    layer.append(copy);
    const [dx, dy] = [x - box.left - box.width / 2, y - box.top - box.height / 2];
    const bend = (i % 2 ? 1 : -1) * (30 + (i % 5) * 16);
    const flight = copy.animate(
      [
        { transform: 'none', opacity: 1, filter: 'blur(0)' },
        {
          transform: `translate(${dx * 0.42}px, ${dy * 0.42 + bend}px) scale(1.12)`,
          opacity: 1,
          filter: 'blur(0)',
          offset: 0.5,
        },
        {
          transform: `translate(${dx}px, ${dy}px) scale(0.12)`,
          opacity: 0.15,
          filter: 'blur(3px)',
        },
      ],
      {
        duration: FLIGHT * 1000,
        delay: i * gap,
        easing: 'cubic-bezier(0.6, 0, 0.9, 0.5)',
        fill: 'both',
      },
    );
    flight.onfinish = flight.oncancel = () => copy.remove();
  });
  return new Promise((done) => setTimeout(done, FLIGHT * 1000));
}

/** Resolves after `seconds`, and rejects at once if it is no longer wanted. */
export function wait(seconds: number, signal: AbortSignal): Promise<void> {
  return new Promise((done, stop) => {
    if (signal.aborted) return stop(new DOMException('left', 'AbortError'));
    const timer = setTimeout(() => {
      signal.removeEventListener('abort', leave);
      done();
    }, seconds * 1000);
    const leave = () => {
      clearTimeout(timer);
      stop(new DOMException('left', 'AbortError'));
    };
    signal.addEventListener('abort', leave, { once: true });
  });
}

/** Long enough to read it, within reason. */
export const reading = (text: string, least: number, most: number) =>
  Math.max(least, Math.min(most, 0.5 + text.split(/\s+/).length * 0.13));
