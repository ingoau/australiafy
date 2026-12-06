# australiafy

Post an emoji in the australiafy channel and it gets uploaded to Slack upside down as `:<name>_australian:`. Messages that are anything other than emoji are ignored. Works with custom, standard and animated emoji.

Deploy: copy `compose.yml` and a filled-in `.env` (see `.env.example`) to a server, then `docker compose up -d`.
