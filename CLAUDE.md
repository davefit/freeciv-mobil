# freeciv-mobil

Mobile-friendly Freeciv in the browser, plus computer players that use the normal network protocol.
Read `training/HANDOFF.md` first: current state, results, open problems and the plan for training Gemma.

## Agreements with the user
- Reply in German, plain and short. Code, comments, file names and commit messages in English; the game UI stays German.
- Existing German code is not renamed without asking.
- Ask before changing gameplay or UI. Bug fixes the user reported are fine.
- Push finished, tested changes to main without asking. The repo is public: check the diff for private data first
  and look at the GitHub workflows afterwards. Unproven changes go to a branch.
- Fair play: the players must not read statistics during a running game. CivPlayerOne may use them only in the
  review after a finished game that he lost.
- CivPlayerOne is the adaptive player, CivConqueror the aggressive one. Keep them different.
