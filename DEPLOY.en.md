# Install Hana on a server (VPS)

*[Tiếng Việt](DEPLOY.md) · **English***

> **Safety:** Hana runs AI assistants with full rights inside the server, so it always asks for a login. Create the admin account right after installing.

## Hostinger

Open **hPanel → VPS → Docker Manager → Compose from URL**, paste the link and press **Deploy**:

```
https://raw.githubusercontent.com/lehuy4852/Hana-cai-dat/main/hana-hostinger.yml
```

## Any other VPS

The machine needs Docker. In an empty folder:

```bash
curl -fsSL https://raw.githubusercontent.com/lehuy4852/Hana-cai-dat/main/hana-hostinger.yml -o docker-compose.yml
docker compose up -d
```

Open `http://<VPS-IP>:7777` and create the admin account.

## The Environment box

Everything is optional.

| Variable | What it does |
|---|---|
| `DOMAIN_NAME` | Your own domain, for example `hana.yourname.com` |
| `HANA_ADMIN_USER` | Admin user name, `admin` by default |
| `HANA_ADMIN_PASSWORD` | Admin password, set up front or to reset a lost one |
| `HANA_AUTO_UPDATE` | `true` lets Hana update itself every day |
| `HANA_NAME`, `HANA_HOST_PORT` | Several copies on one VPS: each needs its own name and port |

## Domain and HTTPS

1. Create an **A record** pointing the domain at the VPS IP.
2. In Hana: **Settings → Domain & SSL**, enter the domain and press **Save & check**.
3. Add `DOMAIN_NAME=hana.yourname.com` to **Environment** and **Deploy** again.
4. Ports 80 and 443 must be open in the VPS firewall.

See also [Branding and domains](docs/en/15-branding-and-domains.md).

## Updating

Press **Update** in Hana. No button? **Deploy** again in Docker Manager, or on another VPS run `docker compose up -d --pull always`. An old stack without Watchtower: `docker compose --profile update up -d`.

To skip the button, set `HANA_AUTO_UPDATE=true`. Hana then restarts itself whenever a new version lands.

Data survives updates. **Never delete** the `hana-data` and `hana-brains` volumes, and **never reinstall the operating system**.

## Lost password

Set `HANA_ADMIN_PASSWORD` to a new password (8 characters or more) in Environment, **Deploy** again, sign in, then remove the line and deploy once more. Details: [Security and accounts](docs/en/14-security-and-accounts.md).
