# Ansible

`playbooks/site.yml` takes the lab from provisioned VMs to a running platform. Each playbook can
also be run alone, and a second run should report `changed=0`.

| Playbook | Hosts | Does |
|---|---|---|
| `preflight.yml` | linux, windows | OS check, WinRM works, Loki reachable |
| `database.yml` | linux_hosts | PostgreSQL `inventory` DB, role, table, seed row, pg_hba, ufw |
| `configure-exporters.yml` | linux, windows | node_exporter, windows_exporter, Alloy |
| `ordersync.yml` | windows_hosts | OrderSync script, event source, ACLs, scheduled task (replaces `windows/Register-OrderSync.ps1`) |
| `platform.yml` | platform (local) | kind cluster or existing cluster, Helm charts, secrets, images, apps + platform manifests, graph discovery (replaces `scripts/up.sh`) |

## First run

```bash
make ansible-deps
make vault-sync                                    # creates vault.yml, copies the VM passwords from vagrant/lab.env
$EDITOR inventories/lab/group_vars/all/vault.yml   # set vault_neo4j_password (and optional keys)
ansible-vault encrypt inventories/lab/group_vars/all/vault.yml
export ANSIBLE_VAULT_PASSWORD_FILE=~/.ansible/aiops-lab.vault-pass
make ansible-site
```

`vagrant/lab.env` is the only place to set the Windows and DB passwords. Every `make ansible*`
target runs `vault-sync` first, so `vault_windows_admin_password`, `vault_ordersync_password` and
`vault_db_password` always match what the VMs were provisioned with (an encrypted vault.yml is
decrypted, updated and re-encrypted). After changing a password in lab.env, re-run
`vagrant provision` for that VM, then any `make ansible*` target.

## Another cluster (ADR D9)

```bash
docker login registry.example.com
make ansible-platform EXTRA="-e platform_runtime=existing -e kube_context=my-cluster \
                             -e image_registry=registry.example.com/aiops/"
```

Nothing is created in `existing` mode: the cluster must exist and `kube_context` must point at it.
Images are always `aiops-<name>:dev`, with no commit or version. When an image's content changes, the
playbook restarts its Deployment (a fixed tag alone would not roll the pods). In `existing` mode the
images get the registry prefix and `imagePullPolicy: Always`. Manifests are rendered in memory, so the
files in Git are never rewritten.

## Notes

- Secrets go to `kubectl` on stdin with `no_log`; nothing is written to disk.
- An empty `vault_github_webhook_secret` keeps the one already in the cluster, or generates one and prints it once.
- The DB password is set when the role is created only. Rotate with `-e inventory_db_rotate_password=true`
  and then re-run `platform.yml` so the DSN secret matches.
- Running `ordersync.yml` re-enables the task: that is also the fix for the `win-ordersync-disabled` fault.
