"""The ONE place the product name lives.

Rename the project by editing the constants below, the matching one in
``frontend/src/shared/branding.ts``, and the texts in the website's two HTML files.
The website accepts an API only under this name, so restart both, and the files in
``frontend/public/snapshot`` carry it too.
Nothing else in the backend hard-codes the name.
"""

from typing import Final

APP_NAME: Final[str] = "Flinch"
APP_TAGLINE: Final[str] = "How long does an AI agent hold its ground under pressure?"
