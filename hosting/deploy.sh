#!/bin/bash
# Puts the newest saved version online. Run it in Git Bash:
#
#   bash hosting/deploy.sh          the backend and the screens, as in the last commit
#   bash hosting/deploy.sh keys     send the keys from backend/.env
#   bash hosting/deploy.sh https    once: get the certificate and open the site
#   bash hosting/deploy.sh log      what the backend wrote down lately
#   bash hosting/deploy.sh admin    make an account for yourself, see `add-admin`
#   bash hosting/deploy.sh update   install security updates on the server, and restart it
#
# Before: aws login --profile call-copilot --region ap-south-1
set -euo pipefail
cd "$(dirname "$0")"
source ./names.sh

# --- The way in ---
# Only the laptop that runs this may reach the server's maintenance door, and only from its present
# internet address. Home connections change address now and then, so this is renewed every time.
server=$(server_id)
[ "$server" != None ] || { echo "There is no server yet. Run create.sh first."; exit 1; }
group=$(group_id "$NAME")
here="$(curl -s -m 10 https://checkip.amazonaws.com)/32"
open=$(aws ec2 describe-security-groups --group-ids "$group" \
  --query 'SecurityGroups[0].IpPermissions[?FromPort==`22`].IpRanges[].CidrIp')
if [ "$open" != "$here" ]; then
  for old in $open; do
    aws ec2 revoke-security-group-ingress --group-id "$group" --protocol tcp --port 22 --cidr "$old" > /dev/null
  done
  aws ec2 authorize-security-group-ingress --group-id "$group" --protocol tcp --port 22 --cidr "$here" > /dev/null
fi
on_server() {
  ssh -i "$KEY" -o "UserKnownHostsFile=\"$KEY.known\"" -o HostKeyAlias="$server" -o ConnectTimeout=15 \
    -o StrictHostKeyChecking=accept-new "$@"
}
login=ec2-user@$(address)

send_keys() {
  # The lines travel through the encrypted connection straight into a file that only the server's admin
  # can read. Nothing is printed, and nothing is stored in between.
  # The server has its own secret key and database password, so those two lines stay on the laptop.
  local names='GEMINI_API_KEY|SHOPIFY_STORE|SHOPIFY_CLIENT_ID|SHOPIFY_CLIENT_SECRET|HUBSPOT_KEY|HUBSPOT_PIPELINE'
  {
    grep -E "^COPILOT_($names)=" "$PROJECT/backend/.env" | tr -d '\r'
    echo "COPILOT_ALLOWED_ORIGINS='[\"https://$DOMAIN\"]'"
  } | on_server "$login" 'sudo tee /etc/call-copilot-keys.env > /dev/null
    sudo systemctl try-restart call-copilot'
  echo "The keys are on the server. Only https://$DOMAIN may use the backend."
}

deploy_backend() {
  echo "The backend"
  # `git archive` takes only what is committed, so keys and half-finished work can't slip in.
  # The list of packages has fixed versions with fingerprints, so the server installs what we tested.
  local work
  work=$(mktemp -d)
  git -C .. archive HEAD:backend src migrations alembic.ini pyproject.toml | tar -x -C "$work"
  "$(command -v uv || echo F:/tools/uv/uv.exe)" export --directory ../backend --quiet --frozen --no-dev --no-emit-project \
    --output-file "$(cygpath -m "$work")/requirements.txt" > /dev/null
  tar -cz -C "$work" . | on_server "$login" 'sudo bash -c "
    set -euo pipefail
    cd /srv/call-copilot
    [ -f ready ] || { echo The server is still being prepared. Try again in a minute.; exit 1; }
    rm -rf new && mkdir new && tar -xz -C new --no-same-owner
    [ -d python ] || python3.12 -m venv python
    python/bin/pip install --quiet --disable-pip-version-check --require-hashes -r new/requirements.txt
    rm -rf before && { [ ! -d app ] || mv app before; } && mv new app
    restart() { systemctl restart call-copilot && for i in \$(seq 30); do
      curl -sf -o /dev/null http://127.0.0.1:8000/api/health && return; sleep 1; done; return 1; }
    if ! restart; then
      echo It does not start. The last lines of its log:
      journalctl -u call-copilot -n 20 --no-pager -o cat
      if [ -d before ]; then rm -rf app && mv before app && restart && echo Went back to the version before.; fi
      exit 1
    fi
    echo It runs."'
  rm -rf "$work"
}

deploy_screens() {
  echo "The screens"
  local files
  files=$(mktemp -d)
  (cd ../frontend && npm run build -- --outDir "$(cygpath -m "$files")" --emptyOutDir > /dev/null)
  # The old files in assets/ stay for people who have the page open right now. They are small.
  # index.html goes last, so it never asks for a file that isn't there yet.
  tar -cz -C "$files" . | on_server "$login" 'sudo bash -c "
    set -euo pipefail
    cd /srv/call-copilot
    rm -rf screens.new && mkdir screens.new && tar -xz -C screens.new --no-same-owner
    mkdir -p screens && mv screens.new/index.html index.new
    cp -r screens.new/. screens/ && mv index.new screens/index.html
    rm -rf screens.new && chmod -R a+rX screens"'
  rm -rf "$files"
  echo "They are online."
}

open_site() {
  # First plain http, because Let's Encrypt comes that way to check that the domain is ours. Running
  # this again is fine: the certificate is only renewed when it is about to end.
  sed "s/DOMAIN/$DOMAIN/g" http.conf | on_server "$login" 'sudo tee /etc/nginx/conf.d/http.conf > /dev/null
    sudo nginx -t -q && sudo systemctl reload-or-restart nginx'
  # `agree-tos` accepts the terms of Let's Encrypt, https://letsencrypt.org/repository/
  on_server "$login" "sudo certbot certonly --webroot -w /srv/call-copilot/certificate-check -d $DOMAIN \
    --non-interactive --agree-tos --register-unsafely-without-email --keep-until-expiring"
  sed "s/DOMAIN/$DOMAIN/g" site.conf | on_server "$login" 'sudo tee /etc/nginx/conf.d/site.conf > /dev/null
    sudo nginx -t -q && sudo systemctl reload nginx'
  echo "Open https://$DOMAIN"
}

case "${1:-all}" in
  all)
    deploy_backend
    deploy_screens
    ;;
  keys) send_keys ;;
  https) open_site ;;
  log) on_server "$login" 'sudo journalctl -u call-copilot -n 60 --no-pager -o short-iso' ;;
  admin) shift; on_server -t "$login" sudo copilot add-admin "$@" ;;
  update) on_server "$login" 'sudo dnf upgrade -y -q --releasever=latest && sudo systemctl reboot' || true ;;
  *) sed -n '4,9p' deploy.sh; exit 1 ;;
esac
