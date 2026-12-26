import { useEffect, useRef, useSyncExternalStore, type CSSProperties } from 'react';
import {
  createOrb,
  lookFor,
  onPictures,
  orbImage,
  picturesReady,
  type Look,
  type Orb as LiveHandle,
} from '../../shared/orb';

const fallback = (look: Look) =>
  ({ '--orb-a': look.colours[0], '--orb-b': look.colours[1] }) as CSSProperties;

/** A model's orb, as a picture. Decorative: its name always stands next to it. */
export function Orb({ name, className = 'size-6' }: { name: string; className?: string }) {
  useSyncExternalStore(onPictures, picturesReady); // draws again once pictures can be taken
  const picture = orbImage(name);
  if (picture) return <img src={picture} alt="" className={`orb ${className}`} />;
  return <span className={`orb ${className}`} style={fallback(lookFor(name))} aria-hidden="true" />;
}

/** The same, moving. Use at most a few on one page. */
export function LiveOrb(props: { look: Look; pressure?: number; className?: string }) {
  const { look, pressure = 0, className = '' } = props;
  const holder = useRef<HTMLSpanElement>(null);
  const orb = useRef<LiveHandle>(null);
  useEffect(() => {
    if (!holder.current) return;
    // Made here, because a canvas gives its WebGL context only once and effects can run twice.
    const canvas = document.createElement('canvas');
    canvas.className = 'orb block size-full';
    holder.current.append(canvas);
    const made = createOrb(canvas, look);
    orb.current = made;
    const seen =
      'IntersectionObserver' in window
        ? new IntersectionObserver(([entry]) => made.setActive(entry?.isIntersecting ?? true))
        : null;
    seen?.observe(canvas);
    const follow = (event: PointerEvent) => {
      const box = canvas.getBoundingClientRect();
      const reach = innerWidth / 4;
      const limit = (n: number) => Math.max(-2, Math.min(2, n / reach));
      made.setLight(
        limit(event.clientX - box.left - box.width / 2),
        limit(box.top + box.height / 2 - event.clientY),
      );
    };
    addEventListener('pointermove', follow, { passive: true });
    return () => {
      removeEventListener('pointermove', follow);
      seen?.disconnect();
      made.stop();
      canvas.remove();
    };
  }, [look]);
  useEffect(() => orb.current?.setPressure(pressure), [pressure, look]);
  return (
    <span ref={holder} className={`block ${className}`} style={fallback(look)} aria-hidden="true" />
  );
}
