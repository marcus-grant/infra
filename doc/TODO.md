# TODO

## Goals

- Simple: three jobs, workstations, hosts, services.
  The rest goes.
- Easy to use often: one short command per host, check mode shows drift.
- Reliable: a second run changes nothing.
  A host can be rebuilt from this repository plus the private values.
- Easy to search: one search finds where a value is set.
  One file shows what a host gets.

## ft/safety

- scripts/check: lint and tests, skipping paths in scripts/legacy.txt.
- scripts/legacy.txt: every current role and playbook.
  Each is marked keep, adapt, prune or undecided.
  Lines may only be removed.
  It never exempts a file from leak checks.
- doc/CONTRIBUTE.md, then doc/QA.md.
- scripts/var: file and line where a variable is set or used, never its value.

## ft/haos-vm

- Role haos_vm: create the Home Assistant OS VM on a Proxmox host.
  Never changes, replaces or deletes an existing VM.
- plays/jord.yml.
- Start at 2 GB memory, 4 GB at most, 32 GB disk.

## ft/caddy

- New collection marcus_grant.service, first role caddy, in an LXC.
- Each service role adds its own site file through one shared step.
- Each site sets its reach: lan by default, or public.
- Each site sets its login: shared by default, the app's own, or none.
  Shared fails until a login service exists.
- Services used by family are public and need no VPN.
- Home Assistant uses its own login.

## Later, no branch yet

- Authelia as the shared login, together with Immich.
- Shared backup and restore, designed when Immich arrives.
- scripts/run: run a host's play in check mode unless told to apply.
- Work through scripts/legacy.txt.
- Simplify the dotfiles and environment setup.
- Run the checks in CI.

## Undecided

- Certificates, one of:
  - Over port 443 with stock Caddy.
  - A wildcard through DNS, with a custom build.
