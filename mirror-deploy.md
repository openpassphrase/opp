## 1. On dev machine:
```bash
scripts/build_wheel.sh
scp dist/openpassphrase-1.1.0-py3-none-any.whl ec2-host:/tmp/
```

## 2. On the server:
```bash
sudo apt-get update && sudo apt-get install -y python3-venv python3-pip

sudo mkdir -p /opt/opp /var/log/opp
sudo chown -R "$USER": /opt/opp /var/log/opp

python3 -m venv /opt/opp/venv
/opt/opp/venv/bin/pip install /tmp/openpassphrase-1.1.0-py3-none-any.whl
```
The wheel pulls in all dependencies, including gunicorn. The server needs Python 3.9 or newer.

## 3. Database
* Add OAuth API key into `fetch-opp.py`
* Run: `python /opt/opp/fetch-opp.py`
* Run: `crontab -e`
* Add entry: `  0 9   *   *   *     python /opt/opp/fetch-opp.py`

## 4. Config
```bash
tee /opt/opp/.opp/opp.cfg >/dev/null <<EOF
[DEFAULT]
db_connect = sqlite:////opt/opp/opp.db
secret_key = $(openssl rand -hex 32)
exp_delta = 300
log_filename = /var/log/opp/opp.log
EOF
```
- **Secret key:** `openssl rand -hex 32` runs while the file is written, so the key goes straight into the config and never has to be pasted anywhere. It's a new key, so any tokens issued by your old setup stop working and users log in again. Their data is unaffected, because it's encrypted with each user's passphrase.
- **Four slashes:** `sqlite:////opt/...` has four slashes for an absolute path.
- **`opp-db`:** You don't need to run it. The users and schema come with the copied file.
- **Web UI:** There's no `static_folder` here, so only the API works. Add `static_folder = <dir>` if you want the web UI.

## 4. PM2
```bash
cat > /opt/opp/ecosystem.config.js <<'EOF'
module.exports = {
  apps: [{
    name: 'opp',
    cwd: '/opt/opp',
    script: '/opt/opp/venv/bin/gunicorn',
    args: '--workers 2 --bind 127.0.0.1:5000 opp.flask:app',
    interpreter: 'none',
    env: { OPP_TOP_CONFIG: '/opt/opp/.opp/opp.cfg' },
  }],
};
EOF

pm2 start /opt/opp/ecosystem.config.js
pm2 save
pm2 startup          # run the sudo command it prints, so PM2 restarts after a reboot
```

## 5. Check it works
```bash
curl -s localhost:5000/api/v1/health
curl -s -X POST localhost:5000/api/v1/auth \
  -H 'Content-Type: application/json' \
  -d '{"username":"<existing user>","password":"<password>"}'
```
The second call should return an `access_token`, which confirms the copied DB and users work. If it doesn't, check `pm2 logs opp` and `/var/log/opp/opp.log`.

## 6. Make it reachable
Gunicorn only listens on `127.0.0.1:5000`. Put nginx (with a Let's Encrypt certificate) or an ALB in front to terminate TLS, and proxy to port 5000. The API paths are under `/api/v1/...`. In the EC2 security group, open only 443 (and 80 for the redirect), not 5000.

## Upgrades later
```bash
# build the new wheel (bump the version in setup.py first), scp it, then:
/opt/opp/venv/bin/pip install --upgrade /tmp/openpassphrase-<new>.whl
pm2 restart opp
```
