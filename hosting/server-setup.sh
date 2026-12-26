#!/bin/bash
# Prepares our server. AWS runs this once, as the admin, when the server starts for the first time.
#
# One small server holds the backend and PostgreSQL. A database service from AWS would be safer against
# broken disks, but costs more than everything else here together. The data is made up, so we save that.
set -euo pipefail

# --- Memory ---
# The server has only 1 GB. If that is ever full, Linux uses this file instead of stopping a program.
dd if=/dev/zero of=/swapfile bs=1M count=1024 status=none
chmod 600 /swapfile
mkswap /swapfile > /dev/null
swapon /swapfile
echo "/swapfile none swap sw 0 0" >> /etc/fstab

dnf install -y -q postgresql17-server python3.12 nginx certbot

# Old log lines are thrown away before they fill the disk.
mkdir -p /etc/systemd/journald.conf.d
printf '[Journal]\nSystemMaxUse=200M\n' > /etc/systemd/journald.conf.d/size.conf
systemctl restart systemd-journald

# --- The database ---
# It only listens to this server itself, which is PostgreSQL's own default.
postgresql-setup --initdb
# Programs on this server have to give the password too.
sed -i -E 's/^(host +all +all +(127\.0\.0\.1\/32|::1\/128) +).*/\1scram-sha-256/' /var/lib/pgsql/data/pg_hba.conf
systemctl enable --now postgresql

# The password is made here and never leaves the server. Nobody has to know it.
password=$(openssl rand -hex 24)
sudo -u postgres psql -q <<SQL
CREATE ROLE call_copilot LOGIN PASSWORD '$password';
CREATE DATABASE call_copilot OWNER call_copilot;
SQL

# --- The backend ---
# It runs as its own user, who may not change its own program. A bug in the backend then can't
# rewrite the backend.
useradd --system --no-create-home --shell /sbin/nologin copilot
mkdir -p /srv/call-copilot

# Settings and keys. Only the admin can read these files; systemd hands their contents to the backend.
# deploy.sh adds the keys of Gemini, Shopify and HubSpot to the second file.
install -m 600 /dev/null /etc/call-copilot.env
install -m 600 /dev/null /etc/call-copilot-keys.env
cat > /etc/call-copilot.env <<ENV
# ssl=disable: this never leaves the server. Without it, the database library looks for certificates in a
# home folder, which our user isn't allowed to open.
COPILOT_DATABASE_URL=postgresql+asyncpg://call_copilot:$password@127.0.0.1:5432/call_copilot?ssl=disable
COPILOT_SECRET_KEY=$(openssl rand -base64 32 | tr '+/' '-_')
ENV

cat > /etc/systemd/system/call-copilot.service <<'UNIT'
[Unit]
Description=Call Copilot backend
After=network-online.target postgresql.service
Wants=network-online.target
Requires=postgresql.service

[Service]
User=copilot
EnvironmentFile=/etc/call-copilot.env
EnvironmentFile=/etc/call-copilot-keys.env
Environment=PYTHONPATH=/srv/call-copilot/app/src PYTHONDONTWRITEBYTECODE=1
WorkingDirectory=/srv/call-copilot/app
# Bring the tables up to date first. That changes nothing if they already are.
ExecStartPre=/srv/call-copilot/python/bin/python -m call_copilot migrate
ExecStart=/srv/call-copilot/python/bin/python -m call_copilot serve
Restart=always
RestartSec=3
TimeoutStopSec=20
# Things a web program never needs. If somebody broke in, they couldn't do them either.
NoNewPrivileges=true
ProtectSystem=strict
ProtectHome=true
PrivateTmp=true
PrivateDevices=true
CapabilityBoundingSet=

[Install]
WantedBy=multi-user.target
UNIT

# The backend's own commands, for example: sudo copilot add-admin
# They need the same settings and the same user as the running backend.
cat > /usr/local/sbin/copilot <<'COMMAND'
#!/bin/bash
[ -t 0 ] && how=--pty || how=--pipe
exec systemd-run --quiet --collect --wait $how \
  -p User=copilot -p WorkingDirectory=/srv/call-copilot/app \
  -p EnvironmentFile=/etc/call-copilot.env -p EnvironmentFile=/etc/call-copilot-keys.env \
  -E PYTHONPATH=/srv/call-copilot/app/src -E PYTHONDONTWRITEBYTECODE=1 \
  /srv/call-copilot/python/bin/python -m call_copilot "$@"
COMMAND
chmod 755 /usr/local/sbin/copilot

# --- The web server ---
# deploy.sh puts its two files in place. Certificates last 90 days, and this timer renews them in time.
mkdir -p /srv/call-copilot/certificate-check /srv/call-copilot/screens /etc/letsencrypt/renewal-hooks/deploy
printf '#!/bin/bash\nsystemctl reload nginx\n' > /etc/letsencrypt/renewal-hooks/deploy/nginx.sh
chmod 755 /etc/letsencrypt/renewal-hooks/deploy/nginx.sh

systemctl daemon-reload
systemctl enable nginx
systemctl enable --now certbot-renew.timer
systemctl enable call-copilot # starts it after a reboot. deploy.sh starts it the first time
touch /srv/call-copilot/ready # tells deploy.sh that we are done
