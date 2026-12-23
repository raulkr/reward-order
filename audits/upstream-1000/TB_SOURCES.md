## Terminal-Bench 4.0 to 4.1

We compared the [v4.0.0](https://github.com/harbor-framework/terminal-bench/tree/452bf305c6daa62fc59061d22133a7cbc7c1572e/tasks) and [v4.1.0](https://github.com/harbor-framework/terminal-bench/tree/4070d6cef56a7d20cb5dc98d5e10ada88a6b9440/tasks) GitHub release commits for ten tasks. The corresponding Hub dataset manifests identify themselves as 4.0.2 and 4.1.0. All 620 selected trial records match the earlier task digests.

The [source checker](tb_sources.py) retrieves both GitHub trees, both pinned Hub dataset manifests and 20 Hub task manifests. For each version, it checks the exact set of files in the task's tests directory and the instruction text. It reads these files from the corresponding public Harbor archive and checks each against both its SHA-256 manifest digest and GitHub blob ID. It never executes a grader. Output is under the private cache's files directory, with names based on the GitHub version.

All 169 file versions matched. All ten instruction files stayed byte-identical. Each grader tree changed, with 75 paths added, removed or modified across tasks. These changes include packaging and runner changes, so the count alone says nothing about scoring differences.

To recreate the public digest inventory, use Python 3.12 with httpx installed, a new private cache and the following commands in the directory containing the source checker.

```sh
umask 077
cache=$(mktemp -d)
python3 tb_sources.py "$cache"
cmp "$cache/tb_sources.json" tb_sources.json
python3 tb_sources.py "$cache" --offline
```
