# TODO

## Goals

- Simple: three jobs, workstations, hosts, services.
  The rest goes.
- Easy to use often: one short command per host, check mode shows drift.
- Reliable: a second run changes nothing.
  A host can be rebuilt from this repository plus the private values.
- Easy to search: one search finds where a value is set.
  One file shows what a host gets.

## ft/haos-vm

1. Role haos_vm: create the Home Assistant OS VM on a Proxmox host.
   It only creates.
   It never changes, replaces, stops or deletes an existing guest.
   Tests first.
2. plays/jord.yml: apply only this role to host jord.

Start at 2 GB memory, 4 GB at most, 32 GB disk.

## ft/lxc

- Role that only creates an unprivileged Debian container, using plain pct.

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
- Reconsider OpenTofu if creating or resizing guests becomes a recurring
  chore.

## Undecided

- Certificates, one of:
  - Over port 443 with stock Caddy.
  - A wildcard through DNS, with a custom build.
- scripts/var: one command that shows where a variable is set or used.
  For this repository, git grep -lw already lists the files.
  Searching the private values is the useful part and the risk:
  - It opens the most sensitive files, and a mistake could print one.
  - File names alone show which hosts exist.
  - Its output is likely to be pasted somewhere.
  Decide first if it is needed, who may run it and what it may print.
