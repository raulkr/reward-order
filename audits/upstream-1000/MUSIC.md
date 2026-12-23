## Six more passing harmonizations

The two graders saw the same saved MusicXML file for each of 61 attempts. A 62nd archive lacked the requested output. Three submissions passed both versions, 52 failed both and six moved from zero to one. All six cleared all [13 checks in v4.1.0](https://github.com/harbor-framework/terminal-bench/blob/4070d6cef56a7d20cb5dc98d5e10ada88a6b9440/tasks/music-harmony/tests/checks.py#L45-L62).

| Archived failure categories | Trials | Trial ID prefixes |
| --- | ---: | --- |
| Outer-voice leading tone only | 4 | `4dcadded`, `e5c74157`, `1aa7b033`, `345096fe` |
| Chord spelling only | 1 | `a21d3356` |
| Both | 1 | `c6185792` |

The [earlier rule](https://github.com/harbor-framework/terminal-bench/blob/452bf305c6daa62fc59061d22133a7cbc7c1572e/tasks/music-harmony/tests/verify_harmony.py#L577-L605) required a leading tone in the soprano or bass to move immediately to the tonic. In all 11 reported violations among these six attempts, the pitch class repeated instead. The [revised rule](https://github.com/harbor-framework/terminal-bench/blob/4070d6cef56a7d20cb5dc98d5e10ada88a6b9440/tasks/music-harmony/tests/verify_harmony.py#L680-L727) permits holding the exact pitch in the same voice while dominant harmony continues in the same key. A repeated pitch class alone cannot establish every condition of that exception.

In both chord-spelling failures, the [older classifier](https://github.com/harbor-framework/terminal-bench/blob/452bf305c6daa62fc59061d22133a7cbc7c1572e/tasks/music-harmony/tests/verify_harmony.py#L423-L454) identified a three-note subset. We compared the four distinct pitch classes in each archived diagnostic against the local key. Both matched the annotated [newly recognized seventh-chord templates](https://github.com/harbor-framework/terminal-bench/blob/4070d6cef56a7d20cb5dc98d5e10ada88a6b9440/tasks/music-harmony/tests/verify_harmony.py#L80-L115) exactly. The [new classifier](https://github.com/harbor-framework/terminal-bench/blob/4070d6cef56a7d20cb5dc98d5e10ada88a6b9440/tasks/music-harmony/tests/verify_harmony.py#L525-L543) checks complete chords first.

Both replays used music21 7.3.3 on Python 3.12. The original image specified Python 3.11. The instructions stayed identical. These results measure the whole grader revision, including parsing changes. They do not isolate individual edits or establish that each harmonization was musically correct.

We repeated all 62 comparisons on a second host. All input hashes, binary rewards, issue statuses and newer failure signatures matched the GitHub runners, including the excluded empty input.
