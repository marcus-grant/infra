# Contributing

## Security

This repository is public.
Anything pushed counts as leaked.
Rotate a leaked secret, because rewriting history does not help.

- Secrets, the inventory and real host or group values live outside
  the repository.
  It holds only names and defaults that are safe to publish.
- Stop and tell the maintainer before any change that touches a secret
  or could leak a private value.
  The maintainer makes that edit.
- Never open or print secrets, the inventory, host_vars/ or group_vars/.
  Report file and line, never the value.
- Never print the environment or a host's full variables.
  Never add a debug task that shows a secret.
  Tasks that handle secrets set no_log.
- Examples and tests use example.com and documentation address ranges.
  [check_leaks.py](../scripts/check_leaks.py) defines what is allowed.
- A leak-ok marker needs a true reason.
  Never use it on a secret.

## Roles of people

- The developer writes, tests and commits on the branch,
  then stops and reports before any push.
- The reviewer reviews the plan, and later the whole branch.
  [QA.md](QA.md) describes how.
- The maintainer pushes and merges, and nobody else does.
  Only the maintainer runs anything against a real host.
  Such a run is done in check mode first.

## Setup

[plays/repo.yml](../plays/repo.yml) sets up a clone.
It turns on the git hooks and installs the tools the checks need.
The commands to run are at the top of that file.

[scripts/check](../scripts/check) runs six checks:

- list: the legacy list is valid and has not grown.
- yaml: yamllint, set up in [.yamllint.yml](../.yamllint.yml).
- ansible: ansible-lint, set up in
  [ansible-lint.yml](../.config/ansible-lint.yml).
- syntax: the syntax check of each playbook.
- tests: every role has a test, and all unit tests pass.
- leaks: no secrets or addresses in any file.

## Legacy list

[scripts/legacy.txt](../scripts/legacy.txt) lists old code.
The checks skip it, except the leak check.
This lets new code meet strict rules before old code does.

Each entry has one of four verdicts:

- keep: the code is good as it is and only has to pass the checks.
- adapt: the code is useful but must be reworked first.
- prune: the code is to be removed.
- ?: not decided yet.

Lines are only ever removed from the list.
Small fixes to old code are fine.
To adapt a role, remove its line and pass every check in the same commit.

## Writing roles

- Variables start with the role name, so one search finds them.
  git grep -lw NAME lists the files that mention one, without values.
- meta/argument_specs.yml declares every variable.
  A value that must be private or per host is required and has no default.
- Our own choices, such as a storage name or a VM ID, are neither role
  defaults nor private values.
  Set them in group_vars/, and those for all servers in
  group_vars/servers/servers.yml.
- Plays in plays/ load only the groups linked in plays/group_vars/.
  Never link all/, because it needs the vault password.
- A second run changes nothing, and check mode works.
- Never delete or replace what the role did not create.
- Each role has test/test_role_<name>.py.
  A role in a collection has test/test_role_<collection>_<name>.py.
- Role tests never use a real host.
  A role that drives a host tool, such as pct or qm, uses a simple
  stand-in.
  A role that sets up a service uses a real unprivileged LXC container.
- Only lxc and haos_vm use Proxmox commands or settings.
  connect only reads the host's network.
- Only the caddy role's site step writes Caddy's files.
- Roles in proxmox_service have no dependencies in meta/main.yml.
- Services use the platform roles. Platform roles never mention a
  service.

## Planning

Write no code before the plan is agreed.
Each branch has one plan and one brief.
A plan is an ordered list in [TODO.md](TODO.md) under its branch name.
A brief tells the developer what the whole branch must do.
Delete a task when it is finished.

## Tests first

See the test fail, then write the code.
Every commit passes scripts/check.
The git hooks do not run it, so run it before each commit.

## Commits and branches

Make each commit one coherent change.
Around 300 lines at most is a good guideline.
A title alone is enough only when it says everything about the change
in 50 characters or less.
Otherwise the body is a nested list of what changed and why.

[check_message.py](../scripts/check_message.py) defines the message rules.
Its title prefixes are:

- Pln: planning.
- Ft: a new feature.
- Fix: a bug fix.
- Ref: a refactor that keeps behaviour the same.
- Doc: documentation.
- Chr: a chore, such as upkeep or cleanup.
- Tst: tests only.

A branch name is a lowercase prefix, a slash and a short name.
Never commit on main.

## Style

- Use ASCII.
- Keep lines to 80 columns.
- In prose, write one sentence per line.
- Give new folders singular names, unless a tool requires another.
- Scripts in scripts/ use only the Python standard library.

## Documentation

Each fact lives in one place.
Every document is reachable from [README.md](../README.md).
