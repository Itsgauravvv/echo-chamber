// The content security policy: what the browser may load, whatever somebody manages to write into a
// page. It is made while building, so that it always fits the script inside the page. Headers add who
// may show the site in a frame, which a page cannot say itself (vercel.json, docker/nginx.conf).
import { createHash } from 'node:crypto';
import type { Plugin } from 'vite';

const CHARSET = '<meta charset="utf-8" />';

/** `lab` is the address of the API that a copy on somebody's own computer looks for. */
export function guarded(html: string, lab: string | undefined): string {
  const own = [...html.matchAll(/<script>([\s\S]*?)<\/script>/g)].map(
    ([, script = '']) => `'sha256-${createHash('sha256').update(script).digest('base64')}'`,
  );
  const policy = [
    "default-src 'none'",
    `script-src ${["'self'", ...own].join(' ')}`,
    "style-src 'self'",
    "img-src 'self' data:",
    "font-src 'self' data:",
    `connect-src ${["'self'", ...(lab ? [lab] : [])].join(' ')}`,
    "base-uri 'none'",
    "form-action 'none'",
  ].join('; ');
  if (!html.includes(CHARSET)) throw new Error('no place for the content security policy');
  return html.replace(
    CHARSET,
    `${CHARSET}\n    <meta http-equiv="Content-Security-Policy" content="${policy};" />`,
  );
}

export function contentPolicy(): Plugin {
  return {
    name: 'content-policy',
    apply: 'build', // while developing, Vite writes scripts of its own into the page
    transformIndexHtml: {
      order: 'post',
      handler: (html) =>
        // The public website never looks for a lab.
        guarded(
          html,
          process.env.VERCEL ? undefined : (process.env.VITE_API ?? 'http://127.0.0.1:8000'),
        ),
    },
  };
}
