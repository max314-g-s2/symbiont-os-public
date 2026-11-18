"""symbiont_console: the Symbiont Console API (placeholder, S8 skeleton, S9 complete).

FastAPI app with username and password login (argon2 hash, session cookie, rate limit),
the routes for Plan Section 4.2 and a runner that executes privileged actions only through
``sudo -n /usr/local/lib/symbiont/<verb>`` for the verbs listed in the sudoers allowlist.
Dangerous actions require an explicit confirmation flag in the API (CLAUDE.md).
"""
