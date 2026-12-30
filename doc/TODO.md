# TODO

## Goals

- Simple: three jobs, workstations, hosts, services.
  The rest goes.
- Easy to use often: one short command per host, check mode shows drift.
- Reliable: a second run changes nothing.
  A host can be rebuilt from this repository plus the private values.
- Easy to search: one search finds where a value is set.
  One file shows what a host gets.

## ft/lxc

- Role that only creates an unprivileged Debian container, using plain pct.
- Works on any Proxmox host, at either site.
- The subnet comes from the site, the last number from the service.
- IDs come from proxmox_vm_ids, one per service on every host.

## ft/caddy

- New collection marcus_grant.service, first role caddy, in an LXC.
- Each site has its own Caddy, set up by the same role.
- Each service role adds its own site file through one shared step.
- Each site sets its reach: lan by default, or public.
- Each site sets its login: shared by default, the app's own, or none.
  Shared fails until a login service exists.
- Services used by family are public and need no VPN.
- Home Assistant uses its own login.

## Later, no branch yet

- Set up the next Proxmox host, before Immich.
- Plan Immich before writing any code for it. To settle:
  - Where the photos, database and thumbnails are stored.
  - How photos get a safe copy at the other site.
  - Backup and restore, tested before family photos go in.
  - If it waits for the shared login or starts with its own.
  - How large uploads get through Caddy.
- Authelia as the shared login.
- Shared backup and restore, designed when Immich arrives.
- scripts/run: run a host's play in check mode unless told to apply.
- Work through scripts/legacy.txt.
- Simplify the variable layers and the inventory groups.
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
