# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this repo is

A fork of upstream [nginx-proxy/nginx-proxy](https://github.com/nginx-proxy/nginx-proxy) (last merged around docker-gen 0.10.4 / April 2023). The fork publishes its own image `hiqdev/nginx-proxy` (see `.github/workflows/dockerhub.yml`) and carries a few local changes on top of upstream:

- `nginx.tmpl`: global `proxy_buffers 4 32k; proxy_buffer_size 32k;` ("Allow long headers").
- `nginx.tmpl`: `TRUST_X_FORWARDED_FOR` (`none` | `trusted` | `all`) and `TRUSTED_PROXIES` control `X-Forwarded-For`; by default a client-supplied value is discarded (upstream always appends to it).
- Base image pinned to a newer nginx in both `Dockerfile` and `Dockerfile.alpine` — keep the two Dockerfiles in sync when bumping versions.
- CI pinned to `ubuntu-22.04` because the test suite needs Python 3.9.

When merging upstream, re-check that these local changes survived (a past merge dropped lines from `nginx.tmpl`; see commit "Fix wrecked merge").

## Architecture

The image runs two processes under `forego` (`app/Procfile`):

1. `docker-gen -watch` renders `/app/nginx.tmpl` into `/etc/nginx/conf.d/default.conf` from the Docker API (socket at `DOCKER_HOST=unix:///tmp/docker.sock`) and runs `nginx -s reload` on every container event.
2. `nginx` in the foreground (`daemon off;` is appended to `nginx.conf` at build time).

`app/docker-entrypoint.sh` runs first: it checks the Docker socket, generates resolvers from `/etc/resolv.conf` (dropping scoped IPv6 addresses), and sets up dhparam.

Nearly all behavior lives in **`nginx.tmpl`** (a Go `text/template` processed by docker-gen, with its helper functions such as `groupByMulti`, `groupByKeys`, `exists`, `dict`). Structure:
- A `$globals` dict at the top, built from the proxy container's own env vars (`DEFAULT_HOST`, `SSL_POLICY`, `ENABLE_IPV6`, `HTTP_PORT`, `TRUST_DOWNSTREAM_PROXY`, …).
- Named sub-templates: `container_ip`, `container_port`, `ssl_policy`, `location`, `upstream`.
- The main loop `range $vhost, $containers := groupByMulti $globals.containers "Env.VIRTUAL_HOST" ","` emits one upstream + server block per virtual host; per-path routing groups by `VIRTUAL_PATH`.
- Per-container settings come from env vars on the proxied containers (`VIRTUAL_HOST`, `VIRTUAL_PORT`, `VIRTUAL_PATH`, `VIRTUAL_DEST`, `VIRTUAL_PROTO`, `HTTPS_METHOD`, `CERT_NAME`, `SSL_POLICY`, …); files in `/etc/nginx/vhost.d/` (`<host>`, `<host>_location`, `<host>_<sha1(path)>_location`) and `/etc/nginx/certs/` are picked up via `exists`. The README documents each variable.

`docker-compose-separate-containers.yml` shows the alternative setup where docker-gen and nginx run in separate containers using the same template.

## Local deployment (outside this repo)

The image built from this repo is used by a separate, non-git compose project at `~/prj/nginx-proxy` that serves as the local dev reverse proxy for the other platform apps:

- `docker-compose.yml` runs `hiqdev/nginx-proxy` as container `nginx-proxy-${IP}` (bound to `${IP}:80/443`, `IP` from `.env`, normally `127.0.0.2`) plus the `hiqdev/docker-letsencrypt-nginx-proxy-companion` container. Both share the external-facing bridge network `nginx-proxy-network-${IP}`; app compose projects must join that network for their `VIRTUAL_HOST` to be picked up.
- `DEFAULT_HOST=default`; certs come from `./env/ssl` mounted at `/etc/nginx/certs` (`default.crt`/`default.key`, `dhparam.pem`, plus per-host directories managed by the companion). `vhost.d` and the ACME webroot are a shared named volume `ssl`.
- `firewall.conf` there is not mounted by the compose file, so it has no effect unless wired in.

To try a template/Dockerfile change locally: build it as `hiqdev/nginx-proxy` (`docker build -t hiqdev/nginx-proxy .`), then `docker compose up -d` in `~/prj/nginx-proxy` to recreate the proxy container.

## Build and test

Tests are integration tests: pytest drives docker-compose against a locally built image tagged `nginxproxy/nginx-proxy:test`. Docker is required; Python 3.9 is what CI and `test/README.md` specify.

```sh
pip install -r test/requirements/python-requirements.txt

make build-webserver                    # helper "web" image used as backend in tests
make build-nginx-proxy-test-debian      # or: make build-nginx-proxy-test-alpine

cd test && pytest                       # whole suite
cd test && pytest test_nominal.py       # one module
cd test && pytest test_ssl/test_hsts.py -k some_test_name

make test-debian / make test-alpine / make test   # build + run inside a tester container (test/pytest.sh)
```

The image under test must be rebuilt after any change to `nginx.tmpl`, the Dockerfiles, or `app/`.

### Writing tests (see `test/README.md`)

- Each `test_foo.py` is paired with a `test_foo.yml` compose file loaded automatically by the `docker_compose` fixture (`test/conftest.py`); subdirectories (`test_ssl/`, `test_custom/`, …) follow the same convention.
- Inside tests, any hostname containing `nginx-proxy` resolves to the proxy container, and `XXX.container.docker` resolves to container `XXX`.
- The `nginxproxy` fixture is a `requests` wrapper that retries on 404/502 while nginx comes up, trusts `test/certs/ca-root.crt`, and accepts `ipv6=True`.
- New TLS server certs: `test/certs/create_server_certificate.sh`.
- `test/stress_tests/` are manual scenarios, not part of the pytest run.
