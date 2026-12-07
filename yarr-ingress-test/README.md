# Home Assistant Add-on: yarr ingress test

[yarr](https://github.com/nkanaev/yarr) (yet another rss reader) is a web-based feed aggregator.

![Supports amd64 Architecture][amd64-shield] ![Supports aarch64 Architecture][aarch64-shield]

## About

This temporary add-on tests Home Assistant ingress using the existing yarr add-on image. It is separate from the original add-on and uses its own database and configuration.

## Installation

1. Navigate in your Home Assistant frontend to Settings -> Add-ons -> Add-on Store.
2. Find the "yarr ingress test" add-on and click it.
3. Click on the "INSTALL" button.

## How to use

Start the add-on and open the web UI. By default the SQLite database is stored in the add-on's `/data` directory.

Ingress requires `ssl` to be `false` and `base_path` to be unset. Direct access is available on host port 7071 by default, which can be changed or disabled in the Network settings.

Yarr's web-app manifest and some redirects use root-relative URLs, so installed-app links, icons, and redirects such as `/fever` may not work through ingress. Direct access does not use Home Assistant authentication. Without Yarr authentication, anyone who can reach the service can access it; disabling the host port alone does not prevent access from other networks that can reach the container.

Removing this test add-on also removes its separate data; back up anything you want to keep first.

## Configuration

| Option | Env var | Description |
| ------ | ------- | ----------- |
| `username` / `password` | `YARR_AUTH` | Enables basic authentication. Both must be set. |
| `base_path` | `YARR_BASE` | Path prefix for the service URL, e.g. `/news`. |
| `database` | `YARR_DB` | SQLite database path (default `/data/yarr.db`) or a PostgreSQL URL, e.g. `postgres://user:pass@host:5432/dbname?sslmode=disable`. |
| `client_timeout` | `YARR_CLIENT_TIMEOUT` | Timeout for feed and site fetches, e.g. `30s` or `2m`. |
| `ssl` | | Serve over HTTPS using the files below. |
| `certfile` / `keyfile` | `YARR_CERTFILE` / `YARR_KEYFILE` | Certificate and key file names within `/ssl`. |

## Support

While there is no warranty or support, you are welcome to raise an [Issue](https://github.com/evilmarty/hassio-addons/issues).

[aarch64-shield]: https://img.shields.io/badge/aarch64-yes-green.svg
[amd64-shield]: https://img.shields.io/badge/amd64-yes-green.svg
