# Symbiont Console

The server-side management web app: FastAPI under the `symbiont-console` user, bound to the
LAN address only, HTTPS with a self-signed certificate made at install (Plan Section 7). The
function list for v0.1 is fixed in Plan Section 4.2. Skeleton in S8, complete in S9.

| Path | Contents |
|------|----------|
| `api/` | FastAPI app, authentication, routes, the sudo allowlist runner |
| `ui/` | static single-page app served by the same process |
| `systemd/` | service unit for `symbiont-console` |
| `sudoers.d/` | `/etc/sudoers.d/symbiont-console`: the fixed verbs the Console may run |
