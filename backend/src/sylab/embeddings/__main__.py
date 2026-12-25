import io
import sys

from sylab.embeddings.cli import main

# Replies may hold any character, and a redirected Windows console cannot encode them all.
if isinstance(sys.stdout, io.TextIOWrapper):
    sys.stdout.reconfigure(errors="replace")
sys.exit(main())
