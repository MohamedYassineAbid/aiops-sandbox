#!/usr/bin/env bash
# Base provisioning for linux-inventory-01: admin user, PostgreSQL (inventory-db), firewall.
# Idempotent: safe to re-run with `vagrant provision linux-inventory-01`.
set -euo pipefail
: "${LAB_DB_PASSWORD:?LAB_DB_PASSWORD is empty - set it in vagrant/lab.env}"
MON_IP=${LAB_MONITORING_IP:-192.168.56.1}
VM_IP=${LAB_LINUX_IP:-192.168.56.20}
export DEBIAN_FRONTEND=noninteractive

echo "==> labadmin user"
id labadmin >/dev/null 2>&1 || useradd -m -s /bin/bash -G sudo labadmin
echo "labadmin ALL=(ALL) NOPASSWD:ALL" > /etc/sudoers.d/labadmin
chmod 0440 /etc/sudoers.d/labadmin
install -d -m 0700 -o labadmin -g labadmin /home/labadmin/.ssh
if [ -s /tmp/lab_admin.pub ]; then
  install -m 0600 -o labadmin -g labadmin /tmp/lab_admin.pub /home/labadmin/.ssh/authorized_keys
fi

echo "==> packages"
apt-get update -q
apt-get install -y -q postgresql ufw curl acl python3 >/dev/null

echo "==> PostgreSQL listens on ${VM_IP}, accepts only ${MON_IP}"
PGV=$(ls /etc/postgresql | sort -V | tail -1)
CONF=/etc/postgresql/${PGV}/main
sed -i -E "s/^#?listen_addresses\s*=.*/listen_addresses = 'localhost,${VM_IP}'/" "${CONF}/postgresql.conf"
grep -q "# aiops-lab" "${CONF}/pg_hba.conf" || \
  echo "host inventory inventory ${MON_IP}/32 scram-sha-256 # aiops-lab" >> "${CONF}/pg_hba.conf"
systemctl enable --now postgresql >/dev/null
systemctl restart postgresql

echo "==> inventory database"
sudo -u postgres psql -q -v ON_ERROR_STOP=1 -v pw="${LAB_DB_PASSWORD}" <<'SQL'
SELECT 'CREATE ROLE inventory LOGIN' WHERE NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'inventory')\gexec
ALTER ROLE inventory WITH LOGIN PASSWORD :'pw';
SELECT 'CREATE DATABASE inventory OWNER inventory' WHERE NOT EXISTS (SELECT FROM pg_database WHERE datname = 'inventory')\gexec
\c inventory
CREATE TABLE IF NOT EXISTS stock (sku text PRIMARY KEY, qty int NOT NULL);
INSERT INTO stock VALUES ('SKU-1', 1000) ON CONFLICT DO NOTHING;
GRANT SELECT, UPDATE ON stock TO inventory;
SQL

echo "==> firewall (exporter/Alloy ports are opened later by Ansible)"
ufw allow OpenSSH >/dev/null
ufw allow from "${MON_IP}" to any port 5432 proto tcp >/dev/null
ufw --force enable >/dev/null
ufw status numbered

echo "==> done: PostgreSQL ${PGV} on ${VM_IP}:5432 (unit postgresql@${PGV}-main)"
