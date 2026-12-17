# Channel kit

Packages this channel's video machine so a new channel (new niche, new YouTube account, new products)
starts from the same proven process. Nothing here changes the current channel.

    python kit/make_kit.py /tmp/channel-kit --zip

The output is a clean repository: the pipeline, Claude commands, cinematic playbook and production
lessons, with template channel bible, products, lessons, ideas and CLAUDE.md. The new channel's
Claude then follows `SETUP.md` in it. When the pipeline here improves, re-run the export so the next
channel starts from the latest version (`SWAPS` in make_kit.py fails loudly if a file it edits moved).
