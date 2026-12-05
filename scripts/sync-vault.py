#!/usr/bin/env python3
"""Copy the VM passwords from vagrant/lab.env into Ansible's vault.yml.

vagrant/lab.env is the single source of truth for the passwords the VMs are provisioned
with. Ansible needs the same values to log in, so this keeps these keys in step:

    LAB_WIN_ADMIN_PASSWORD  -> vault_windows_admin_password
    LAB_ORDERSYNC_PASSWORD  -> vault_ordersync_password
    LAB_DB_PASSWORD         -> vault_db_password

Other keys in vault.yml (Neo4j, webhook secret, LLM key) and comments are left alone.
Creates vault.yml from vault.yml.example if missing. Works on an ansible-vault encrypted
file too (needs ANSIBLE_VAULT_PASSWORD_FILE or ansible.cfg's vault password file) and
re-encrypts it afterwards. Writes nothing when everything already matches.
"""
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LAB_ENV = ROOT / "vagrant" / "lab.env"
VAULT = ROOT / "ansible" / "inventories" / "lab" / "group_vars" / "all" / "vault.yml"
EXAMPLE = VAULT.with_name("vault.yml.example")
MAPPING = {
    "LAB_WIN_ADMIN_PASSWORD": "vault_windows_admin_password",
    "LAB_ORDERSYNC_PASSWORD": "vault_ordersync_password",
    "LAB_DB_PASSWORD": "vault_db_password",
}


def read_lab_env():
    if not LAB_ENV.exists():
        sys.exit(f"sync-vault: {LAB_ENV.relative_to(ROOT)} not found (copy lab.env.example and fill it in)")
    env = {}
    for line in LAB_ENV.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        v = v.strip()
        if len(v) >= 2 and v[0] == v[-1] and v[0] in "\"'":
            v = v[1:-1]
        env[k.strip()] = v
    return env


def yaml_quote(value):
    return '"' + value.replace("\\", "\\\\").replace('"', '\\"') + '"'


def run_vault(args, cwd):
    r = subprocess.run(["ansible-vault", *args], cwd=cwd, capture_output=True, text=True)
    if r.returncode != 0:
        sys.exit("sync-vault: ansible-vault failed (is ANSIBLE_VAULT_PASSWORD_FILE set?)\n" + r.stderr)
    return r.stdout


def main():
    env = read_lab_env()
    missing = [k for k in MAPPING if not env.get(k)]
    if missing:
        sys.exit(f"sync-vault: empty in vagrant/lab.env: {', '.join(missing)}")

    ansible_dir = ROOT / "ansible"
    if VAULT.exists():
        raw = VAULT.read_text()
        encrypted = raw.startswith("$ANSIBLE_VAULT")
        text = run_vault(["view", str(VAULT)], ansible_dir) if encrypted else raw
    else:
        encrypted = False
        text = EXAMPLE.read_text()

    changed = []
    for env_key, vault_key in MAPPING.items():
        line = f"{vault_key}: {yaml_quote(env[env_key])}"
        pattern = re.compile(rf"^{vault_key}:[^\n]*$", re.M)
        m = pattern.search(text)
        if m:
            current = m.group(0)
            # keep a trailing "  # comment" (searched after the quoted value, which may contain #)
            value_end = re.match(rf'{vault_key}:\s*("(?:[^"\\]|\\.)*"|[^#]*)', current).end()
            comment = re.match(r'\s*(#.*)?$', current[value_end:])
            tail = current[value_end:] if comment and comment.group(1) else ""
            new = line + tail
            if new != current:
                text = text[:m.start()] + new + text[m.end():]
                changed.append(vault_key)
        else:
            text = text.rstrip("\n") + "\n" + line + "\n"
            changed.append(vault_key)

    if not changed and VAULT.exists():
        print("sync-vault: vault.yml already matches vagrant/lab.env")
        return

    if encrypted:
        with tempfile.NamedTemporaryFile("w", dir=VAULT.parent, delete=False, suffix=".tmp") as f:
            f.write(text)
            tmp = Path(f.name)
        try:
            os.chmod(tmp, 0o600)
            run_vault(["encrypt", str(tmp)], ansible_dir)
            tmp.replace(VAULT)
        finally:
            tmp.unlink(missing_ok=True)
    else:
        VAULT.write_text(text)
        os.chmod(VAULT, 0o600)

    rel = VAULT.relative_to(ROOT)
    print(f"sync-vault: updated {rel}: {', '.join(changed) or 'created'}"
          + (" (re-encrypted)" if encrypted else ""))


if __name__ == "__main__":
    main()
