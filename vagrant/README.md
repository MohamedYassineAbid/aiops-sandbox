# Lab VMs with Vagrant + VirtualBox

Creates the two standalone hosts of the lab on the VirtualBox host-only network `192.168.56.0/24`
(the workstation is `192.168.56.1`, which kind and Prometheus rely on).

| VM | IP | Box | What provisioning does |
|---|---|---|---|
| `linux-inventory-01` | 192.168.56.20 | `bento/ubuntu-24.04` | `labadmin` + your SSH key, PostgreSQL `inventory` DB, ufw (22 open, 5432 from .1 only) |
| `win-integration-01` | 192.168.56.30 | `gusztavvargadr/windows-server-2022-standard` (evaluation) | network → Private, `labadmin` (admin), `svc-ordersync` (batch logon), WinRM HTTPS 5986 from .1, Grafana Alloy |

Exporters, Alloy configs and the OrderSync job are deliberately **not** installed here:
Ansible does that (`make ansible`, `make ansible-ordersync`, or everything with `make ansible-site`),
so a rebuilt VM can prove that the setup is reproducible.

## Use

```bash
cd vagrant
cp lab.env.example lab.env && $EDITOR lab.env      # passwords, SSH key path
vagrant up linux-inventory-01                       # ~5 min (downloads ~1 GB box the first time)
vagrant up win-integration-01                       # ~20–40 min first time (box is ~10 GB)
vagrant status
vagrant snapshot save baseline                      # clean state for the Ansible rebuild test
```

Or from the repo root: `make vms-up`, `make vms-snapshot`, `make vms-restore`, `make vms-halt`, `make vms-destroy`.

Checks from the workstation:

```bash
ssh labadmin@192.168.56.20 'systemctl is-active postgresql && sudo ufw status'
nc -zv 192.168.56.20 5432
nc -zv 192.168.56.30 5986
cd ../ansible && ansible windows_hosts -m ansible.windows.win_ping   # after the vault is set up
```

## Notes

- **Windows hostname** is `WIN-INTEG-01` (NetBIOS 15-char limit). The identity used everywhere else stays
  `win-integration-01`: that is the Ansible inventory name, which also becomes the `host` label.
- **Passwords:** the same values go into the Ansible vault (`ansible/inventories/lab/group_vars/all/vault.yml`):
  `LAB_DB_PASSWORD` → `vault_db_password` (also what `scripts/create-secrets.sh` asks for),
  `LAB_WIN_ADMIN_PASSWORD` → `vault_windows_admin_password`,
  `LAB_ORDERSYNC_PASSWORD` → `vault_ordersync_password` (task user `WIN-INTEG-01\svc-ordersync`).
- **OrderSync by hand** (Part 9, before Ansible): `windows/Register-OrderSync.ps1` asks for the task password.
  `make ansible-ordersync` does the same automatically. To run the manual setup scripts, use `vagrant upload ../windows C:/lab/windows win-integration-01` and run them in
  `vagrant powershell win-integration-01`, or in the VirtualBox GUI (`LAB_WINDOWS_GUI=true`).
- **KVM conflict:** if `vagrant up` fails with `VERR_VMX_IN_VMX_ROOT_MODE`, another hypervisor holds VT-x.
  Stop KVM/libvirt VMs (or `sudo modprobe -r kvm_intel kvm`) and retry.
- **Host-only range:** VirtualBox allows `192.168.56.0/21` by default. Other ranges need `/etc/vbox/networks.conf`.
- **Alloy version:** `LAB_ALLOY_VERSION` is an example; pin the release you test (GitHub releases of grafana/alloy).
  If the download fails, provisioning only warns; install Alloy manually.
- Windows evaluation boxes expire after 180 days; `vagrant destroy` + `vagrant up` gives a fresh one.
