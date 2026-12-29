#!/usr/bin/env bash
# Builds i2p-address-book.json from the I2P name registry at $REGISTRY_URL,
# through an I2P router that runs only for the fetch. For a GitHub runner.
set -euo pipefail
# The package must not start its own service: the router runs here
# only, as the package's user, and is gone before anything is signed.
sudo systemctl mask i2pd.service
sudo apt-get update
sudo DEBIAN_FRONTEND=noninteractive apt-get install --yes --no-install-recommends i2pd
sudo install -d -o i2pd -g i2pd -m 0755 /run/i2pd
sudo -u i2pd /usr/bin/i2pd --service \
  --conf=/etc/i2pd/i2pd.conf --tunconf=/dev/null \
  --pidfile=/run/i2pd/i2pd.pid \
  --log=file --logfile=/var/log/i2pd/i2pd.log \
  --notransit --reseed.verify=true \
  --httpproxy.enabled=true --httpproxy.address=127.0.0.1 --httpproxy.port=4444 \
  --addressbook.enabled=false \
  --http.enabled=false --socksproxy.enabled=false --sam.enabled=false \
  < /dev/null &
router=$!

# A new router needs some minutes to join before the registry answers.
SECONDS=0
until curl --proxy http://127.0.0.1:4444 --proto '=http' \
  --fail --silent --show-error --max-filesize 33554432 --max-time 120 \
  --output "$RUNNER_TEMP/hosts.txt" "$REGISTRY_URL"; do
  sleep 15
  if ! pgrep -u i2pd > /dev/null; then
    echo "the I2P router stopped" >&2
    exit 1
  fi
  # Leave room for one whole attempt inside 20 minutes.
  if [ "$SECONDS" -gt 1080 ]; then
    echo "the registry did not answer within 20 minutes" >&2
    exit 1
  fi
done

sudo pkill -TERM -u i2pd || true
for _ in {1..30}; do
  pgrep -u i2pd > /dev/null || break
  sleep 1
done
sudo pkill -KILL -u i2pd || true
wait "$router" || true
if pgrep -u i2pd > /dev/null; then
  echo "the I2P router is still running" >&2
  exit 1
fi

python3 tools/address_book.py "$RUNNER_TEMP/hosts.txt" i2p-address-book.json --min-names 500
python3 tools/check.py i2p-address-book.json
