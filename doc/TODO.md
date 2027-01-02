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

1. Record this plan.
2. Say in CONTRIBUTE.md how roles are tested and what platform roles do.
3. New collection marcus_grant.proxmox_service with role connect.
4. Role lxc, which creates a Debian container and then calls connect.
5. Test the IDs in proxmox_vm_ids.
6. Remove this section.

## ft/caddy

- Role caddy in marcus_grant.proxmox_service, in an LXC.
- Each site has its own Caddy, set up by the same role.
- Each service role adds its own site file through one shared step.
- Each site sets its reach: lan by default, or public.
- Each site sets its login: shared by default, the app's own, or none.
  Shared fails until a login service exists.
- Services used by family are public and need no VPN.
- Home Assistant uses its own login.
- Unprivileged LXC for the claude user on the dev server, for tests.
- Automatic security updates in every container.
- Setup steps per site, done by hand: public DNS, DNS at home and the
  port forward.
- Before a shared login: only Caddy can reach a service's port.

## Later, no branch yet

- Role that creates a Debian VM, before Immich.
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
