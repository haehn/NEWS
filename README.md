# Self-hosted LinkedIn feed

Generate a single-column HTML feed for Daniel Haehn and Machine Psychology at UMass Boston. Posts appear newest first, with local images and 100-character previews linking to LinkedIn.

## Quick start

Run commands from this directory with Python 3.8 or newer. Building, adding posts and managing visibility use only the Python standard library. No API key is required.

If you already have your archive and images, run `python3 feed.py` and open `dist/index.html`. This rebuild works offline.

On a fresh clone, restore your backup or choose one of these ways to start the archive.

- Run `python3 feed.py migrate` while the haehn Juicer feed is available. Repeat to import new IDs before cancelling. Use `python3 feed.py retry` for missing images while the source URLs still work.
- Add a post manually using the command below.
- Try the optional Chrome refresh described below.

## Add a post

    python3 feed.py add haehn "LINKEDIN_POST_URL" "Your post text" photo.jpg

Use `mpsych` for the company. The JPEG is optional. Copy a link containing `activity-` or `activity:` followed by the numeric ID. Adding an existing ID replaces its record. The script estimates the publication date from the ID.

## Publish and back up

Upload only `dist/` to your website and embed it with

    <iframe src="/dist/index.html" title="LinkedIn posts" style="width:100%;height:700px;border:0"></iframe>

Keep a private backup of `archive.json`, `hidden.json` (if present) and `dist/` together. Git ignores these files. Images can expire at the source. Keep `.feed-chrome/` private because it can contain an authenticated browser session.

## Hide or restore posts

Right-click a post in the generated feed and copy its link address. Run these commands from the project directory, substituting your link or ID.

    python3 feed.py hide "PASTE_LINK_HERE"
    python3 feed.py hidden
    python3 feed.py show ACTIVITY_ID

The middle command lists hidden IDs and excerpts. Hide and show rebuild the page immediately. Reload the local tab or upload the updated dist/index.html to your site. Keep hidden.json with your archive. Hiding removes the card from the HTML but leaves its image file accessible by direct URL.

## Experimental browser refresh

With Chrome installed, run these commands in a terminal.

    python3 -m venv .venv
    .venv/bin/python -m pip install -r requirements.txt
    .venv/bin/python feed.py refresh

Sign in inside the separate Chrome window if asked. LinkedIn may restrict automated access or change its markup. Check its rules before use. Refresh checks recent visible authored posts on both pages and skips existing IDs. It can miss posts, reposts and media. A timeout leaves the previous archive intact. Review new posts for public visibility and accuracy before uploading dist again. There is no automatic deletion, scheduling or publishing. Counts are snapshots from migration only. Each card links to LinkedIn for the complete post, galleries and video.
