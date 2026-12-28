# Interview archive

Browse by the date a video was uploaded, then by its title. Each day has an index with links to the individual summaries.

```text
episodes/
  YYYY-MM-DD/
    video-title/
      info.md          Title, original link, channel, host and guests
      research.md      Host and guest backgrounds, context and sources
      transcript.md    Conversation with timestamps
      summary.md       Key ideas and links to the recording
      notes.pdf        Notes to save or print
      episode.json     Metadata and timestamps for agents
      README.md        Links and selected moments
```

[Browse by date](../README.md#episodes) · [See the file templates](../template/)

## Adding a video

Run these commands from the repository root. Use the upload date and a short version of the video title.

```sh
python3 scripts/build.py new 2026-12-27 how-agents-learn
```

Fill in `episode.json` with the original title, channel in `show`, host, guests, video link and timestamps. Complete the Markdown templates, including separate host and guest research with sources. Include the PDF. The builder creates `info.md` from the metadata, so make corrections in `episode.json`.

```sh
python3 scripts/build.py
```

The builder checks every video before updating the video details, dated indexes and homepage. Only add an episode to a public branch when it is ready to share.
