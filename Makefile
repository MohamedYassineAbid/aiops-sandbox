.PHONY: help up down secrets build graph pf check test lint chaos-list chaos chaos-all chaos-inject chaos-revert diagnose vault-sync ansible-check ansible ansible-deps ansible-db ansible-ordersync ansible-platform ansible-site

help:            ## show targets
	@grep -E '^[a-z-]+:.*##' $(MAKEFILE_LIST) | awk -F':.*## ' '{printf "  %-14s %s\n", $$1, $$2}'

up:              ## create kind cluster and deploy everything
	./scripts/up.sh
down:            ## delete the kind cluster (VMs untouched)
	./scripts/down.sh
secrets:         ## create/refresh Kubernetes secrets interactively
	./scripts/create-secrets.sh
build:           ## build aiops-*:dev images, load into kind, restart what changed
	./scripts/build-and-load.sh
graph:           ## rediscover the dependency graph from Prometheus now (CronJob does it every 10 min)
	./scripts/discover-graph.sh
pf:              ## port-forward Grafana/Prometheus/incident-service/assistant/Neo4j
	./scripts/port-forward.sh
check:           ## run acceptance checks against the running lab
	./scripts/check-lab.sh

test:            ## unit tests (incident-service + assistant)
	cd incident-service && python -m pytest -q
	cd assistant && python -m pytest -q
lint:            ## static checks
	bash -n scripts/*.sh
	python -m py_compile app/*/main.py incident-service/app/*.py assistant/diag/*.py graph/discover.py chaos/run.py
	python3 chaos/run.py list >/dev/null
	cd ansible && for p in playbooks/*.yml; do ansible-playbook --syntax-check $$p || exit 1; done

chaos-list:      ## list the fault catalog (chaos/faults/)
	python3 chaos/run.py list
chaos:           ## measured fault test:  make chaos F=pg-down   (needs make pf)
	python3 chaos/run.py run $(F)
chaos-all:       ## run every fault (or TAG=linux) and print the results table
	python3 chaos/run.py all $(if $(TAG),--tag $(TAG))
chaos-inject:    ## inject only, auto-revert armed:  make chaos-inject F=pg-down
	python3 chaos/run.py inject $(F)
chaos-revert:    ## revert now:  make chaos-revert F=pg-down
	python3 chaos/run.py revert $(F)
diagnose:        ## diagnose newest (or ID=INC-...) incident
	./scripts/diagnose.sh $(ID)

vault-sync:      ## copy VM passwords from vagrant/lab.env into Ansible's vault.yml (auto before ansible-*)
	./scripts/sync-vault.py
ansible-check: vault-sync ## dry-run host configuration
	cd ansible && ansible-playbook playbooks/preflight.yml && ansible-playbook playbooks/configure-exporters.yml --check --diff
ansible: vault-sync ## configure hosts (run twice: second run must be changed=0)
	cd ansible && ansible-playbook playbooks/configure-exporters.yml $(EXTRA)
ansible-deps:    ## install the Ansible collections
	cd ansible && ansible-galaxy collection install -r requirements.yml
ansible-db: vault-sync ## PostgreSQL inventory-db on the Linux host
	cd ansible && ansible-playbook playbooks/database.yml $(EXTRA)
ansible-ordersync: vault-sync ## OrderSync scheduled task on the Windows host
	cd ansible && ansible-playbook playbooks/ordersync.yml $(EXTRA)
ansible-platform: vault-sync ## cluster + monitoring + secrets + images + apps (Ansible version of make up)
	cd ansible && ansible-playbook playbooks/platform.yml $(EXTRA)
ansible-site: vault-sync ## everything: preflight, DB, exporters, OrderSync, platform
	cd ansible && ansible-playbook playbooks/site.yml $(EXTRA)

.PHONY: vms-up vms-status vms-snapshot vms-restore vms-halt vms-destroy
vms-up:          ## create/start both lab VMs (Vagrant + VirtualBox)
	cd vagrant && vagrant up
vms-status:      ## show VM state
	cd vagrant && vagrant status
vms-snapshot:    ## save the clean 'baseline' snapshot of both VMs
	cd vagrant && vagrant snapshot save baseline --force
vms-restore:     ## restore the 'baseline' snapshot (Ansible rebuild test)
	cd vagrant && vagrant snapshot restore baseline --no-provision
vms-halt:        ## stop the VMs
	cd vagrant && vagrant halt
vms-destroy:     ## delete the VMs (asks for confirmation)
	cd vagrant && vagrant destroy
