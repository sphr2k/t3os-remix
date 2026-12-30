# t3os-remix

Builds the bootstrap archive of a coding host with [T3OS](https://github.com/pingdotgg/t3os) on Oracle's stock image of Ubuntu 26.04 for ARM64.

It takes the files in `selection.yml` from the submodule `upstream`, changes them with the [ast-grep](https://ast-grep.github.io/) rules in `rules/` and adds `overlay/`. A rule has to match exactly once, so an incompatible upstream stops the build.

```sh
mise run check
mise run build   # dist/bootstrap.tar and dist/build.json
```

To take a newer upstream, check out its commit in `upstream`, run both tasks and commit the submodule.

A merge to `main` that changes the archive or its build releases the package `ghcr.io/sphr2k/t3os-remix/t3os-bootstrap`. The stack that runs the host pins its release record.

[Operations](https://github.com/sphr2k/architecture/blob/main/docs/cloud/stacks/t3os/README.md) · [Specification](https://github.com/sphr2k/architecture/blob/main/docs/specs/t3os-cloud-init.md) · [Agent instructions](AGENTS.md)
