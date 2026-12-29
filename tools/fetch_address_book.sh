#!/usr/bin/env bash
# Builds i2p-address-book.json from the I2P name registry at $REGISTRY_URL,
# through an I2P router that runs only for the fetch. For a GitHub runner.
set -euo pipefail
I2PD_VERSION=3.0.0
I2PD_DEB=i2pd_3.0.0-1noble1_amd64.deb
I2PD_SHA256=b6e19c57c08c8ad4bb99b9e7e75066c789b58c66253302c8ad85d407d1c30fe9
# A failed fetch shows the end of the router's own log.
trap 'status=$?; if [ "$status" -ne 0 ]; then sudo tail -n 200 /var/log/i2pd/i2pd.log || true; fi' EXIT
# The package must not start its own service: the router runs here
# only, as the package's user, and is gone before anything is signed.
sudo systemctl mask i2pd.service
# The router is the i2pd project's own release, pinned by its hash.
curl --fail --silent --show-error --location --proto '=https' --tlsv1.2 \
  --output "$RUNNER_TEMP/$I2PD_DEB" \
  "https://github.com/PurpleI2P/i2pd/releases/download/${I2PD_VERSION}/${I2PD_DEB}"
echo "${I2PD_SHA256}  $RUNNER_TEMP/$I2PD_DEB" | sha256sum --check --strict
sudo apt-get update
sudo DEBIAN_FRONTEND=noninteractive apt-get install --yes --no-install-recommends "$RUNNER_TEMP/$I2PD_DEB"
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

# A new router needs some minutes to join before the registry answers, and a
# stream can end early with nothing to show it. A download counts when it
# holds enough names and the one before it was the same, byte for byte.
fetch() {
  curl --proxy http://127.0.0.1:4444 --proto '=http' \
    --fail --silent --show-error --max-filesize 33554432 --max-time 120 \
    --output "$RUNNER_TEMP/hosts.txt" "$REGISTRY_URL" &&
    python3 tools/address_book.py "$RUNNER_TEMP/hosts.txt" i2p-address-book.json --min-names 500
}
SECONDS=0
last=
while true; do
  if fetch; then
    this="$(sha256sum < "$RUNNER_TEMP/hosts.txt")"
    if [ "$this" = "$last" ]; then
      break
    fi
    last="$this"
  else
    last=
    sleep 15
  fi
  if ! pgrep -u i2pd > /dev/null; then
    echo "the I2P router stopped" >&2
    exit 1
  fi
  # Leave room for one whole attempt inside 20 minutes.
  if [ "$SECONDS" -gt 1080 ]; then
    echo "the registry did not answer in full within 20 minutes" >&2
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

python3 tools/check.py i2p-address-book.json
