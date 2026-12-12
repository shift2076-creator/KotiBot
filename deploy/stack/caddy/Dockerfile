# Caddy with the Cloudflare DNS module, so it can get publicly trusted certificates for kotibot.app by DNS-01.
# Change the two Caddy tags together. The module version is pinned; v0.2.4 or later is needed for cfut_/cfat_ tokens.
# The API token is read at run time from the environment. Never put it in this file or in a build argument.
FROM caddy:2.11.9-builder-alpine AS builder
RUN xcaddy build --with github.com/caddy-dns/cloudflare@v0.2.4

FROM caddy:2.11.9-alpine
COPY --from=builder /usr/bin/caddy /usr/bin/caddy
